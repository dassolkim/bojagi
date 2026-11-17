"""Drug-discovery recipes: structure -> Plan, plus the curated meaning of TDC's undocumented `Y`."""

from collections.abc import Sequence

from bojagi._types import ConceptId, KindId, SlotName
from bojagi.domains import SemanticRequest
from bojagi.domains.bio._ids import CHEMBL_ID, SMILES
from bojagi.domains.bio._targets import COMPOUND, MEASUREMENT
from bojagi.plan import (
    Col,
    ColumnSlot,
    Ctx,
    Fn,
    Lit,
    PackRef,
    Plan,
    RowCount,
    Sem,
    SemanticBinding,
    Trust,
)
from bojagi.sources import DatasetCard
from bojagi.structure import NUMERIC, TEXT, Structure

PACK = PackRef(name="bio", version="9")


def _s(name: str, *kinds: KindId, names: Sequence[str] = (), **kw) -> ColumnSlot:
    return ColumnSlot(name=SlotName(name), kinds=tuple(kinds), names=tuple(names), **kw)


def _key(slot: str) -> Fn:
    return Fn(name="bio.compound_key", args=(Col(slot=SlotName(slot)),))


def _parent(slot: str) -> Fn:
    return Fn(name="bio.parent_inchikey", args=(Col(slot=SlotName(slot)),))


def _smiles(slot: str) -> Fn:
    col = Col(slot=SlotName(slot))
    return Fn(name="coalesce", args=(Fn(name="bio.canonical_smiles", args=(col,)), col))


def _scaffold(slot: str) -> Fn:
    return Fn(name="bio.murcko_scaffold", args=(Col(slot=SlotName(slot)),))


def _has_key(slot: str) -> Fn:
    """Only rows with no structure at all are dropped (counted by RowsAccounted). A structure RDKit rejects keeps its
    row under an `unparsed:` key, because its measurement is still a valid answer to non-structural questions."""
    return Fn(name="is_not_null", args=(_key(slot),))


# ---- TDC: 3 columns (label, SMILES, number). One Plan for all 5 files; meaning arrives per file. -------------
TDC_PLAN = Plan(
    pack=PACK,
    requires=(
        _s("smiles", SMILES, names=("drug", "x", "smiles")),
        _s("label", TEXT, names=("drug_id", "id", "name")),
        _s("y", NUMERIC, names=("y",), needs_semantics=True),
    ),
    outputs=(
        COMPOUND.spec(
            {
                "compound_key": _key("smiles"),
                "parent_inchikey": _parent("smiles"),
                "smiles": _smiles("smiles"),
                "scaffold": _scaffold("smiles"),
                "name": Fn(name="trim", args=(Col(slot=SlotName("label")),)),
                "chembl_id": Lit(value=None),
            },
            filters=(_has_key("smiles"),),
            distinct_on=("compound_key",),
        ),
        MEASUREMENT.spec(
            {
                "compound_key": _key("smiles"),
                "parent_inchikey": _parent("smiles"),
                "chembl_id": Lit(value=None),
                "endpoint": Sem(slot=SlotName("y"), attr="endpoint"),
                "target_id": Sem(slot=SlotName("y"), attr="target"),
                "target_name": Lit(value=None),
                "activity_comment": Lit(value=None),
                "relation": Lit(value="="),
                "value": Fn(name="cast_double", args=(Col(slot=SlotName("y")),)),
                "unit": Sem(slot=SlotName("y"), attr="unit"),
                "value_nM": Fn(
                    name="convert_unit",
                    args=(
                        Fn(name="cast_double", args=(Col(slot=SlotName("y")),)),
                        Sem(slot=SlotName("y"), attr="unit"),
                        Lit(value="nM"),
                    ),
                ),
                "value_kind": Sem(slot=SlotName("y"), attr="value_kind"),
                "pchembl": Lit(value=None),
                "assay_id": Lit(value=None),
                "document_id": Lit(value=None),
                "source_id": Ctx(attr="source_id"),
                "dataset_id": Ctx(attr="dataset_id"),
                "record_id": Fn(
                    name="concat",
                    args=(Lit(value="row:"), Fn(name="to_text", args=(Ctx(attr="src_row"),))),
                ),
            },
            filters=(_has_key("smiles"),),
            extra_invariants=(RowCount(rule="at_most_input"),),
            units={"value": Sem(slot=SlotName("y"), attr="unit")},
        ),
    ),
)

_BIN, _CONT = "binary", "continuous"
_C = ConceptId("bio.endpoint")
# file stem -> meaning, from the TDC task descriptions and original papers (ADR-004). Trust.INFERRED on purpose:
# Trust.CURATED is for a domain owner to grant after review, and readiness never counts INFERRED as curated.
# Sanity check against the real value ranges: solubility -3.6 (logS), caco2 -6.2 (log Papp), ld50 2.5 (-log mol/kg).
TDC_SEMANTICS: dict[str, SemanticBinding] = {
    "herg": SemanticBinding(
        concept=_C,
        endpoint="herg_blocker",
        target="CHEMBL240",
        value_kind=_BIN,
        trust=Trust.INFERRED,
        evidence=("tdc.registry:herg",),
    ),
    "ames": SemanticBinding(
        concept=_C,
        endpoint="ames_mutagenicity",
        value_kind=_BIN,
        trust=Trust.INFERRED,
        evidence=("tdc.registry:ames",),
    ),
    "caco2_wang": SemanticBinding(
        concept=_C,
        endpoint="caco2_permeability",
        unit="log10(cm/s)",
        transform="log10",
        value_kind=_CONT,
        trust=Trust.INFERRED,
        evidence=("tdc.registry:caco2_wang",),
    ),
    "ld50_zhu": SemanticBinding(
        concept=_C,
        endpoint="ld50_acute_toxicity",
        unit="-log10(mol/kg)",
        transform="neglog10",
        value_kind=_CONT,
        trust=Trust.INFERRED,
        evidence=("tdc.registry:ld50_zhu",),
    ),
    "solubility_aqsoldb": SemanticBinding(
        concept=_C,
        endpoint="aqueous_solubility",
        unit="log10(mol/L)",
        transform="log10",
        value_kind=_CONT,
        trust=Trust.INFERRED,
        evidence=("tdc.registry:solubility_aqsoldb",),
    ),
}


class TdcAdmetRecipe:
    id = "tdc_admet"

    def propose(self, card: DatasetCard, structure: Structure) -> Plan | None:
        kinds = sorted(c.kind for c in structure.columns)
        return (
            TDC_PLAN
            if card.source_id == "tdc" and kinds == sorted([SMILES, TEXT, NUMERIC])
            else None
        )


class TdcRegistrySemantics:
    id = "tdc.registry"

    def resolve(self, req: SemanticRequest) -> dict[SlotName, SemanticBinding]:
        hit = (
            TDC_SEMANTICS.get(req.card.hints.get("file_stem", ""))
            if req.card.source_id == "tdc"
            else None
        )
        return {s.name: hit for s in req.slots if s.name == "y"} if hit else {}


# ---- ChEMBL activity JSON: field names are the API schema (name_required), units and endpoint are per row. ----
def _c(slot: str) -> Col:
    return Col(slot=SlotName(slot))


_CH_VALUE = Fn(name="cast_double", args=(_c("standard_value"),))
# A row with no usable structure is still a measurement of a known compound: key it by ChEMBL id the way KCODE
# does ('chembl:CHEMBL25'). Only a row with neither structure nor id is dropped.
_CH_KEY = Fn(
    name="coalesce",
    args=(
        _key("canonical_smiles"),
        Fn(
            name="when_not_null",
            args=(
                _c("molecule_chembl_id"),
                Fn(name="concat", args=(Lit(value="chembl:"), _c("molecule_chembl_id"))),
            ),
        ),
    ),
)

CHEMBL_PLAN = Plan(
    pack=PACK,
    requires=tuple(
        _s(n, kind, names=(n,), name_required=True, optional=opt)
        for n, kind, opt in [
            ("canonical_smiles", SMILES, False),
            ("molecule_chembl_id", CHEMBL_ID, False),
            ("molecule_pref_name", TEXT, True),
            ("standard_type", TEXT, False),
            ("standard_value", NUMERIC, False),
            ("standard_units", TEXT, True),
            ("standard_relation", TEXT, True),
            ("activity_comment", TEXT, True),
            ("pchembl_value", NUMERIC, True),
            ("target_chembl_id", CHEMBL_ID, True),
            ("target_pref_name", TEXT, True),
            ("assay_chembl_id", CHEMBL_ID, True),
            ("document_chembl_id", CHEMBL_ID, True),
            ("activity_id", NUMERIC, False),
        ]
    ),
    outputs=(
        COMPOUND.spec(
            {
                "compound_key": _key("canonical_smiles"),
                "parent_inchikey": _parent("canonical_smiles"),
                "smiles": _smiles("canonical_smiles"),
                "scaffold": _scaffold("canonical_smiles"),
                "name": Fn(name="trim", args=(_c("molecule_pref_name"),)),
                "chembl_id": _c("molecule_chembl_id"),
            },
            filters=(_has_key("canonical_smiles"),),
            distinct_on=("compound_key",),
        ),
        MEASUREMENT.spec(
            {
                "compound_key": _CH_KEY,
                "parent_inchikey": _parent("canonical_smiles"),
                "chembl_id": _c("molecule_chembl_id"),
                "endpoint": Fn(name="lower", args=(_c("standard_type"),)),
                "target_id": _c("target_chembl_id"),
                "target_name": _c("target_pref_name"),
                "relation": Fn(
                    name="when_not_null",
                    args=(
                        _CH_VALUE,
                        Fn(name="normalize_relation", args=(_c("standard_relation"),)),
                    ),
                ),
                "activity_comment": Fn(name="null_if", args=(_c("activity_comment"),)),
                "value": _CH_VALUE,
                "unit": _c("standard_units"),
                "value_nM": Fn(
                    name="convert_unit",
                    args=(
                        Fn(name="cast_double", args=(_c("standard_value"),)),
                        _c("standard_units"),
                        Lit(value="nM"),
                    ),
                ),
                "value_kind": Lit(value="continuous"),
                "pchembl": Fn(name="cast_double", args=(_c("pchembl_value"),)),
                "assay_id": _c("assay_chembl_id"),
                "document_id": _c("document_chembl_id"),
                "source_id": Ctx(attr="source_id"),
                "dataset_id": Ctx(attr="dataset_id"),
                "record_id": Fn(name="to_text", args=(_c("activity_id"),)),
            },
            filters=(Fn(name="is_not_null", args=(_CH_KEY,)),),
            extra_invariants=(RowCount(rule="at_most_input"),),
        ),
    ),
)


class ChemblActivityRecipe:
    id = "chembl_activity"

    def propose(self, card: DatasetCard, structure: Structure) -> Plan | None:
        names = {c.name for c in structure.columns}
        need = {s.name for s in CHEMBL_PLAN.requires if not s.optional}
        return CHEMBL_PLAN if need <= names else None
