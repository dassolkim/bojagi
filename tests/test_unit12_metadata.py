"""T3: catalog text (title, description, keywords, DOI) reaches the ADP, search and describe_dataset."""

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bojagi.cli import app
from bojagi.domains.bio import PACK
from bojagi.sources import DatasetMeta, sidecar_path
from bojagi.workspace import Outcome, Workspace

HERG = Path(__file__).resolve().parents[1] / "data" / "raw" / "tdc" / "herg.tab"
META = {
    "title": "hERG blockers (TDC)",
    "description": "Cardiotoxicity screen: does a compound block the hERG potassium channel.",
    "keywords": ["cardiotoxicity", "QT prolongation"],
    "identifiers": ["doi:10.5281/zenodo.5807719"],
    "landing_page": "https://zenodo.org/records/5807719",
}


@pytest.fixture
def herg(tmp_path: Path) -> Path:
    if not HERG.exists():
        pytest.skip("data/raw/tdc absent")
    return Path(shutil.copy(HERG, tmp_path / "herg.tab"))


def test_sidecar_metadata_is_searchable_and_described(herg: Path, tmp_path: Path) -> None:
    sidecar_path(herg).write_text(json.dumps(META))
    ws = Workspace(tmp_path / ".airt", pack=PACK)

    ws.onboard(herg, source="tdc")

    cat = ws.catalog()
    assert [h.dataset_id for h in cat.search_datasets("cardiotoxicity")] == ["tdc/herg"]
    assert [h.dataset_id for h in cat.search_datasets("10.5281/zenodo.5807719")] == ["tdc/herg"]
    d = cat.describe_dataset("tdc/herg")
    assert d.title == META["title"] and d.description == META["description"]
    assert d.identifiers == ("doi:10.5281/zenodo.5807719",)
    assert d.landing_page == META["landing_page"]


def test_explicit_metadata_wins_over_the_sidecar(herg: Path, tmp_path: Path) -> None:
    sidecar_path(herg).write_text(json.dumps(META))
    ws = Workspace(tmp_path / ".airt", pack=PACK)

    ws.onboard(herg, source="tdc", meta=DatasetMeta(title="given by the caller"))

    assert ws.catalog().describe_dataset("tdc/herg").title == "given by the caller"


def test_editing_metadata_publishes_a_new_build(herg: Path, tmp_path: Path) -> None:
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    first = ws.onboard(herg, source="tdc")

    again = ws.onboard(herg, source="tdc")
    edited = ws.onboard(herg, source="tdc", meta=DatasetMeta(keywords=("cardiotoxicity",)))

    assert again.outcome is Outcome.REUSED
    assert edited.outcome is Outcome.BUILT and edited.build_id != first.build_id
    assert ws.catalog().search_datasets("cardiotoxicity")[0].dataset_id == "tdc/herg"


def test_cli_takes_metadata_options(herg: Path, tmp_path: Path) -> None:
    root = tmp_path / ".airt"
    args = ["onboard", str(herg), "--source", "tdc", "--root", str(root)]
    args += ["--keyword", "cardiotoxicity", "--identifier", "doi:10.5281/zenodo.5807719"]

    result = CliRunner().invoke(app, args)

    assert result.exit_code == 0, result.output
    d = Workspace(root, pack=PACK).catalog().describe_dataset("tdc/herg")
    assert d.keywords == ("cardiotoxicity",) and d.identifiers == ("doi:10.5281/zenodo.5807719",)
