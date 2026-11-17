from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TDC = ROOT / "data" / "raw" / "tdc"
CHEMBL = ROOT / "data" / "raw" / "chembl" / "CHEMBL240_IC50"


@pytest.fixture(scope="session")
def tdc_files() -> list[Path]:
    if not TDC.exists():
        pytest.skip("data/raw is absent")
    return sorted(TDC.glob("*.tab"))


@pytest.fixture(scope="session")
def chembl_pages() -> list[Path]:
    if not CHEMBL.exists():
        pytest.skip("data/raw is absent")
    return sorted(CHEMBL.glob("page_*.json"))


@pytest.fixture(scope="session")
def onboarded(tmp_path_factory: pytest.TempPathFactory):
    """All five TDC files and the ChEMBL directory, onboarded once per test session (RDKit makes it ~30 s)."""
    if not TDC.exists():
        pytest.skip("data/raw is absent")
    from bojagi.domains.bio import PACK
    from bojagi.workspace import Workspace

    ws = Workspace(tmp_path_factory.mktemp("ws") / ".airt", pack=PACK)
    results = ws.onboard_many(sorted(TDC.glob("*.tab")), source="tdc")
    results.append(ws.onboard(CHEMBL, source="chembl"))
    return ws, results
