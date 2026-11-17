"""Getting a runnable BoundPlan for a profiled table. One owner of the whole decision:

    cache (structure bucket -> slot match) -> planners in cost order -> semantic resolvers -> dry-run on a sample

Planners answer "given this STRUCTURE, what Plan?" and are cached by structure. Resolvers answer "given this
DATASET, what does the value column mean?" and are never cached across datasets. That split is why the 2nd..5th
TDC file costs zero planner calls yet gets its own meaning for `Y`.
"""

import json
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import pyarrow as pa

from bojagi._types import Frozen, PlanHash, SlotName
from bojagi.domains import DomainPack, SemanticRequest, SemanticResolver
from bojagi.plan import (
    BoundPlan,
    Col,
    ColumnSlot,
    ExecContext,
    Fn,
    InvariantReport,
    InvariantViolation,
    Lit,
    Mismatch,
    Origin,
    OutCol,
    PackRef,
    Plan,
    RowCount,
    SemanticBinding,
    SlotAssignment,
    TableSpec,
    UnboundSlots,
    Vocabulary,
    bind,
    check_plan,
    execute,
    match_slots,
)
from bojagi.planning._gate import Disclosed, Gate, Sink, Tier
from bojagi.sources import Dataset, DatasetCard
from bojagi.store import Store
from bojagi.structure import (
    NUMERIC,
    STRUCT,
    ColumnProfile,
    Fingerprint,
    Profile,
    Structure,
    header_unit,
)


class PlanRequest(Frozen):
    view: Disclosed  # the ONLY data a planner receives
    fingerprint: Fingerprint
    vocabulary: list[dict]  # Vocabulary.describe(): functions the plan may call
    prior: Plan | None = None  # repair = same interface with the failing plan ...
    diagnostics: tuple[
        str, ...
    ] = ()  # ... and the violations, rendered at D1 (counts, never rows, unless tier allows)


class Planner(Protocol):
    id: str
    sink: Sink
    max_tier: Tier  # what it wants to see; the gate decides what it gets
    deterministic: (
        bool  # pure function of the request: its cached plans are re-derived, never trusted stale
    )

    def propose(self, req: PlanRequest) -> Plan | None:
        """None = 'not mine' (rule planner on an unknown shape). Raising is for infrastructure faults only."""
        ...


class RulePlanner:
    """Tier T0. The pack's recipes in order. Sees D1 only; needs no samples."""

    id, max_tier, sink = "rules", Tier.D1_STRUCTURE, Sink(name="rules", locality="local")
    deterministic = True

    def __init__(self, pack: DomainPack) -> None:
        self.pack = pack

    def propose(self, req: PlanRequest) -> Plan | None:
        if req.prior is not None or req.view.structure is None:
            return None  # rules do not repair; the chain escalates
        return next((p for r in self.pack.recipes if (p := _try(r, req)) is not None), None)


def _try(recipe, req: PlanRequest) -> Plan | None:
    try:
        return recipe.propose(req.view.card, req.view.structure)
    except NotImplementedError:
        return None


class GenericPlanner:
    """Last resort, no semantics: typed passthrough of every column, name-bound, not conformed to any target.
    Publishes at ARL L1 with an open item 'meaning of columns unknown'. Never blocks onboarding.

    One name_required slot and one output column per column of the table, so the plan matches only tables with
    the same column names and kinds. Numeric columns are cast to double (the cast is plan data, `cast_double`);
    everything else is kept as text. Nested columns have no typed form here and are left out."""

    id, max_tier, sink = "generic", Tier.D1_STRUCTURE, Sink(name="generic", locality="local")
    deterministic = True

    def __init__(self, pack: PackRef) -> None:
        self.pack = pack

    def propose(self, req: PlanRequest) -> Plan | None:
        if req.prior is not None or req.view.structure is None:
            return None
        cols = [c for c in req.view.structure.columns if c.storage != STRUCT]
        if not cols:
            return None
        slots = tuple(
            ColumnSlot(
                name=SlotName(c.name), kinds=(c.kind,), names=(c.name.lower(),), name_required=True
            )
            for c in cols
        )
        names = {c.name for c in cols}
        out = tuple(_passthrough(c, f"{c.name}.unit" in names) for c in cols)
        spec = TableSpec(
            name="data",
            doc="Typed passthrough of the source table. Column meanings are not known.",
            columns=out,
            invariants=(RowCount(rule="preserved"),),
            caveats=("No semantic layer: column meanings and units are unknown.",),
        )
        return Plan(pack=self.pack, requires=slots, outputs=(spec,))


def _passthrough(c: ColumnProfile, unit_column: bool) -> OutCol:
    """Numeric columns are cast to double. A unit in the header ('Temp. (°C)') is the column unit; a `<name>.unit`
    field (flattened {value, unit} records) is a per-row unit, named in the description, never fixed in the plan."""
    if c.storage != NUMERIC:
        return OutCol(
            name=c.name,
            expr=Col(slot=SlotName(c.name)),
            dtype="text",
            description="passthrough; meaning unknown",
        )
    hu = header_unit(c.name)
    note = (
        f"; unit read from the column name: {hu[1]}"
        if hu
        else f"; unit per row in `{c.name}.unit`"
        if unit_column
        else ""
    )
    return OutCol(
        name=c.name,
        expr=Fn(name="cast_double", args=(Col(slot=SlotName(c.name)),)),
        dtype="double",
        unit=Lit(value=hu[1]) if hu else None,
        description="passthrough; meaning unknown" + note,
    )


def _render_d1(report: InvariantReport) -> tuple[str, ...]:
    """Violation counts per table/invariant, no rows: safe for any planner at any tier."""
    return tuple(
        f"{r.table}: {r.invariant.kind} violated {r.violations}x"
        for r in report.results
        if r.violations
    )


class Compiled(Frozen):
    bound: BoundPlan
    origin: Origin
    from_cache: bool


class Unplannable(Exception):
    def __init__(self, diagnostics: list[str]) -> None:
        super().__init__("; ".join(diagnostics))
        self.diagnostics = diagnostics


class PlanStore:
    """Plans are immutable files under plans/<structure_key>/. Bucket lookup, then slot match decides."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def candidates(self, fp: Fingerprint) -> list[tuple[Plan, Origin]]:
        out = []
        for path in self.store.plan_candidates(fp.key):
            rec = json.loads(path.read_text())
            out.append((Plan.model_validate(rec["plan"]), Origin.model_validate(rec["origin"])))
        return out  # TODO order by recent success so the common plan is tried first

    def put(self, fp: Fingerprint, plan: Plan, origin: Origin) -> bool:
        """Write-once: a plan file is never replaced, so the origin of a plan stays the first planner that made
        it. Returns whether this call wrote the file."""
        record = {"plan": plan.model_dump(mode="json"), "origin": origin.model_dump(mode="json")}
        data = json.dumps(record, sort_keys=True, ensure_ascii=False).encode()
        return self.store.write_once(self.store.plan_path(fp.key, plan.hash), data)


@dataclass
class Compiler:
    pack: DomainPack
    vocab: Vocabulary
    gate: Gate
    planners: list[
        Planner
    ]  # cost order: [RulePlanner, LlmPlanner(T1), LlmPlanner(T2), LlmPlanner(T3), GenericPlanner]
    resolvers: list[
        SemanticResolver
    ]  # cost order: pack's curated registries first, then LlmSemanticResolver
    plans: PlanStore
    store: Store
    max_repairs: int = 2

    def compile(self, ds: Dataset, profile: Profile, table: pa.Table) -> Compiled:
        fp = Fingerprint.of(profile.structure)
        for plan, origin in self.plans.candidates(
            fp
        ):  # 1. cache: the bucket proposes, the slot match proves
            if (plan.pack.name, plan.pack.version) != (self.pack.name, self.pack.version):
                self.event(
                    "plan_stale", dataset=ds.id, key=fp.key, plan=plan.hash, pack=plan.pack.version
                )
                continue
            if (
                fresh := self._rederive(origin, ds, profile, fp)
            ) is not None and fresh != plan.hash:
                self.event("plan_stale", dataset=ds.id, key=fp.key, plan=plan.hash, now=fresh)
                continue
            if origin.planner == "generic" and any(not p.deterministic for p in self.planners):
                # a passthrough cached before a model planner was configured must not hide the better plan;
                # if the model fails, the generic planner proposes the same plan again (write-once, same hash)
                self.event("plan_skip_generic", dataset=ds.id, key=fp.key, plan=plan.hash)
                continue
            m = match_slots(plan, profile.structure)
            if isinstance(m, SlotAssignment) and (
                bound := self._resolve_and_bind(plan, m, ds.card(), profile.structure)
            ):
                self.event("plan_hit", dataset=ds.id, key=fp.key, plan=plan.hash)
                return Compiled(bound=bound, origin=origin, from_cache=True)
        return self._plan(ds, profile, table, fp, prior=None, diagnostics=())

    def _rederive(
        self, origin: Origin, ds: Dataset, profile: Profile, fp: Fingerprint
    ) -> PlanHash | None:
        """What the deterministic planners propose today for this table, cheapest first. A recipe or target edited
        without a pack version bump changes the hash (9dcc346 reached code, not data), and a recipe added after a
        generic plan was cached now proposes first, so neither stale plan is served."""
        if not any(p.id == origin.planner and p.deterministic for p in self.planners):
            return None
        for planner in (p for p in self.planners if p.deterministic):
            view = self.gate.disclose(ds.card(), profile, planner.sink, planner.max_tier)
            req = PlanRequest(
                view=view,
                fingerprint=fp,
                vocabulary=self.vocab.describe(),
                prior=None,
                diagnostics=(),
            )
            if (plan := planner.propose(req)) is not None:
                return plan.hash
        return None

    def repair(
        self,
        ds: Dataset,
        profile: Profile,
        table: pa.Table,
        failed: Compiled,
        report: InvariantReport,
    ) -> Compiled:
        """A full-data run broke an invariant the sample dry-run missed. Same chain, now carrying the failing plan."""
        fp = Fingerprint.of(profile.structure)
        return self._plan(
            ds, profile, table, fp, prior=failed.bound.plan, diagnostics=_render_d1(report)
        )

    def _plan(
        self,
        ds: Dataset,
        profile: Profile,
        table: pa.Table,
        fp: Fingerprint,
        prior: Plan | None,
        diagnostics: tuple[str, ...],
    ) -> Compiled:
        card = ds.card()
        prior0, diagnostics0 = prior, diagnostics
        for planner in self.planners:  # 2. cheapest first; each gets its own gate decision
            prior, diagnostics = (
                prior0,
                diagnostics0,
            )  # a planner's own rejected drafts are not the next one's
            for _ in range(1 + self.max_repairs):
                view = self.gate.disclose(card, profile, planner.sink, planner.max_tier)
                plan = planner.propose(
                    PlanRequest(
                        view=view,
                        fingerprint=fp,
                        vocabulary=self.vocab.describe(),
                        prior=prior,
                        diagnostics=diagnostics,
                    )
                )
                if plan is None:
                    break  # not this planner's shape: escalate
                problems = check_plan(plan, self.vocab)
                m = match_slots(
                    plan, profile.structure
                )  # a plan must bind to the table it was made for
                if isinstance(m, Mismatch):
                    problems.append(f"slot {m.slot}: {m.reason}")
                if problems:
                    prior, diagnostics = plan, tuple(problems)
                    continue
                bound = self._resolve_and_bind(plan, m, card, profile.structure)  # type: ignore[arg-type]
                if bound is None:
                    break  # meaning unknown: a different plan will not help, a different resolver might
                try:
                    self._dry_run(
                        bound, ds, table
                    )  # 3. invariants must hold on a sample before we trust the plan
                except InvariantViolation as e:
                    prior, diagnostics = plan, _render_d1(e.report)
                    continue
                origin = Origin(planner=planner.id, created_at=datetime.now(UTC).isoformat())
                self.plans.put(fp, plan, origin)
                self.event(
                    "plan_new", dataset=ds.id, key=fp.key, plan=plan.hash, planner=planner.id
                )
                return Compiled(bound=bound, origin=origin, from_cache=False)
        raise Unplannable(list(diagnostics))

    def _resolve_and_bind(
        self, plan: Plan, m: SlotAssignment, card: DatasetCard, structure: Structure
    ) -> BoundPlan | None:
        need = [s for s in plan.requires if s.needs_semantics and s.name in m.columns]
        by_name = {c.name: c for c in structure.columns}
        found: dict[SlotName, SemanticBinding] = {}
        for resolver in self.resolvers:
            todo = tuple(s for s in need if s.name not in found)
            if not todo:
                break
            found |= resolver.resolve(
                SemanticRequest(
                    card=card,
                    slots=todo,
                    columns={s.name: m.columns[s.name] for s in todo},
                    stats={
                        s.name: by_name[m.columns[s.name]]
                        for s in todo
                        if m.columns[s.name] in by_name
                    },
                )
            )
        try:
            return bind(plan, m, found)
        except UnboundSlots:
            return None  # never a placeholder meaning; the generic plan publishes the data at L1 instead

    def _dry_run(self, bound: BoundPlan, ds: Dataset, table: pa.Table) -> None:
        ctx = ExecContext(
            source_id=ds.source.id, dataset_id=ds.id, resource_hash=ds.resources[0].content_hash
        )
        with tempfile.TemporaryDirectory() as scratch:
            execute(bound, table.slice(0, 2000), self.vocab, ctx, Path(scratch), enforce=True)

    def event(self, kind: str, **fields) -> None:
        self.store.append_event({"t": datetime.now(UTC).isoformat(), "event": kind, **fields})
