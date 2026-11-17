"""Workspace: the one entry point for building ADPs. It wires the stages; it holds no domain knowledge.

ws = Workspace(Path(".airt"), pack=PACK)
ws.onboard(Path("data/raw/tdc/herg.tab"), source="tdc")      # -> OnboardResult
ws.catalog().query_sql("SELECT ...")
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc

from bojagi._types import BuildId, DatasetId
from bojagi.adp import Adp, attention, build_id, open_adp, publish
from bojagi.domains import DomainPack, SemanticResolver
from bojagi.formats import TableRef, open_tables, read_table
from bojagi.plan import ExecContext, InvariantViolation, PackRef, execute
from bojagi.planning import (
    Compiled,
    Compiler,
    DisclosurePolicy,
    Gate,
    GenericPlanner,
    LlmPlanner,
    LlmSemanticResolver,
    ModelSpec,
    Planner,
    PlanStore,
    RulePlanner,
    Sink,
    make_model,
)
from bojagi.serve import Catalog
from bojagi.sources import DatasetMeta, Resource, Source, resolve_local
from bojagi.store import Store
from bojagi.structure import profile, scan


class Outcome(StrEnum):
    BUILT = "built"
    REUSED = "reused"  # same BuildId already committed: nothing ran


@dataclass(frozen=True)
class OnboardResult:
    dataset_id: DatasetId
    build_id: BuildId
    outcome: Outcome
    plan_from_cache: bool
    arl: int
    attention: tuple[str, ...]  # readiness open_items + anything the operator must decide


ROOT_RECORD = "$"  # the JSON document itself as one record (record-per-file collections)
SOURCE_FILE = "_source_file"


def _select(path: Path, resource: Resource, selector: str | None) -> TableRef:
    """With no selector: the only table, else the document's own record when the file is one record with
    sub-arrays (the arrays are its parts, reachable with selector=)."""
    refs = [r for r in open_tables(resource) if selector in (None, r.selector)]
    if len(refs) > 1 and selector is None:
        refs = [r for r in refs if r.selector == ROOT_RECORD] or refs
    if len(refs) != 1:
        raise ValueError(f"{path.name}: pass selector=; tables are {[r.selector for r in refs]}")
    return refs[0]


def _as_text(col: pa.ChunkedArray) -> pa.Array:
    if not pa.types.is_nested(col.type):
        return pc.cast(col, pa.string())
    return pa.array(
        [
            None if v is None else json.dumps(v, sort_keys=True, default=str)
            for v in col.to_pylist()
        ],
        pa.string(),
    )


def _concat(tables: list[pa.Table], names: list[str]) -> pa.Table:
    """Resources of one dataset are one logical table, in resource order, with the file each row came from.
    A column that is all-null on one page takes its type from the others; a column whose files disagree on
    the type (text in one, numbers in another) is kept as text."""
    if len(tables) == 1:
        return tables[0]
    seen: dict[str, set[pa.DataType]] = {}
    for t in tables:
        for f in t.schema:
            if not pa.types.is_null(f.type):
                seen.setdefault(f.name, set()).add(f.type)
    clash = {
        n
        for n, ts in seen.items()
        if len(ts) > 1 and not all(pa.types.is_integer(t) or pa.types.is_floating(t) for t in ts)
    }
    fixed = []
    for t, name in zip(tables, names, strict=True):
        for n in clash & set(t.column_names):
            i = t.column_names.index(n)
            t = t.set_column(i, n, _as_text(t.column(i)))
        fixed.append(t.append_column(SOURCE_FILE, pa.array([name] * t.num_rows, pa.string())))
    return pa.concat_tables(fixed, promote_options="permissive")


class Workspace:
    def __init__(
        self,
        root: Path,
        pack: DomainPack,
        *,
        extra_planners: Sequence[Planner] = (),
        extra_resolvers: Sequence[SemanticResolver] = (),
        policy: DisclosurePolicy | None = None,
        max_repairs: int = 2,
        planner_model: str | None = None,
    ) -> None:
        """`planner_model` ("openai:gpt-6-luna", "ollama:qwen3.5:4b"): adds an LLM planner and semantic resolver
        after the pack's recipes and registries, for structures no recipe knows. What the model sees is what the
        disclosure gate grants its sink (ADR-003); an external model sees a restricted dataset at D1 only."""
        self.store, self.pack, self.max_repairs = Store(root), pack, max_repairs
        self.vocab = pack.vocabulary()
        llm_planners: list[Planner] = []
        llm_resolvers: list[SemanticResolver] = []
        if planner_model:
            spec = ModelSpec.parse(planner_model)
            model = make_model(spec)
            llm_planners.append(
                LlmPlanner("llm.plan", model, spec.sink, pack, events=self.store.events_path)
            )
            llm_resolvers.append(
                LlmSemanticResolver(model, spec.sink, pack, events=self.store.events_path)
            )
        self.compiler = Compiler(
            pack=pack,
            vocab=self.vocab,
            gate=Gate(policy or DisclosurePolicy(), self.store.events_path),
            planners=[
                RulePlanner(pack),
                *extra_planners,
                *llm_planners,
                GenericPlanner(PackRef(name=pack.name, version=pack.version)),
            ],
            resolvers=[*pack.resolvers, *extra_resolvers, *llm_resolvers],
            plans=PlanStore(self.store),
            store=self.store,
        )

    def onboard(
        self,
        path: Path,
        *,
        source: str | Source,
        slug: str | None = None,
        selector: str | None = None,
        hints: dict[str, str] | None = None,
        meta: DatasetMeta | None = None,
    ) -> OnboardResult:
        """One call: hash -> open table -> profile -> plan (cache | rules | LLM) -> execute -> verify -> publish.
        Repeating it is a no-op (BuildId is a pure function of inputs); a crash mid-way leaves only a *.partial dir."""
        src = (
            source if isinstance(source, Source) else self.pack.source(source)
        )  # a Source: from outside the pack
        ds = resolve_local(path, src, slug=slug, hints=hints, meta=meta)
        refs = [_select(path, r, selector) for r in ds.resources]
        parts = [read_table(r) for r in refs]
        names = [Path(r.resource.uri).name for r in refs]
        findings = scan(parts, names)
        table = _concat(parts, names)
        prof = profile(
            table, format=refs[0].format, ordered=refs[0].ordered, recognizers=self.pack.recognizers
        )
        compiled = self.compiler.compile(ds, prof, table)
        ctx = ExecContext(
            source_id=ds.source.id,
            dataset_id=ds.id,
            resource_hash=ds.content_hash,
            physical_rows=table.num_rows,
        )
        for attempt in range(self.max_repairs + 1):
            bid = build_id(ds, refs, compiled.bound)
            if self.store.has_build(bid):  # also heals a crash between commit and set_current
                return self._done(
                    ds.id, bid, open_adp(self.store.build_dir(bid)), Outcome.REUSED, compiled
                )
            try:
                with self.store.stage(bid) as stage:
                    adp = publish(
                        stage,
                        ds,
                        refs,
                        compiled.bound,
                        compiled.origin,
                        execute(compiled.bound, table, self.vocab, ctx, stage),
                        findings,
                    )
            except InvariantViolation as v:  # the full data broke what the sample dry-run did not
                if attempt == self.max_repairs:
                    raise
                compiled = self.compiler.repair(ds, prof, table, compiled, v.report)
                continue
            return self._done(ds.id, bid, adp, Outcome.BUILT, compiled)
        raise AssertionError("unreachable: the last attempt returns or raises")

    def _done(
        self, dataset_id: DatasetId, bid: BuildId, adp: Adp, outcome: Outcome, compiled: Compiled
    ) -> OnboardResult:
        self.store.set_current(dataset_id, bid)
        return OnboardResult(
            dataset_id=dataset_id,
            build_id=bid,
            outcome=outcome,
            plan_from_cache=compiled.from_cache,
            arl=int(adp.readiness.level),
            attention=attention(adp, self.pack.join_concepts),
        )

    def onboard_many(self, paths: Sequence[Path], *, source: str) -> list[OnboardResult]:
        return [self.onboard(p, source=source) for p in paths]

    def catalog(self, sink: Sink | None = None) -> Catalog:
        """`sink`: the model that will read tool results; an external one sees public datasets only."""
        return Catalog(
            self.store,
            glossary={e.id: (e.label, *e.aliases) for e in self.pack.endpoints},
            join_concepts=self.pack.join_concepts,
            sink=sink,
            guidance=self.pack.agent_guidance,
        )
