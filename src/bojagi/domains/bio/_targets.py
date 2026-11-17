"""Conformed schemas for the drug-discovery pack. TDC, ChEMBL and K-BDS KCODE all land in these two tables,
which is what lets one SQL answer 'hERG IC50 < 1 uM' across sources and still name the source of every row."""

from bojagi._types import ConceptId, TargetRef
from bojagi.domains import TargetColumn as C
from bojagi.domains import TargetSchema
from bojagi.plan import ExampleQuery, InSet, LossFree, NotNull, Unique

_REL = ("=", "<", "<=", ">", ">=", "~")

MEASUREMENT = TargetSchema(
    ref=TargetRef("bio.measurement@4"),
    table="measurement",
    merge="append",
    doc="One row per reported measurement of a compound. Long format: endpoint says what was measured.",
    primary_key=("dataset_id", "record_id"),
    columns=(
        C(
            name="compound_key",
            dtype="text",
            nullable=False,
            concept=ConceptId("bio.compound_key"),
            description="Full InChIKey of the compound (exact structure incl. salt and charge). Joins to "
            "compound.compound_key across all sources.",
        ),
        C(
            name="parent_inchikey",
            dtype="text",
            nullable=True,
            concept=ConceptId("bio.parent_inchikey"),
            description="InChIKey of the neutralized largest fragment (charge parent). Join on this to match "
            "salt/solvate/charge forms of one drug across sources.",
        ),
        C(
            name="endpoint",
            dtype="text",
            nullable=False,
            concept=ConceptId("bio.endpoint"),
            description="What was measured: ic50, ki, herg_blocker, aqueous_solubility, ames_mutagenicity... "
            "Rows with different endpoints are not comparable.",
        ),
        C(
            name="chembl_id",
            dtype="text",
            nullable=True,
            concept=ConceptId("bio.chembl_id"),
            description="CHEMBL molecule id as the source states it (ChEMBL activities, KCODE rows with DB type "
            "ChEMBL). NULL when the source names the compound otherwise (PubChem CID) or by structure only (TDC). "
            "Join on this to compare sources that carry no structure.",
        ),
        C(
            name="target_id",
            dtype="text",
            nullable=True,
            concept=ConceptId("bio.target"),
            description="ChEMBL target id when the endpoint is target-specific (hERG/KCNH2 = CHEMBL240).",
        ),
        C(
            name="target_name",
            dtype="text",
            nullable=True,
            description="Target preferred name as the source reports it.",
        ),
        C(
            name="relation",
            dtype="text",
            nullable=True,
            description="'=' exact. '>' / '>=' means the true value is at least `value` (censored). "
            "For 'below X' claims keep only '=', '<', '<='. NULL when `value` is NULL or the source states no "
            "relation (kept as NULL, not read as '=').",
        ),
        C(
            name="value",
            dtype="double",
            nullable=True,
            description="Numeric result as reported, in `unit`. NULL when the source reports no number "
            "(see `activity_comment`). For a binary endpoint (a label, `unit` NULL: hERG blocker, toxicity) "
            "1 = positive (blocker, toxic, active) and 0 = negative: count positives with `value = 1`.",
        ),
        C(
            name="unit",
            dtype="text",
            nullable=True,
            description="Unit of `value` as reported (nM, uM, log(mol/L)...). NULL for unitless labels.",
        ),
        C(
            name="value_nM",
            dtype="double",
            nullable=True,
            concept=ConceptId("bio.concentration_nM"),
            unit="nM",
            description="`value` converted to nM. NULL when `value` is NULL (no number reported) or when the unit "
            "is not a concentration (not convertible); `activity_comment` tells which: a row with `value` NOT NULL "
            "and `value_nM` NULL is the second case. Never compare it across other endpoints.",
        ),
        C(
            name="activity_comment",
            dtype="text",
            nullable=True,
            description="The source's free-text outcome note ('Not Active', 'Not Determined', 'Inhibition < 50% @ 10 uM "
            "and thus dose-reponse curve not measured'). NULL when the source gives none. On a row without `value` "
            "it is the only record of what happened; 'Not Determined' / 'ND' mean untested or unmeasurable, "
            "a 'below x%' note means a recorded inactive result.",
        ),
        C(
            name="value_kind",
            dtype="text",
            nullable=False,
            description="continuous | binary | categorical.",
        ),
        C(
            name="pchembl",
            dtype="double",
            nullable=True,
            description="-log10(molar IC50/Ki/...), ChEMBL-normalized; NULL elsewhere.",
        ),
        C(
            name="assay_id",
            dtype="text",
            nullable=True,
            description="Source assay identifier (CHEMBL assay id).",
            evidence=True,
        ),
        C(
            name="document_id",
            dtype="text",
            nullable=True,
            description="Source publication/document id.",
            evidence=True,
        ),
        C(
            name="source_id",
            dtype="text",
            nullable=False,
            description="Origin system: tdc | chembl | kbds.",
        ),
        C(
            name="dataset_id",
            dtype="text",
            nullable=False,
            description="Dataset this row came from. Cite with record_id.",
        ),
        C(
            name="record_id",
            dtype="text",
            nullable=False,
            description="Stable row id inside the dataset (activity_id, or row:<n>).",
        ),
    ),
    invariants=(
        NotNull(
            cols=(
                "compound_key",
                "endpoint",
                "value_kind",
                "source_id",
                "dataset_id",
                "record_id",
            )
        ),
        InSet(col="relation", values=_REL),
        InSet(col="value_kind", values=("continuous", "binary", "categorical")),
        Unique(cols=("dataset_id", "record_id")),
    ),
    caveats=(
        "Cross-endpoint and cross-unit values are not comparable; filter on endpoint (and unit) first.",
        "TDC labels (herg_blocker, ames_mutagenicity) are binary classes, not IC50 values.",
        "Rows without a number are kept: `value`, `value_nM` and `relation` are NULL and `activity_comment` says "
        "what the source recorded. `value_nM IS NULL` therefore means either 'no number reported' (`value` IS NULL) "
        "or 'not convertible to nM' (`value` NOT NULL, non-concentration unit). Statistics over `value_nM` skip "
        "these rows; counts of rows or documents include them, so filter `value IS NOT NULL` when you mean "
        "'measured'.",
    ),
    examples=(
        ExampleQuery(
            question="Compounds with hERG IC50 below 1 uM, with their sources",
            sql="SELECT m.compound_key, m.chembl_id, m.value_nM, m.relation, m.source_id, m.dataset_id, "
            "m.record_id, m.document_id FROM measurement m "
            "WHERE m.endpoint = 'ic50' AND m.target_id = 'CHEMBL240' AND m.value_nM < 1000 "
            "AND m.relation IN ('=', '<', '<=') ORDER BY m.value_nM",
        ),
    ),
)

COMPOUND = TargetSchema(
    ref=TargetRef("bio.compound@2"),
    table="compound",
    merge="append",
    doc=(
        "One row per distinct compound structure within a dataset. The conformed view keeps one row per "
        "(dataset_id, compound_key), so filtering by dataset_id is exact; count compounds across sources "
        "with count(DISTINCT compound_key)."
    ),
    primary_key=("compound_key",),
    columns=(
        C(
            name="compound_key",
            dtype="text",
            nullable=False,
            concept=ConceptId("bio.compound_key"),
            description="Full InChIKey (exact structure).",
        ),
        C(
            name="parent_inchikey",
            dtype="text",
            nullable=True,
            concept=ConceptId("bio.parent_inchikey"),
            description="InChIKey of the neutralized largest fragment (charge parent).",
        ),
        C(
            name="smiles",
            dtype="text",
            nullable=False,
            concept=ConceptId("chem.smiles"),
            description="RDKit-canonical SMILES.",
        ),
        C(
            name="scaffold",
            dtype="text",
            nullable=True,
            concept=ConceptId("chem.scaffold"),
            description="Bemis-Murcko scaffold SMILES (RDKit defaults); '' for acyclic molecules. "
            "Group by it for scaffold splits.",
        ),
        C(
            name="name",
            dtype="text",
            nullable=True,
            description="The source's own name or label for the compound (TDC Drug_ID, KCODE compound code; "
            "may be a placeholder like 'Drug 12'). Report it when asked how the source identifies a compound.",
        ),
        C(
            name="chembl_id",
            dtype="text",
            nullable=True,
            concept=ConceptId("bio.chembl_id"),
            description="CHEMBL molecule id if the source knows it.",
        ),
    ),
    invariants=(
        NotNull(cols=("compound_key", "smiles")),
        Unique(cols=("compound_key",)),
        LossFree(cols=("smiles",)),
    ),
)
