"""M3: Croissant 1.1 + RAI derived from the manifest. Deterministic, accepted by the reference validator, readable
back into the same rows, and free of the publisher's local paths."""

import asyncio
import json
import logging
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from bojagi.adp import croissant, croissant_bytes, open_adp

ROOT = Path(__file__).resolve().parents[1]


def _build(ws, ds: str) -> Path:
    return ws.store.build_dir(dict(ws.store.current_builds())[ds])


def test_same_build_same_bytes_and_no_local_paths(onboarded) -> None:
    ws, _ = onboarded
    for ds, adp in ws.catalog().datasets.items():
        again = open_adp(_build(ws, ds))
        data = croissant_bytes(adp)
        assert data == croissant_bytes(again), ds
        text = data.decode()
        assert "file://" not in text and str(ROOT) not in text, ds


def test_manifest_facts_land_in_croissant_and_rai(onboarded) -> None:
    ws, _ = onboarded
    adp = ws.catalog().datasets["chembl/CHEMBL240_IC50"]  # type: ignore[index]
    doc = croissant(adp)
    m = next(r for r in doc["recordSet"] if r["@id"] == "measurement")
    fields = {f["name"]: f for f in m["field"]}
    assert fields["value_nM"]["airt:unit"] == "nM" and fields["value_nM"]["dataType"] == "sc:Float"
    assert [k["@id"] for k in m["key"]] == ["measurement/dataset_id", "measurement/record_id"]
    assert any("not comparable" in x for x in doc["rai:dataLimitations"])
    assert any("ucm" in x for x in doc["rai:dataLimitations"]), (
        "unconverted units are a stated limitation"
    )
    assert doc["airt:readiness"]["level"] == 3 and doc["airt:aiUse"] == "allowed"
    assert doc["license"] == "https://spdx.org/licenses/CC-BY-SA-3.0.html"
    assert len(doc["prov:wasDerivedFrom"]) == 20  # one per JSON page, by hash
    assert {d["sha256"] for d in doc["distribution"]} == {t.sha256 for t in adp.tables}


def test_reference_validator_accepts_it_and_reads_the_rows_back(onboarded) -> None:
    mlc = pytest.importorskip("mlcroissant")
    logging.getLogger("absl").setLevel(logging.ERROR)
    ws, _ = onboarded
    build = _build(ws, "tdc/herg")
    path = build / "croissant.json"
    path.write_bytes(croissant_bytes(open_adp(build)))
    d = mlc.Dataset(jsonld=str(path))
    issues = d.metadata.ctx.issues
    assert (list(issues.errors), list(issues.warnings)) == ([], [])
    rs = next(r for r in d.metadata.record_sets if r.name == "measurement")
    rows = list(d.records(record_set=rs.uuid))
    assert len(rows) == 655
    assert sum(r["measurement/value"] == 1 for r in rows) == 451  # the blockers of eval S3-01


def test_cli_export_and_http_route_serve_the_same_document(onboarded) -> None:
    from bojagi.cli import app
    from bojagi.serve.http import build_app

    ws, _ = onboarded
    out = CliRunner().invoke(app, ["export", "tdc/herg", "--root", str(ws.store.root)])
    assert out.exit_code == 0, out.output
    again = CliRunner().invoke(app, ["export", "tdc/herg", "--root", str(ws.store.root)])
    assert again.output.startswith("same"), again.output
    on_disk = (_build(ws, "tdc/herg") / "croissant.json").read_bytes()

    async def get(path: str) -> httpx.Response:
        t = httpx.ASGITransport(app=build_app(ws.catalog()))
        async with httpx.AsyncClient(transport=t, base_url="http://airt.test") as c:
            return await c.get(path)

    ok = asyncio.run(get("/croissant/tdc/herg"))
    assert ok.headers["content-type"].startswith("application/ld+json")
    assert ok.content == on_disk
    assert json.loads(ok.content)["conformsTo"] == "http://mlcommons.org/croissant/1.1"
    assert asyncio.run(get("/croissant/nope/x")).status_code == 400
    unknown = CliRunner().invoke(app, ["export", "nope/x", "--root", str(ws.store.root)])
    assert unknown.exit_code == 1
