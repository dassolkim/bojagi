"""LLM planner and semantic resolver behind the same protocols as the rules (ADR-002 T2/T3). Optional extra:
bojagi[agents]; this file is the only place in `planning` that imports pydantic-ai, and only inside the methods.

The model never writes a Plan directly. It returns a `Proposal`: the structure's slots and, for each of the
pack's target schemas, one expression per target column. The planner builds the Plan through
`TargetSchema.spec`, so dtypes, invariants, docs and caveats come from the pack and cannot drift, and the
Compiler then runs the same checks as for a recipe plan (check_plan, match_slots, dry-run, repair). What the
model sees is exactly what the disclosure gate granted (`req.view`), rendered as text; what it did is logged as
an `llm_call` event with token counts and a prompt hash, never with data.
"""

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from bojagi._types import ConceptId, Frozen, SlotName, TargetRef
from bojagi.domains import DomainPack, SemanticRequest
from bojagi.plan import ColumnSlot, Expr, Plan, RowCount, SemanticBinding, Trust
from bojagi.planning._compiler import PlanRequest
from bojagi.planning._gate import Disclosed, Sink, Tier
from bojagi.store import append_jsonl

MAX_LOCAL_RETRIES = (
    2  # proposals the pack cannot even turn into a Plan (unknown target, missing columns)
)


class TargetMapping(Frozen):
    target: TargetRef  # one of the pack's target schemas, e.g. "bio.measurement@4"
    exprs: dict[str, Expr]  # every column of that target -> its expression
    filters: tuple[Expr, ...] = ()  # boolean expressions; a row failing one is dropped and counted
    distinct_on: tuple[
        str, ...
    ] = ()  # output columns that identify a row; the first occurrence is kept


class Proposal(Frozen):
    """The model's answer. `requires` names the source columns the plan reads, as typed slots."""

    requires: tuple[ColumnSlot, ...]
    targets: tuple[TargetMapping, ...]
    rationale: str = ""


class SemanticProposal(Frozen):
    """The model's reading of one value column. `confident` false means 'do not bind': the chain moves on."""

    confident: bool
    endpoint: str = ""  # an id from the pack's endpoint registry
    target: str | None = None
    unit: str | None = None  # a unit the pack knows, or null
    value_kind: Literal["continuous", "binary", "categorical"] = "continuous"
    transform: Literal["none", "log10", "neglog10"] = "none"
    evidence: tuple[str, ...] = ()  # where in the card the meaning is stated


def _usage(result: Any) -> Any:
    u = result.usage
    return u if hasattr(u, "input_tokens") else u()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _render_view(view: Disclosed) -> str:
    c = view.card
    out = [
        f"# Dataset `{c.id}` (source {c.source_id}, access {c.access.value})",
        f"Title: {c.title}",
        f"Description: {c.description[:3000] or '(none)'}",
        f"Keywords: {', '.join(c.keywords) or '(none)'}",
    ]
    if c.hints:
        out.append("Hints: " + json.dumps(c.hints, ensure_ascii=False))
    if view.structure is not None:
        s = view.structure
        out += [
            "",
            f"## Structure ({s.format}, {s.n_rows} rows)",
            "| column | kind | storage | nulls | distinct | min | max | frequent values |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for col in s.columns:
            top = ", ".join(f"{v} ({n})" for v, n in col.top_values[:8])
            out.append(
                f"| {col.name} | {col.kind} | {col.storage} | {col.n_null} | {col.n_distinct} | "
                f"{'' if col.min is None else col.min} | {'' if col.max is None else col.max} | {top} |"
            )
            if col.null_markers:
                out.append(
                    f"|  | missing-value markers in this column: {', '.join(col.null_markers)} | | | | | | |"
                )
    if view.sample is not None:
        sm = view.sample
        out += [
            "",
            f"## Sample rows (masked, {len(sm.rows)} of them)",
            "| " + " | ".join(sm.columns) + " |",
        ]
        out.append("|" + "---|" * len(sm.columns))
        for row in sm.rows[:12]:
            out.append("| " + " | ".join("" if v is None else str(v)[:60] for v in row) + " |")
    return "\n".join(out)


def _render_targets(pack: DomainPack) -> str:
    out = []
    for t in pack.targets:
        out += [
            f"## Target `{t.ref}` -> table `{t.table}` ({t.merge}; primary key {list(t.primary_key)})",
            t.doc,
            "",
            "| column | dtype | nullable | description |",
            "|---|---|---|---|",
        ]
        for c in t.columns:
            out.append(f"| {c.name} | {c.dtype} | {c.nullable} | {c.description} |")
        out.append(
            "Invariants: "
            + "; ".join(
                json.dumps(i.model_dump(mode="json"), ensure_ascii=False) for i in t.invariants
            )
        )
        out.append("")
    return "\n".join(out)


def _render_vocabulary(req: PlanRequest) -> str:
    return "\n".join(
        f"- `{f['name']}` ({'variadic' if f['arity'] is None else f['arity']} args) -> {f['returns']}: {f.get('doc', '')}"
        for f in req.vocabulary
    )


SYSTEM = """You compile a transformation plan for one tabular dataset into the domain pack's target schemas.

Return a Proposal. Rules:
1. `requires`: one ColumnSlot per source column the plan reads. `kinds` = that column's kind exactly as the
   structure lists it; `names` = [the column name, lowercased]; `name_required` = true. Mark a slot
   `needs_semantics` = true when it holds measured values whose meaning (what endpoint, what unit) is not stated
   in the data itself; the dataset's semantic binding then supplies it.
2. Expressions are JSON objects: {"kind":"col","slot":S} reads a slot; {"kind":"lit","value":V} a constant;
   {"kind":"fn","name":F,"args":[...]} calls a vocabulary function; {"kind":"ctx","attr":A} with A in
   source_id | dataset_id | resource_hash | src_row; {"kind":"sem","slot":S,"attr":A} with A in
   endpoint | target | unit | value_kind | transform reads the semantic binding of a needs_semantics slot.
3. A plan is cached by STRUCTURE and reused for other datasets of the same shape, so the meaning of a value
   column (endpoint, unit, target, value_kind) must come from `sem` or from the data, never from a literal.
   Literals are fine for conventions ('=' when the source reports exact values only, NULL for absent fields).
4. Fill EVERY column of a target you emit; emit every target the data can fill (a measurement table whenever
   there is a value, a compound table whenever there is a structure). `source_id` and `dataset_id` are ctx.
   `record_id` must be unique per source row: a unique id column via to_text, else
   concat('row:', to_text(ctx src_row)).
5. Convert values to the canonical unit with convert_unit(value, unit, 'nM'); unit may be a `sem` unit. A
   p-scale value (pIC50) has unit '-log10(M)'. Keep the reported value and unit in `value` / `unit`.
6. Prefer NULL (lit null) over a guess. A filter drops rows and is counted; use it only for rows that cannot be
   a measurement (no compound at all).
7. On a repair request, the prior proposal and the diagnostics are given: change only what the diagnostics name.
"""


class LlmPlanner:
    """T2/T3 planner. Model id comes from settings (ADR-002), never a literal here."""

    def __init__(
        self,
        id: str,
        model: Any,
        sink: Sink,
        pack: DomainPack,
        *,
        max_tier: Tier = Tier.D2_SAMPLE,
        events: Path | None = None,
        agent_factory: Callable[[Any, type, str], Any] | None = None,
    ) -> None:
        self.id, self.model, self.sink, self.max_tier, self.pack = id, model, sink, max_tier, pack
        self.events = events
        self.deterministic = False
        self._agent_factory = agent_factory or _agent
        self.calls = 0

    def propose(self, req: PlanRequest) -> Plan | None:
        if req.view.structure is None:
            return None  # the gate gave D0 only: nothing to plan from
        diagnostics = list(req.diagnostics)
        prior_text = (
            json.dumps(req.prior.model_dump(mode="json"), ensure_ascii=False) if req.prior else ""
        )
        for _ in range(1 + MAX_LOCAL_RETRIES):
            prompt = self._prompt(req, prior_text, diagnostics)
            proposal = self._ask(Proposal, prompt, req.view)
            if proposal is None:
                return None
            try:
                return self._to_plan(proposal)
            except (ValueError, KeyError, ValidationError) as e:
                diagnostics = [f"proposal rejected: {str(e)[:300]}"]
                prior_text = json.dumps(proposal.model_dump(mode="json"), ensure_ascii=False)
        return None

    def _prompt(self, req: PlanRequest, prior: str, diagnostics: list[str]) -> str:
        parts = [
            _render_view(req.view),
            "",
            "# Target schemas",
            _render_targets(self.pack),
            "# Vocabulary functions (the only functions a plan may call)",
            _render_vocabulary(req),
            "",
            "Endpoint ids the pack knows: " + ", ".join(e.id for e in self.pack.endpoints),
            "Units the pack knows: " + ", ".join(sorted(set(self.pack.units.aliases.values()))),
            "Target ids the pack knows: "
            + "; ".join(f"{k} = {', '.join(v)}" for k, v in self.pack.target_glossary.items()),
        ]
        if prior:
            parts += [
                "",
                "# Prior proposal (rejected)",
                prior,
                "# Diagnostics",
                *(f"- {d}" for d in diagnostics),
            ]
        return "\n".join(parts)

    def _to_plan(self, p: Proposal) -> Plan:
        by_ref = {t.ref: t for t in self.pack.targets}
        outputs = []
        for m in p.targets:
            if m.target not in by_ref:
                raise ValueError(f"unknown target {m.target}; known: {sorted(by_ref)}")
            outputs.append(
                by_ref[m.target].spec(
                    m.exprs,
                    filters=m.filters,
                    distinct_on=m.distinct_on,
                    extra_invariants=(RowCount(rule="at_most_input"),),
                )
            )
        if not outputs:
            raise ValueError("no target mapped")
        from bojagi.plan import PackRef

        return Plan(
            pack=PackRef(name=self.pack.name, version=self.pack.version),
            requires=p.requires,
            outputs=tuple(outputs),
        )

    def _ask(self, output_type: type, prompt: str, view: Disclosed) -> Any:
        agent = self._agent_factory(self.model, output_type, SYSTEM)
        self.calls += 1
        rec: dict[str, Any] = {
            "t": datetime.now(UTC).isoformat(),
            "event": "llm_call",
            "planner": self.id,
            "model": self.sink.name,
            "dataset": view.card.id,
            "tier": int(view.tier),
            "prompt_sha256": _sha(prompt),
            "output_type": output_type.__name__,
        }
        try:
            result = agent.run_sync(prompt)
        except (
            Exception
        ) as e:  # network, refusal, validation retries exhausted: not a plan, not a crash
            rec |= {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
            self._log(rec)
            return None
        u = _usage(result)
        rec |= {"ok": True, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens}
        self._log(rec)
        return result.output

    def _log(self, rec: dict) -> None:
        if self.events is not None:
            append_jsonl(self.events, rec)


SEMANTIC_SYSTEM = """You read a dataset's catalog text and the names and statistics of its value columns, and say
what one value column measures, using the domain pack's endpoint ids and units only. Answer `confident` = false
unless the catalog text states the meaning (then cite where in `evidence`). Never guess from a column name alone.
"""


class LlmSemanticResolver:
    """Proposes SemanticBinding(trust=INFERRED) from catalog text and column names (D0/D1 only, no values).
    Inferred meaning is usable but caps readiness below L3 until a person curates it."""

    id = "llm.semantics"

    def __init__(
        self,
        model: Any,
        sink: Sink,
        pack: DomainPack,
        *,
        events: Path | None = None,
        agent_factory: Callable[[Any, type, str], Any] | None = None,
        votes: int = 3,
    ) -> None:
        self.model, self.sink, self.pack, self.events = model, sink, pack, events
        self._agent_factory = agent_factory or _agent
        self.votes = max(1, votes)
        self.concept = next(
            (
                c.concept
                for t in pack.targets
                for c in t.columns
                if c.name == "endpoint" and c.concept
            ),
            ConceptId(f"{pack.name}.endpoint"),
        )

    def resolve(self, req: SemanticRequest) -> dict[SlotName, SemanticBinding]:
        """One binding per slot, only when `votes` independent answers agree on endpoint, unit and target and
        each names things the pack knows; otherwise nothing (the chain moves on, the generic plan publishes at
        L1). Agreement across samples is the confidence signal; a single answer is a guess."""
        out: dict[SlotName, SemanticBinding] = {}
        for slot in req.slots:
            prompt = self._prompt(req, slot)
            answers: list[SemanticProposal] = []
            for _ in range(self.votes):
                sp = self._ask(prompt, req.card.id)
                if sp is None:
                    break
                answers.append(sp)
            if len(answers) < self.votes:
                continue
            rejected = self._reject(answers)
            self._log(
                {
                    "t": datetime.now(UTC).isoformat(),
                    "event": "semantic_vote",
                    "planner": self.id,
                    "dataset": req.card.id,
                    "slot": slot.name,
                    "votes": [
                        (a.endpoint, a.unit, a.target) if a.confident else None for a in answers
                    ],
                    "bound": not rejected,
                    **({"rejected": rejected} if rejected else {}),
                }
            )
            if rejected:
                continue
            sp = answers[0]
            out[slot.name] = SemanticBinding(
                concept=self.concept,
                endpoint=sp.endpoint,
                target=sp.target,
                unit=self.pack.units.aliases.get(sp.unit, sp.unit) if sp.unit else None,
                value_kind=sp.value_kind,
                transform=sp.transform,
                trust=Trust.INFERRED,
                evidence=(f"llm:{self.sink.name} x{self.votes}", *sp.evidence),
            )
        return out

    def _reject(self, answers: list[SemanticProposal]) -> str:
        endpoints = {e.id for e in self.pack.endpoints}
        units = set(self.pack.units.aliases) | set(self.pack.units.aliases.values())
        canon = lambda u: self.pack.units.aliases.get(u, u) if u else None  # noqa: E731
        keys = {(a.endpoint, canon(a.unit), a.target) if a.confident else None for a in answers}
        if None in keys:
            return "not confident"
        if len(keys) > 1:
            return f"answers disagree: {sorted(keys, key=str)}"
        sp = answers[0]
        if sp.endpoint not in endpoints:
            return f"unknown endpoint {sp.endpoint!r}"
        if sp.unit is not None and sp.unit not in units:
            return f"unknown unit {sp.unit!r}"
        if sp.target is not None and sp.target not in self.pack.target_glossary:
            return f"unknown target {sp.target!r}"
        return ""

    def _prompt(self, req: SemanticRequest, slot: ColumnSlot) -> str:
        units = set(self.pack.units.aliases) | set(self.pack.units.aliases.values())
        st = req.stats.get(slot.name)
        stats = (
            f"nulls {st.n_null}, distinct {st.n_distinct}, min {st.min}, max {st.max}"
            + (
                f", frequent values {', '.join(v for v, _ in st.top_values[:8])}"
                if st.top_values
                else ""
            )
            + (f", missing markers {', '.join(st.null_markers)}" if st.null_markers else "")
            if st is not None
            else "(no statistics)"
        )
        return "\n".join(
            [
                f"# Dataset `{req.card.id}`",
                f"Title: {req.card.title}",
                f"Description: {req.card.description[:3000] or '(none)'}",
                f"Keywords: {', '.join(req.card.keywords) or '(none)'}",
                f"Hints: {json.dumps(req.card.hints, ensure_ascii=False)}",
                "",
                f"Value column: `{req.columns[slot.name]}` (slot {slot.name}); statistics: {stats}",
                "Use the range to tell a p-scale (-log10(M), typically 2..12) from a concentration.",
                "Endpoints: "
                + "; ".join(
                    f"{e.id} = {e.label} ({e.kind}{', ' + e.canonical_unit if e.canonical_unit else ''})"
                    for e in self.pack.endpoints
                ),
                "Units: " + ", ".join(sorted(units)),
                "Target ids (use one when the endpoint is measured against it, else null): "
                + "; ".join(f"{k} = {', '.join(v)}" for k, v in self.pack.target_glossary.items()),
            ]
        )

    def _ask(self, prompt: str, dataset: str) -> SemanticProposal | None:
        agent = self._agent_factory(self.model, SemanticProposal, SEMANTIC_SYSTEM)
        rec: dict[str, Any] = {
            "t": datetime.now(UTC).isoformat(),
            "event": "llm_call",
            "planner": self.id,
            "model": self.sink.name,
            "dataset": dataset,
            "tier": int(Tier.D1_STRUCTURE),
            "prompt_sha256": _sha(prompt),
            "output_type": "SemanticProposal",
        }
        try:
            result = agent.run_sync(prompt)
        except Exception as e:
            rec |= {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
            self._log(rec)
            return None
        u = _usage(result)
        rec |= {"ok": True, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens}
        self._log(rec)
        return result.output

    def _log(self, rec: dict) -> None:
        if self.events is not None:
            append_jsonl(self.events, rec)


def _agent(model: Any, output_type: type, system: str) -> Any:
    from pydantic_ai import Agent

    return Agent(model, output_type=output_type, system_prompt=system, retries=2)
