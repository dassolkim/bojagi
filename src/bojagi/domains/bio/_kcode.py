"""K-BDS KCODE profiling export (xlsx). Columns arrive in Korean; rows are long-format measurements of a compound
named only by a database id (ChEMBL, PubChem CID), so the Plan has a measurement table and no compound table.

How headers bind: a ColumnSlot lists lowercase `names` (aliases) and `name_required=True`, so the slot takes the
column whose lowercased header is one of them, and nothing else. The core knows no Korean; this file is the
only place that does.
"""

from collections.abc import Sequence

from bojagi._types import SlotName
from bojagi.domains.bio._ids import CHEMBL_ID
from bojagi.domains.bio._recipes import PACK, _s
from bojagi.domains.bio._targets import MEASUREMENT
from bojagi.plan import Col, Ctx, Fn, FnSpec, Lit, Plan, RowCount
from bojagi.sources import DatasetCard
from bojagi.structure import NULL, NUMERIC, TEXT, Structure

NULL_MARKERS = (
    "해당 없음",
    "해당없음",
    "해당사항 없음",
    "해당사항없음",
    "보고되지 않음",
    "N/A",
    "NA",
    "n.d.",
    "-",
)

# ChEMBL target id -> the UniProt accessions and names KCODE rows use for it. Evidence for a mapping is the
# row's own Uniprot ID / 표적 명; a target not listed gets NULL, never a guess.
KNOWN_TARGETS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "CHEMBL240": (
        ("Q12809",),
        ("herg", "kcnh2", "kv11.1", "potassium voltage-gated channel subfamily h member 2"),
    ),
}


def _lits(xs: tuple[str, ...]) -> str:
    return ", ".join("'" + x.replace("'", "''") + "'" for x in xs)


def _target_id_sql(a: Sequence[str]) -> str:
    whens = " ".join(
        f"WHEN upper(trim({a[0]})) IN ({_lits(tuple(u.upper() for u in up))}) "
        f"OR lower(trim({a[1]})) IN ({_lits(names)}) THEN '{cid}'"
        for cid, (up, names) in KNOWN_TARGETS.items()
    )
    return f"(CASE {whens} ELSE NULL END)"


def _db_prefix(db: str) -> str:
    d = f"lower(trim({db}))"
    return (
        f"coalesce(CASE {d} WHEN 'chembl' THEN 'chembl' WHEN 'pubchem cid' THEN 'pubchem' "
        f"ELSE regexp_replace({d}, '\\s+', '_', 'g') END, 'unknown')"
    )


KCODE_FNS = (
    # bio.compound_ref(db_type, id) -> 'chembl:CHEMBL25' | 'pubchem:2244' | '<db>:<id>': the key of a compound
    # known only by a database id. It matches no InChIKey on purpose.
    FnSpec(
        "bio.compound_ref",
        2,
        "text",
        lambda a: f"({_db_prefix(a[0])} || ':' || trim({a[1]}))",
        doc="bio.compound_ref(db_type, id) -> 'chembl:CHEMBL25' / 'pubchem:2244': the key of a compound known "
        "only by a database id (no structure); it never matches an InChIKey.",
    ),
    # bio.chembl_id_of(db_type, id): the CHEMBL id when the row says its DB is ChEMBL, else NULL.
    FnSpec(
        "bio.chembl_id_of",
        2,
        "text",
        lambda a: (
            f"(CASE WHEN lower(trim({a[0]})) = 'chembl' AND upper(trim({a[1]})) LIKE 'CHEMBL%' "
            f"THEN upper(trim({a[1]})) END)"
        ),
        doc="bio.chembl_id_of(db_type, id): the CHEMBL id when db_type says ChEMBL and id looks like one, else NULL.",
    ),
    FnSpec(
        "bio.target_id",
        2,
        "text",
        _target_id_sql,
        doc="bio.target_id(uniprot, target_name): the pack's target id (CHEMBL240 for hERG/KCNH2/Q12809) from "
        "either, else NULL.",
    ),
)

_TXT = (TEXT, NULL)
SLOTS = (
    _s("prefix", TEXT, names=("prefix",), name_required=True),
    _s("db_type", TEXT, names=("db type", "db_type"), name_required=True),
    _s(
        "compound_id",
        CHEMBL_ID,
        TEXT,
        NUMERIC,
        names=("화합물 id", "compound id"),
        name_required=True,
    ),
    _s("concept", TEXT, names=("개념", "concept"), name_required=True),
    _s("value", NUMERIC, TEXT, names=("수치", "value"), name_required=True),
    _s("relation", *_TXT, names=("관계", "relation"), name_required=True, optional=True),
    _s("unit", *_TXT, names=("단위", "unit"), name_required=True, optional=True),
    _s("target_name", *_TXT, names=("표적 명", "target name"), name_required=True, optional=True),
    _s("uniprot", *_TXT, names=("uniprot id", "uniprot"), name_required=True, optional=True),
    _s("reference", *_TXT, names=("참고문헌", "reference"), name_required=True, optional=True),
)


def _c(slot: str) -> Col:
    return Col(slot=SlotName(slot))


def _clean(slot: str) -> Fn:
    return Fn(name="null_if", args=(_c(slot), *(Lit(value=m) for m in NULL_MARKERS)))


_VALUE = Fn(name="parse_number", args=(_clean("value"),))
_DB, _ID = _c("db_type"), _c("compound_id")
_REF = Fn(name="bio.compound_ref", args=(_DB, _ID))
_RECORD = Fn(name="trim", args=(_c("prefix"),))
_ENDPOINT = Fn(name="lower", args=(Fn(name="trim", args=(_c("concept"),)),))
# KCODE convention: a blank relation cell is an exact value.
_RELATION = Fn(
    name="normalize_relation",
    args=(Fn(name="coalesce", args=(_clean("relation"), Lit(value="="))),),
)
_UNIT = Fn(name="canonical_unit", args=(_clean("unit"),))

KCODE_PLAN = Plan(
    pack=PACK,
    requires=SLOTS,
    outputs=(
        MEASUREMENT.spec(
            {
                "compound_key": _REF,
                "parent_inchikey": Lit(value=None),
                "chembl_id": Fn(name="bio.chembl_id_of", args=(_DB, _ID)),
                "endpoint": _ENDPOINT,
                "target_id": Fn(
                    name="bio.target_id", args=(_clean("uniprot"), _clean("target_name"))
                ),
                "target_name": _clean("target_name"),
                "activity_comment": Lit(value=None),
                "relation": _RELATION,
                "value": _VALUE,
                "unit": _UNIT,
                "value_nM": Fn(name="convert_unit", args=(_VALUE, _clean("unit"), Lit(value="nM"))),
                "value_kind": Lit(value="continuous"),
                "pchembl": Lit(value=None),
                "assay_id": Lit(value=None),
                "document_id": _clean("reference"),
                "source_id": Ctx(attr="source_id"),
                "dataset_id": Ctx(attr="dataset_id"),
                "record_id": _RECORD,
            },
            filters=(
                Fn(name="is_not_null", args=(_VALUE,)),
                Fn(name="is_not_null", args=(_REF,)),
                Fn(name="is_not_null", args=(_RECORD,)),
            ),
            distinct_on=("record_id", "compound_key", "endpoint", "relation", "value", "unit"),
            extra_invariants=(RowCount(rule="at_most_input"),),
            extra_caveats=(
                "KCODE names a compound by database id only, so compound_key is '<db>:<id>' (chembl:CHEMBL25, "
                "pubchem:2244) and no compound row exists. Join other sources on chembl_id; PubChem rows have none.",
                "unit is NULL when the unit cell is not a unit the pack knows (a concept name, 해당사항 없음); "
                "value then stays as reported and value_nM is NULL.",
                "Rows without a numeric value are filtered out (counted in filter_drops). Exact duplicates "
                "(same record id and values) are kept once (counted in dropped_by_dedupe).",
            ),
        ),
    ),
)


class KbdsKcodeRecipe:
    id = "kbds_kcode"

    def propose(self, card: DatasetCard, structure: Structure) -> Plan | None:
        if card.source_id != "kbds":
            return None
        have = {c.name.lower() for c in structure.columns}
        need = [s for s in KCODE_PLAN.requires if not s.optional]
        return KCODE_PLAN if all(have & set(s.names) for s in need) else None
