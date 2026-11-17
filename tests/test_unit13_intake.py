"""T6-T10: DOI / repository URL -> verified download -> ADP, replayed against recorded API shapes (no network)."""

import asyncio
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from bojagi.domains.bio import PACK
from bojagi.intake import IntakeError, NeedsCredentials, http_intake, intake
from bojagi.serve.http import build_app
from bojagi.sources import AiUse
from bojagi.workspace import Outcome, Workspace

CSV = b"SMILES,PIC50,USED_AS\nCCO,6.1,Dev\nCCN,5.2,Dev\nc1ccccc1,7.0,Test\n"
MD5 = hashlib.md5(CSV, usedforsecurity=False).hexdigest()
ZEN_FILE = "https://zenodo.org/api/records/5807719/files/hERG_Dataset.csv/content"


def zenodo_record(*, access: str = "open", md5: str = MD5, size: int = len(CSV)) -> dict:
    return {
        "id": 5807719,
        "doi": "10.5281/zenodo.5807719",
        "links": {"self_html": "https://zenodo.org/records/5807719"},
        "metadata": {
            "title": "Highly curated hERG dataset",
            "description": "<p>hERG potency &amp; cardiotoxicity</p>",
            "keywords": ["hERG, Cardiotoxicity, QSAR models"],
            "license": {"id": "cc-by-4.0"},
            "access_right": access,
        },
        "files": [
            {
                "key": "hERG_Dataset.csv",
                "size": size,
                "checksum": f"md5:{md5}",
                "links": {"self": ZEN_FILE},
            },
            {
                "key": "README.pdf",
                "size": 10,
                "checksum": "md5:x",
                "links": {"self": "https://zenodo.org/r.pdf"},
            },
        ],
    }


def figshare_article(aid: int, files: list[tuple[str, str]]) -> dict:
    return {
        "id": aid,
        "title": f"Additional file {aid}",
        "doi": f"10.6084/m9.figshare.{aid}.v1",
        "tags": ["hERG"],
        "license": {"name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
        "url_public_html": f"https://figshare.com/articles/dataset/x/{aid}",
        "files": [
            {"name": n, "size": len(CSV), "computed_md5": MD5, "download_url": u} for n, u in files
        ],
    }


class Replay:
    """Recorded responses by URL path; counts downloads so idempotency is observable."""

    def __init__(self, routes: dict[str, object]) -> None:
        self.routes, self.downloads = routes, 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        key = f"{req.url.host}{req.url.path}"
        if key not in self.routes:
            return httpx.Response(404, json={"error": key})
        body = self.routes[key]
        if isinstance(body, bytes):
            self.downloads += 1
            return httpx.Response(200, content=body)
        return httpx.Response(200, json=body)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    return Workspace(tmp_path / ".airt", pack=PACK)


def test_a_zenodo_doi_becomes_a_searchable_adp_and_a_rerun_downloads_nothing(ws: Workspace) -> None:
    replay = Replay(
        {
            "zenodo.org/api/records/5807719": zenodo_record(),
            "zenodo.org/api/records/5807719/files/hERG_Dataset.csv/content": CSV,
        }
    )

    first = intake(ws, "doi:10.5281/zenodo.5807719", client=replay.client())
    again = intake(ws, "https://zenodo.org/records/5807719", client=replay.client())

    (rec,) = first.records
    assert [r.dataset_id for r in first.onboarded] == ["zenodo/5807719"]
    assert rec.downloaded == ["hERG_Dataset.csv"]
    assert rec.skipped == [("README.pdf", "not a tabular file")]
    assert [r.outcome for r in again.onboarded] == [Outcome.REUSED] and replay.downloads == 1
    cat = ws.catalog()
    assert [h.dataset_id for h in cat.search_datasets("cardiotoxicity")] == ["zenodo/5807719"]
    d = cat.describe_dataset("zenodo/5807719")
    assert d.description == "hERG potency & cardiotoxicity"
    assert "doi:10.5281/zenodo.5807719" in d.identifiers
    assert d.access.license == "CC-BY-4.0" and d.access.ai_use == AiUse.ALLOWED.value
    assert cat.query_sql('SELECT count(*) AS n FROM "zenodo/5807719".data').rows == ((3,),)


def test_a_record_that_is_not_open_is_never_downloaded(ws: Workspace) -> None:
    replay = Replay({"zenodo.org/api/records/5807719": zenodo_record(access="restricted")})

    rep = intake(ws, "doi:10.5281/zenodo.5807719", client=replay.client())

    assert rep.onboarded == [] and replay.downloads == 0
    assert "not open" in rep.records[0].skipped[0][1]


def test_a_checksum_mismatch_is_reported_and_nothing_is_published(ws: Workspace) -> None:
    replay = Replay(
        {
            "zenodo.org/api/records/5807719": zenodo_record(md5="0" * 32),
            "zenodo.org/api/records/5807719/files/hERG_Dataset.csv/content": CSV,
        }
    )

    rep = intake(ws, "doi:10.5281/zenodo.5807719", client=replay.client())

    assert rep.onboarded == []
    assert any("checksum mismatch" in why for _, why in rep.records[0].skipped)
    assert not (ws.store.raw_dir("zenodo", "5807719") / "hERG_Dataset.csv").exists()


def test_a_file_over_the_size_limit_is_skipped_before_download(ws: Workspace) -> None:
    replay = Replay({"zenodo.org/api/records/5807719": zenodo_record(size=10**9)})

    rep = intake(ws, "doi:10.5281/zenodo.5807719", client=replay.client(), max_bytes=1000)

    assert rep.onboarded == [] and replay.downloads == 0
    assert any("limit" in why for _, why in rep.records[0].skipped)


def test_a_figshare_collection_fans_out_to_one_dataset_per_tabular_member(ws: Workspace) -> None:
    dl = "https://ndownloader.figshare.com/files/1"
    replay = Replay(
        {
            "api.figshare.com/v2/collections/5261357/articles": [{"id": 11}, {"id": 12}],
            "api.figshare.com/v2/articles/11": figshare_article(11, [("table.csv", dl)]),
            "api.figshare.com/v2/articles/12": figshare_article(12, [("fig.jpg", "https://x/2")]),
            "ndownloader.figshare.com/files/1": CSV,
        }
    )

    rep = intake(ws, "doi:10.6084/m9.figshare.c.5261357", client=replay.client())

    assert [r.dataset_id for r in rep.onboarded] == ["figshare/11"]
    assert ("12", "no tabular file in this record") in rep.records[1].skipped
    assert ws.catalog().describe_dataset("figshare/11").access.license == "CC-BY-4.0"


def test_an_openaire_link_follows_its_doi(ws: Workspace) -> None:
    replay = Replay(
        {
            "zenodo.org/api/records/5807719": zenodo_record(),
            "zenodo.org/api/records/5807719/files/hERG_Dataset.csv/content": CSV,
        }
    )

    rep = intake(
        ws,
        "https://explore.openaire.eu/search/dataset?pid=10.5281/zenodo.5807719",
        client=replay.client(),
    )

    assert [r.dataset_id for r in rep.onboarded] == ["zenodo/5807719"]


def test_a_dataon_doi_asks_for_credentials_instead_of_guessing(ws: Workspace) -> None:
    replay = Replay({"doi.org/ra/10.22711/idr/1832": [{"DOI": "10.22711/idr/1832", "RA": "KISTI"}]})

    with pytest.raises(NeedsCredentials, match="KISTI"):
        intake(ws, "doi:10.22711/idr/1832", client=replay.client())


def test_an_unknown_url_is_refused_with_what_is_supported(ws: Workspace) -> None:
    with pytest.raises(IntakeError, match="supported"):
        intake(ws, "https://example.org/page", client=Replay({}).client())


def test_the_sidecar_lets_the_downloaded_file_be_onboarded_again_by_path(ws: Workspace) -> None:
    replay = Replay(
        {
            "zenodo.org/api/records/5807719": zenodo_record(),
            "zenodo.org/api/records/5807719/files/hERG_Dataset.csv/content": CSV,
        }
    )
    intake(ws, "doi:10.5281/zenodo.5807719", client=replay.client())
    raw = ws.store.raw_dir("zenodo", "5807719")

    side = json.loads((raw / "_hERG_Dataset.csv.dataset.json").read_text())

    assert side["identifiers"][0] == "doi:10.5281/zenodo.5807719"


def test_post_intake_builds_the_dataset_and_the_running_server_serves_it(ws: Workspace) -> None:
    replay = Replay(
        {
            "zenodo.org/api/records/5807719": zenodo_record(),
            "zenodo.org/api/records/5807719/files/hERG_Dataset.csv/content": CSV,
        }
    )
    app = build_app(ws.catalog(), intake=http_intake(ws, client=replay.client()))
    read_only = build_app(ws.catalog())

    async def go():
        t = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=t, base_url="http://airt.test") as c:
            before = (await c.get("/datasets")).json()
            added = await c.post("/intake", json={"ref": "doi:10.5281/zenodo.5807719"})
            after = (await c.get("/datasets")).json()
            rows = await c.post(
                "/tools/query_sql", json={"sql": 'SELECT count(*) FROM "zenodo/5807719".data'}
            )
            bad = await c.post("/intake", json={"ref": "https://example.org/page"})
        t2 = httpx.ASGITransport(app=read_only)
        async with httpx.AsyncClient(transport=t2, base_url="http://airt.test") as c:
            refused = await c.post("/intake", json={"ref": "doi:10.5281/zenodo.5807719"})
        return before, added, after, rows, bad, refused

    before, added, after, rows, bad, refused = asyncio.run(go())

    assert before == [] and added.status_code == 200
    (rec,) = added.json()["records"]
    assert rec["license"] == "CC-BY-4.0" and rec["downloaded"] == ["hERG_Dataset.csv"]
    assert rec["skipped"] == [{"item": "README.pdf", "why": "not a tabular file"}]
    assert [o["dataset_id"] for o in rec["onboarded"]] == ["zenodo/5807719"]
    assert [d["dataset_id"] for d in after] == ["zenodo/5807719"]
    assert rows.json()["rows"] == [[3]]
    assert bad.status_code == 400 and "supported" in bad.json()["error"]
    assert refused.status_code == 400 and "read-only" in refused.json()["error"]
