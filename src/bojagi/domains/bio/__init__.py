"""Drug-discovery pack (pilot). `from bojagi.domains.bio import PACK`."""

from bojagi._types import ConceptId
from bojagi.domains import DomainPack, Endpoint, Scenario
from bojagi.domains.bio._chem import (
    ChemblIdRecognizer,
    SmilesRecognizer,
    canonical_smiles,
    compound_key,
    inchikey,
    murcko_scaffold,
    parent_inchikey,
    rdkit_fn,
)
from bojagi.domains.bio._kcode import KCODE_FNS, KNOWN_TARGETS, NULL_MARKERS, KbdsKcodeRecipe
from bojagi.domains.bio._recipes import (
    PACK as PACK_REF,
)
from bojagi.domains.bio._recipes import (
    ChemblActivityRecipe,
    TdcAdmetRecipe,
    TdcRegistrySemantics,
)
from bojagi.domains.bio._targets import COMPOUND, MEASUREMENT
from bojagi.plan import UnitTable
from bojagi.sources import AccessClass, AiUse, License, Source

_UNITS = UnitTable(
    aliases={
        "nm": "nM",
        "nM": "nM",
        "%": "%",
        "um": "uM",
        "uM": "uM",
        "μM": "uM",
        "µM": "uM",
        "mM": "mM",
        "pM": "pM",
        "M": "M",
        "umol/L": "uM",
        "nmol/L": "nM",
        "mmol/L": "mM",
        "mol/L": "M",
        "-log10(M)": "-log10(M)",
        "-log(M)": "-log10(M)",
        "p(M)": "-log10(M)",
    },
    base={
        "pM": ("concentration", 1e-12),
        "nM": ("concentration", 1e-9),
        "uM": ("concentration", 1e-6),
        "mM": ("concentration", 1e-3),
        "M": ("concentration", 1.0),
    },
    neg_log={"-log10(M)": ("concentration", 1.0)},  # pIC50, pKi, pChEMBL
)

_ENDPOINTS = (
    Endpoint(
        id="ic50",
        label="IC50",
        kind="continuous",
        canonical_unit="nM",
        aliases=("half maximal inhibitory concentration",),
    ),
    Endpoint(id="ki", label="Ki", kind="continuous", canonical_unit="nM"),
    Endpoint(
        id="herg_blocker",
        label="hERG blocker (binary)",
        kind="binary",
        aliases=("hERG inhibition", "KCNH2 block", "Kv11.1"),
    ),
    Endpoint(id="ames_mutagenicity", label="Ames mutagenicity (binary)", kind="binary"),
    Endpoint(
        id="caco2_permeability",
        label="Caco-2 permeability",
        kind="continuous",
        canonical_unit="log10(cm/s)",
    ),
    Endpoint(
        id="ld50_acute_toxicity",
        label="LD50 acute toxicity",
        kind="continuous",
        canonical_unit="-log10(mol/kg)",
    ),
    Endpoint(
        id="aqueous_solubility",
        label="Aqueous solubility (logS)",
        kind="continuous",
        canonical_unit="log10(mol/L)",
    ),
)

PACK = DomainPack(
    name=PACK_REF.name,
    version=PACK_REF.version,
    sources=(
        Source(
            id="tdc",
            title="Therapeutics Data Commons",
            homepage="https://tdcommons.ai",
            access=AccessClass.PUBLIC,
            license=License(spdx="CC-BY-4.0", ai_use=AiUse.ALLOWED),
        ),  # TODO verify per-dataset licenses
        Source(
            id="chembl",
            title="ChEMBL",
            homepage="https://www.ebi.ac.uk/chembl",
            access=AccessClass.PUBLIC,
            license=License(spdx="CC-BY-SA-3.0", ai_use=AiUse.ALLOWED),
        ),
        Source(
            id="kbds",
            title="K-BDS KCODE",
            homepage="https://kbds.re.kr",
            access=AccessClass.RESTRICTED,
            license=License(ai_use=AiUse.UNKNOWN),
        ),  # terms unverified (research/10)
    ),
    recognizers=(SmilesRecognizer(), ChemblIdRecognizer()),
    fns=(
        rdkit_fn(
            "bio.inchikey", inchikey, doc="SMILES -> InChIKey; NULL when RDKit cannot parse it."
        ),
        rdkit_fn(
            "bio.compound_key",
            compound_key,
            doc="SMILES -> the compound identity key (InChIKey, or 'unparsed:<text>' when RDKit cannot parse "
            "it, so the row is kept). Use for compound_key; NULL only when the SMILES is NULL.",
        ),
        rdkit_fn(
            "bio.canonical_smiles",
            canonical_smiles,
            normalizes=True,  # a respelling, not a new value
            doc="SMILES -> RDKit canonical SMILES; NULL when unparsable (wrap in coalesce with the source).",
        ),
        rdkit_fn(
            "bio.parent_inchikey",
            parent_inchikey,
            doc="SMILES -> InChIKey of the parent (largest fragment, neutralised): salts and charge forms of "
            "one compound share it.",
        ),
        *KCODE_FNS,
        rdkit_fn(
            "bio.murcko_scaffold", murcko_scaffold, doc="SMILES -> Bemis-Murcko scaffold SMILES."
        ),
    ),
    units=_UNITS,
    endpoints=_ENDPOINTS,
    targets=(MEASUREMENT, COMPOUND),
    null_markers=NULL_MARKERS,
    recipes=(TdcAdmetRecipe(), ChemblActivityRecipe(), KbdsKcodeRecipe()),
    resolvers=(TdcRegistrySemantics(),),
    join_concepts=(ConceptId("bio.chembl_id"),),
    target_glossary={cid: (*names, *up) for cid, (up, names) in KNOWN_TARGETS.items()},
    agent_guidance=(
        "Activity data: `measurement` holds one row per reported value (endpoint, target_id, value, unit, "
        "value_nM, relation) and `compound` one row per structure. A binary endpoint stores value 1 = positive "
        "(blocker, toxic) and 0 = negative. compound.name is the source's own label for the compound."
    ),
    scenarios=(
        Scenario(
            id="herg_ic50_lt_1uM",
            question="List compounds with hERG IC50 < 1 uM, with sources",
            expected_sql=MEASUREMENT.examples[0].sql,
        ),
    ),
)
__all__ = ["PACK"]
