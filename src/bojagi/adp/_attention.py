"""What a human must look at before trusting a build further. Derived from the manifest alone, so the operator CLI
and the HTTP API report the same list."""

from collections.abc import Collection

from bojagi._types import ConceptId
from bojagi.adp._model import Adp
from bojagi.structure import Finding


def attention(adp: Adp, join_concepts: Collection[ConceptId] = ()) -> tuple[str, ...]:
    """Readiness open items, then parts of the build that are valid but not fully usable: values the engine could not
    put in the canonical unit, rows with no value in a column other sources join on, and a blocked training export.
    They are reported, never a reason to fail."""
    out = [
        *adp.readiness.open_items,
        *(
            f"{u.table}.{u.column}: {u.rows} rows have unit {u.unit!r}, which is not convertible (the converted value is NULL)"
            for u in adp.provenance.unconverted
        ),
    ]
    out += suspect_values(adp)
    for t in adp.tables:
        for c in t.columns:
            if c.concept in join_concepts and 0 < c.null_rate < 1:
                n = round(c.null_rate * t.rows)
                out.append(
                    f"{t.name}.{c.name} is NULL in {n} of {t.rows} rows: they cannot join other sources on it"
                )
    if not adp.access.training_export_allowed:
        out.append(
            f"training-set export BLOCKED for {adp.dataset_id}: license ai_use is "
            f"{adp.access.license.ai_use.value}"
        )
    return tuple(out)


def suspect_values(adp: Adp, limit: int | None = None) -> tuple[str, ...]:
    """The build's findings as sentences, for operators, cards and agents alike: one per suspect column, then one
    for all columns that exist only in some source files. `limit` caps the per-column lines."""
    lines = [
        _finding(f) for f in adp.findings if f.kind not in ("unit_in_header", "absent_in_resource")
    ]
    if limit is not None and len(lines) > limit:
        lines = [*lines[:limit], f"... {len(lines) - limit} more in manifest.json findings"]
    absent = [
        f.column
        for f in adp.findings
        if f.kind == "absent_in_resource" and not f.column.endswith((".unit", ".remark"))
    ]
    if absent:
        lines.append(
            f"{len(absent)} column(s) exist only in some source files; NULL elsewhere means not recorded there, "
            f"not missing (group by _source_file): {', '.join(absent[:10])}{' ...' if len(absent) > 10 else ''}"
        )
    return tuple(lines)


def _finding(f: Finding) -> str:
    shift = (
        f"; column mean {f.mean_with:.4g} with them, {f.mean_without:.4g} without ({f.shift:+.0%})"
        if f.shift
        else ""
    )
    files = (
        f"; files: {', '.join(f.resources[:3])}{' ...' if len(f.resources) > 3 else ''}"
        if f.resources
        else ""
    )
    return f"suspect values in {f.column} [{f.kind}]: {f.detail or f.value}{shift}{files}"
