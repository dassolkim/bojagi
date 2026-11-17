"""Croissant 1.1 + RAI metadata for one ADP, derived from its manifest alone (no LLM, no clock): the same build
gives the same bytes. It sits next to manifest.json, so its relative contentUrls resolve to the Parquet tables.

What has no Croissant or RAI property (units, concepts, readiness gates, the access class, agent-facing example
queries) goes under the `airt:` prefix rather than being forced into a property that means something else.
"""

import json
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlparse

from bojagi.adp._model import Adp, ColumnEntry, TableEntry

CROISSANT_1_1 = "http://mlcommons.org/croissant/1.1"
AIRT_NS = "urn:airt:"
CONTEXT: dict[str, Any] = {
    "@language": "en",
    "@vocab": "https://schema.org/",
    "sc": "https://schema.org/",
    "cr": "http://mlcommons.org/croissant/",
    "rai": "http://mlcommons.org/croissant/RAI/",
    "dct": "http://purl.org/dc/terms/",
    "prov": "http://www.w3.org/ns/prov#",
    "airt": AIRT_NS,
    "citeAs": "cr:citeAs",
    "column": "cr:column",
    "conformsTo": "dct:conformsTo",
    "data": {"@id": "cr:data", "@type": "@json"},
    "dataType": {"@id": "cr:dataType", "@type": "@vocab"},
    "examples": {"@id": "cr:examples", "@type": "@json"},
    "extract": "cr:extract",
    "field": "cr:field",
    "fileObject": "cr:fileObject",
    "fileSet": "cr:fileSet",
    "format": "cr:format",
    "includes": "cr:includes",
    "isLiveDataset": "cr:isLiveDataset",
    "jsonPath": "cr:jsonPath",
    "key": "cr:key",
    "md5": "cr:md5",
    "recordSet": "cr:recordSet",
    "references": "cr:references",
    "source": "cr:source",
    "transform": "cr:transform",
    "equivalentProperty": "cr:equivalentProperty",
    "arrayShape": "cr:arrayShape",
    "containedIn": "cr:containedIn",
    "isArray": "cr:isArray",
    "fileProperty": "cr:fileProperty",
    "parentField": "cr:parentField",
    "path": "cr:path",
    "regex": "cr:regex",
    "repeated": "cr:repeated",
    "replace": "cr:replace",
    "samplingRate": "cr:samplingRate",
    "separator": "cr:separator",
    "subField": "cr:subField",
    "name": {"@container": "@language"},
    "description": {"@container": "@language"},
}
_DTYPES = {
    "text": "sc:Text",
    "double": "sc:Float",
    "float": "sc:Float",
    "bigint": "sc:Integer",
    "int": "sc:Integer",
    "integer": "sc:Integer",
    "boolean": "sc:Boolean",
    "bool": "sc:Boolean",
    "date": "sc:Date",
    "timestamp": "sc:DateTime",
}


def _license(adp: Adp) -> str | None:
    lic = adp.access.license
    if lic.url:
        return lic.url
    return f"https://spdx.org/licenses/{lic.spdx}.html" if lic.spdx else None


def _doi(adp: Adp) -> str | None:
    for i in adp.identifiers:
        low = i.lower()
        if low.startswith("doi:"):
            return "https://doi.org/" + i[4:]
        if low.startswith("10."):
            return "https://doi.org/" + i
        if "doi.org/10." in low:
            return i
    return None


def _field(t: TableEntry, c: ColumnEntry) -> dict[str, Any]:
    f: dict[str, Any] = {
        "@type": "cr:Field",
        "@id": f"{t.name}/{c.name}",
        "name": c.name,
        "description": c.description or c.name,
        "dataType": _DTYPES.get(c.dtype.lower(), "sc:Text"),
        "source": {"fileObject": {"@id": t.path}, "extract": {"column": c.name}},
    }
    if c.unit:
        f["airt:unit"] = c.unit
    if c.concept:
        f["airt:concept"] = c.concept
    f["airt:nullRate"] = c.null_rate
    if c.lineage:
        f["prov:wasDerivedFrom"] = [
            {"airt:sourceSlot": lin.source_slot, "airt:sourceColumn": lin.source_column}
            for lin in c.lineage
        ]
    return f


def _raw(adp: Adp) -> list[dict[str, Any]]:
    """Source files by name and hash only: a local path would leak the publisher's file system."""
    seen: dict[str, dict[str, Any]] = {}
    for r in adp.provenance.resources:
        res = r.ref.resource
        u = urlparse(res.uri)
        name = PurePosixPath(u.path).name if u.scheme == "file" else res.uri
        seen.setdefault(
            res.content_hash,
            {
                "@type": "cr:FileObject",
                "@id": f"raw/{res.content_hash[:12]}",
                "name": name,
                "sha256": res.content_hash,
                "contentSize": f"{res.size_bytes} B",
                "encodingFormat": res.media_type or r.ref.format,
            },
        )
    return list(seen.values())


def _preprocessing(adp: Adp) -> list[str]:
    p = adp.provenance
    steps = [
        f"Plan {p.plan_hash[:16]} by planner '{p.plan_origin.planner}'"
        + (f" (model {p.plan_origin.model})" if p.plan_origin.model else "")
        + f", executed by {p.engine}; the full plan is in manifest.json.",
    ]
    for t in adp.tables:
        steps.append(
            f"{t.name}: {t.rows} rows from {t.rows_in} source rows; {t.dropped_by_filter} dropped by filters, "
            f"{t.dropped_by_dedupe} duplicates removed."
        )
        steps += [f"{t.name}: filter {rule} rejected {n} rows." for rule, n in t.filter_drops if n]
    steps += [
        f"{len(p.verification.results)} invariants checked, "
        f"{sum(r.violations for r in p.verification.results)} violations."
    ]
    return steps


def _limitations(adp: Adp) -> list[str]:
    out = [f"{t.name}: {c}" for t in adp.tables for c in t.caveats]
    out += [
        f"{u.table}.{u.column}: {u.rows} rows in unit '{u.unit}' were not converted (left NULL)."
        for u in adp.provenance.unconverted
    ]
    return out


def croissant(adp: Adp) -> dict[str, Any]:
    """The Croissant 1.1 JSON-LD document for this build."""
    doc: dict[str, Any] = {
        "@context": CONTEXT,
        "@type": "sc:Dataset",
        "conformsTo": CROISSANT_1_1,
        "@id": f"{AIRT_NS}dataset:{adp.dataset_id}:{adp.build_id}",
        "name": adp.title,
        "description": adp.description
        or f"Agent-ready data product '{adp.dataset_id}' built by airt from source '{adp.source_id}'.",
        "creator": {"@type": "sc:Organization", "name": adp.source_id},
        "datePublished": adp.provenance.built_at[:10],
        "version": f"0.0.0+{adp.build_id}",  # no release numbering: semver build metadata names the build
        "url": adp.landing_page or f"{AIRT_NS}dataset:{adp.dataset_id}",
        "keywords": list(adp.keywords),
        "identifier": list(adp.identifiers),
    }
    if lic := _license(adp):
        doc["license"] = lic
    doi = _doi(adp)
    doc["citeAs"] = doi or (
        f"{adp.title}. Source: {adp.source_id}. airt build {adp.build_id} ({adp.provenance.built_at[:10]})."
    )
    if doi:
        doc["sameAs"] = doi
    doc["distribution"] = [
        {
            "@type": "cr:FileObject",
            "@id": t.path,
            "name": t.path,
            "contentUrl": t.path,
            "encodingFormat": "application/x-parquet",
            "sha256": t.sha256,
        }
        for t in adp.tables
    ]
    doc["recordSet"] = [
        {
            "@type": "cr:RecordSet",
            "@id": t.name,
            "name": t.name,
            "description": t.doc or t.name,
            "key": [{"@id": f"{t.name}/{k}"} for k in t.primary_key],
            "field": [_field(t, c) for c in t.columns],
            "airt:rows": t.rows,
            **({"airt:conformsTo": t.conforms_to} if t.conforms_to else {}),
            **(
                {
                    "airt:exampleQueries": [
                        {"question": e.question, "sql": e.sql} for e in t.examples
                    ]
                }
                if t.examples
                else {}
            ),
        }
        for t in adp.tables
    ]
    missing = [
        f"{t.name}.{c.name}: {c.null_rate:.1%} null"
        for t in adp.tables
        for c in t.columns
        if c.null_rate > 0
    ]
    doc |= {
        "rai:dataCollection": f"Records of source system '{adp.source_id}', read from "
        f"{len({r.ref.resource.content_hash for r in adp.provenance.resources})} source file(s) listed in "
        "prov:wasDerivedFrom.",
        "rai:dataCollectionRawData": "; ".join(
            f"{f['name']} (sha256 {f['sha256']})" for f in _raw(adp)
        ),
        "rai:dataPreprocessingProtocol": _preprocessing(adp),
        "rai:dataLimitations": _limitations(adp),
        "rai:dataCollectionMissingData": "; ".join(missing) or "No missing values.",
        "rai:personalSensitiveInformation": (
            "Declared to contain personal data."
            if adp.access.contains_pii
            else "None declared by the source registration (not scanned)."
        ),
        "rai:dataUseCases": f"AI training use per license policy: {adp.access.license.ai_use.value}. "
        f"Readiness ARL {int(adp.readiness.level)}.",
        "prov:wasDerivedFrom": _raw(adp),
        "prov:wasGeneratedBy": {
            "@type": "prov:Activity",
            "prov:label": "airt onboard",
            "prov:endedAtTime": adp.provenance.built_at,
            "airt:engine": adp.provenance.engine,
            "airt:planHash": adp.provenance.plan_hash,
            "airt:planner": adp.provenance.plan_origin.planner,
        },
        "airt:accessClass": adp.access.access_class.value,
        "airt:aiUse": adp.access.license.ai_use.value,
        "airt:readiness": {
            "level": int(adp.readiness.level),
            "gates": [
                {"name": g.name, "level": int(g.level), "status": g.status.value}
                for g in adp.readiness.gates
            ],
            "openItems": list(adp.readiness.open_items),
        },
        "airt:agentCard": "SKILL.md",
    }
    return doc


def croissant_bytes(adp: Adp) -> bytes:
    return (json.dumps(croissant(adp), ensure_ascii=False, indent=1) + "\n").encode()
