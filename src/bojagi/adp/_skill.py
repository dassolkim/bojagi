"""SKILL.md: the agent-facing card of one ADP, rendered from the manifest and nothing else."""

from bojagi.adp._attention import suspect_values
from bojagi.adp._model import Adp


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _short(rule: str, limit: int = 90) -> str:
    """A rule as the card shows it: the manifest keeps the full expression, the card keeps the line readable."""
    return rule if len(rule) <= limit else rule[: limit - 1] + "…"


CARD_FINDINGS = 12


def render_skill(adp: Adp) -> str:
    r, a = adp.readiness, adp.access
    export = (
        "allowed"
        if a.training_export_allowed
        else "BLOCKED (license ai_use not allowed or unknown)"
    )
    lines = [
        f"# {adp.title} (`{adp.dataset_id}`)",
        "",
        adp.description or f"Dataset from source `{adp.source_id}`.",
        "",
        f"- Readiness: ARL {int(r.level)} ({r.level.name}). Build `{adp.build_id}`.",
        f"- Access: {a.access_class.value}. License: {a.license.spdx or 'unknown'}. Training-set export: {export}.",
    ]
    if (ev := adp.evaluation) is not None:
        lines.append(
            f"- Agent evaluation: {ev.passed}/{ev.runs} scenario runs passed ({ev.questions} questions, "
            f"{ev.model}, {ev.condition}, {ev.ran_at[:10]})."
        )
    if r.open_items:
        lines += ["- Open items before trusting it further:", *(f"  - {i}" for i in r.open_items)]
    if suspect := suspect_values(adp, limit=CARD_FINDINGS):
        lines += [
            "- Suspect source values (reported, not changed; exclude them when an aggregate matters):",
            *(f"  - {x}" for x in suspect),
        ]
    for slot, sb in adp.semantics.items():
        lines.append(
            f"- Meaning of source column `{slot}`: endpoint `{sb.endpoint}`"
            f"{f', target {sb.target}' if sb.target else ''}"
            f"{f', unit {sb.unit}' if sb.unit else ''}, {sb.value_kind}, trust {sb.trust.value}."
        )
    for t in adp.tables:
        lines += ["", f"## Table `{t.name}` ({t.rows} rows of {t.rows_in} source rows)", "", t.doc]
        if t.conforms_to:
            lines.append(
                f"\nConforms to `{t.conforms_to}`. Primary key: {', '.join(t.primary_key)}."
            )
        if t.dropped_by_filter or t.dropped_by_dedupe:
            lines.append(
                f"\nDropped on purpose: {t.dropped_by_filter} by filters, "
                f"{t.dropped_by_dedupe} duplicate rows (counted in provenance)."
            )
            lines += [f"- filter `{rule}` rejected {n} rows" for rule, n in t.filter_drops]
        if t.caveats:
            lines += ["", "Do not:", *(f"- {c}" for c in t.caveats)]
        lines += ["", "| column | type | unit | null % | meaning |", "|---|---|---|---|---|"]
        for c in t.columns:
            lines.append(
                f"| `{c.name}` | {c.dtype} | {_cell(c.unit or '')} | {c.null_rate * 100:.1f} "
                f"| {_cell(c.description)} |"
            )
        changed = [c for c in t.columns if c.changed]
        if changed:
            lines += ["", "Values the plan changed (rows, of those passing the filters):"]
            for c in changed:
                ch = c.changed
                assert ch is not None
                parts = [
                    f"{k} {v}"
                    for k, v in (
                        ("nulled", ch.nulled),
                        ("rewritten", ch.rewritten),
                        ("filled", ch.filled),
                    )
                    if v
                ]
                lines.append(
                    f"- `{c.name}` from `{ch.source}` by `{_short(ch.rule)}`: {', '.join(parts)}"
                )
        if t.examples:
            lines += ["", "Example queries (verified at publish):"]
            for e in t.examples:
                lines += [f"- {e.question}", "  ```sql", f"  {e.sql}", "  ```"]
    p = adp.provenance
    lines += [
        "",
        "## Provenance",
        "",
        f"Plan `{p.plan_hash[:12]}` ({p.plan_origin.planner}), engine `{p.engine}`. "
        f"Invariants {'all passed' if p.verification.ok else 'FAILED'}.",
        "Every row has `_row_id`; the `get_provenance` tool maps it to the source file and line or array index.",
        "",
    ]
    return "\n".join(lines)
