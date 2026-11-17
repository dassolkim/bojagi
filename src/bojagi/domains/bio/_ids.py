"""Kind ids of the bio pack. A leaf module so recipes and recognizers can share them without a cycle."""

from bojagi._types import KindId

SMILES, CHEMBL_ID = KindId("chem.smiles"), KindId("bio.chembl_id")
