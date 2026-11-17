"""Chemistry knowledge: column recognizers and the RDKit functions plans may call.

RDKit is the pack's hard dependency (extra `chem`). It is imported lazily so that importing the pack, listing
its vocabulary, or validating a plan does not need it; recognizing SMILES columns and executing do.
"""

import hashlib
import re
from collections.abc import Sequence
from functools import cache, lru_cache
from typing import Any

from bojagi.domains.bio._ids import CHEMBL_ID, SMILES
from bojagi.plan import FnSpec

_SMILES_CHARS = re.compile(r"^[A-Za-z0-9@+\-\[\]()\\/=#$%.:*]+$")
_STRUCTURAL = re.compile(r"[()\[\]=#@/\\]|(\d).*\1")
_CHEMBL_ID = re.compile(r"CHEMBL\d+")


@cache
def _chem() -> Any:
    try:
        from rdkit import Chem, rdBase
    except ImportError as e:
        raise ImportError("the bio pack needs RDKit: uv pip install 'bojagi[chem]'") from e
    rdBase.DisableLog("rdApp.*")
    return Chem


@lru_cache(
    maxsize=1 << 17
)  # a plan evaluates the same SMILES several times per row (key, filter, invariants)
def canonical_smiles(smiles: str | None) -> str | None:
    if smiles is None:
        return None
    chem = _chem()
    mol = chem.MolFromSmiles(smiles)
    return None if mol is None else chem.MolToSmiles(mol)


@lru_cache(maxsize=1 << 17)
def inchikey(smiles: str | None) -> str | None:
    if smiles is None:
        return None
    chem = _chem()
    mol = chem.MolFromSmiles(smiles)
    return None if mol is None else chem.MolToInchiKey(mol) or None


UNPARSED = "unparsed:"


def compound_key(smiles: str | None) -> str | None:
    """InChIKey, or `unparsed:<sha1 of the raw string>` when RDKit rejects the structure (aqsoldb has two N-oxides
    with impossible valence). The measurement is real even if the structure is not, so the row keeps a stable key
    that matches nothing else. NULL only when the source has no structure at all."""
    if smiles is None:
        return None
    return inchikey(smiles) or UNPARSED + hashlib.sha1(smiles.encode()).hexdigest()[:16]


@lru_cache(maxsize=1 << 17)
def parent_inchikey(smiles: str | None) -> str | None:
    """InChIKey of the charge parent: largest fragment, neutralized (RDKit MolStandardize). Salt, solvate and
    charge forms of one drug share it, so cross-source joins can match them when the full key differs."""
    if smiles is None:
        return None
    chem = _chem()
    mol = chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    from rdkit.Chem.MolStandardize import rdMolStandardize

    try:
        parent = rdMolStandardize.ChargeParent(mol)
    except Exception:  # RDKit raises plain ValueError/RuntimeError on odd valences
        return None
    return chem.MolToInchiKey(parent) or None


@lru_cache(maxsize=1 << 17)
def murcko_scaffold(smiles: str | None) -> str | None:
    """Bemis-Murcko scaffold SMILES, RDKit defaults. Acyclic molecules give '' (a scaffold class of their own)."""
    if smiles is None:
        return None
    chem = _chem()
    mol = chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    from rdkit.Chem.Scaffolds import MurckoScaffold

    return MurckoScaffold.MurckoScaffoldSmiles(mol=mol)


class SmilesRecognizer:
    """A value is SMILES when it is one space-free token with SMILES structure (branch, bond, ring digit pair or
    bracket atom) AND RDKit parses it. The parse is what keeps URLs (`qudt_units`) and words (`standard_type`)
    out; the structural test keeps plain words like `CCO`-shaped names out. High precision, so it may enter
    the Fingerprint."""

    kind, specificity, high_precision = SMILES, 10, True

    def score(self, values: Sequence[str]) -> float:
        if not values:
            return 0.0
        chem = _chem()
        hit = sum(
            len(v) >= 3
            and _SMILES_CHARS.match(v) is not None
            and _STRUCTURAL.search(v) is not None
            and chem.MolFromSmiles(v) is not None
            for v in values
        )
        return hit / len(values)


class ChemblIdRecognizer:
    kind, specificity, high_precision = CHEMBL_ID, 20, True

    def score(self, values: Sequence[str]) -> float:
        if not values:
            return 0.0
        return sum(_CHEMBL_ID.fullmatch(v) is not None for v in values) / len(values)


def rdkit_fn(name: str, udf: Any, *, normalizes: bool = False, doc: str = "") -> FnSpec:
    """Unparseable SMILES become NULL and are caught by NotNull(compound_key), never silently kept."""
    sql_name = name.replace(".", "_")
    return FnSpec(
        name,
        1,
        "text",
        lambda a: f"{sql_name}({a[0]})",
        requires=("rdkit",),
        udf=udf,
        normalizes=normalizes,
        doc=doc,
    )
