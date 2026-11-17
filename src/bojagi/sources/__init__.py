"""Where data comes from and what it is called. Owns dataset identity and content hashing.

Public: the model, `resolve_local`. Remote adapters (K-BDS Open API, ChEMBL REST, data.go.kr DCAT) are added
here as functions returning `Dataset`; nothing downstream changes.
"""

from bojagi.sources._model import (
    AccessClass,
    AiUse,
    Dataset,
    DatasetCard,
    DatasetMeta,
    License,
    Resource,
    Source,
    read_meta,
    resolve_local,
    sidecar_path,
)

__all__ = [
    "AccessClass",
    "AiUse",
    "Dataset",
    "DatasetCard",
    "DatasetMeta",
    "License",
    "Resource",
    "Source",
    "read_meta",
    "resolve_local",
    "sidecar_path",
]
