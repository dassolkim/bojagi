"""E1/E2: model strings become models in one place, keys come from .env, and a catalog opened for an external
model behaves as if restricted datasets did not exist, while logging every call that left."""

import json
from pathlib import Path

import pytest

from bojagi.serve._catalog import AgentError
from bojagi.serve.models import MissingKey, ModelSpec, load_env, make_model

ROOT = Path(__file__).resolve().parents[1]
HERG = ROOT / "data" / "raw" / "tdc" / "herg.tab"
needs_raw = pytest.mark.skipif(not HERG.exists(), reason="data/raw is absent")


def test_spec_parsing_and_locality() -> None:
    assert ModelSpec.parse("ollama:qwen3.5:4b").name == "qwen3.5:4b"
    assert ModelSpec.parse("ollama:qwen3.5:4b").sink.locality == "local"
    assert ModelSpec.parse("openai:gpt-4o").sink.locality == "external"
    assert ModelSpec.parse("anthropic:claude-sonnet-5-5").sink.name == "anthropic:claude-sonnet-5-5"
    for bad in ("gpt-4o", "azure:gpt-4o", "openai:"):
        with pytest.raises(ValueError, match="provider"):
            ModelSpec.parse(bad)


def test_missing_key_names_the_variable_before_any_call() -> None:
    with pytest.raises(MissingKey, match="OPENAI_API_KEY"):
        make_model("openai:gpt-4o", env={})
    with pytest.raises(MissingKey, match="ANTHROPIC_API_KEY"):
        make_model("anthropic:claude-sonnet-5-5", env={})


def test_openai_compatible_base_url_and_ollama_host() -> None:
    m = make_model(
        "openai:gpt-sol", env={"OPENAI_API_KEY": "k", "OPENAI_BASE_URL": "http://llm.example/v1"}
    )
    assert "llm.example" in str(m.client.base_url)
    assert (
        type(make_model("openai:gpt-6-luna", env={"OPENAI_API_KEY": "k"})).__name__
        == "OpenAIResponsesModel"
    )
    o = make_model("ollama:qwen3.5:4b", env={"OLLAMA_HOST": "http://box:11434/"})
    assert str(o.client.base_url).startswith("http://box:11434/v1")


def test_load_env_does_not_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    f = tmp_path / ".env"
    f.write_text("# keys\nAIRT_T_A='from-file'\nAIRT_T_B=from-file\nAIRT_T_EMPTY=\n")
    monkeypatch.setenv("AIRT_T_B", "already-set")
    monkeypatch.delenv("AIRT_T_A", raising=False)
    monkeypatch.delenv("AIRT_T_EMPTY", raising=False)
    load_env(f)
    import os

    assert os.environ["AIRT_T_A"] == "from-file"
    assert os.environ["AIRT_T_B"] == "already-set"
    assert "AIRT_T_EMPTY" not in os.environ


@pytest.fixture(scope="module")
def mixed(tmp_path_factory: pytest.TempPathFactory):
    """The same hERG file twice: as public TDC data and declared as restricted K-BDS data."""
    if not HERG.exists():
        pytest.skip("data/raw is absent")
    from bojagi.domains.bio import PACK
    from bojagi.workspace import Workspace

    ws = Workspace(tmp_path_factory.mktemp("ext") / ".airt", pack=PACK)
    ws.onboard(HERG, source="tdc")
    restricted = ws.onboard(HERG, source="kbds")
    return ws, restricted.dataset_id


@needs_raw
def test_external_catalog_hides_restricted_datasets_everywhere(mixed) -> None:
    ws, hidden = mixed
    local, ext = ws.catalog(), ws.catalog(sink=ModelSpec.parse("openai:gpt-4o").sink)
    assert hidden in local.datasets and hidden not in ext.datasets
    assert all(h.dataset_id != hidden for h in ext.search_datasets("herg blocker"))
    with pytest.raises(AgentError):
        ext.describe_dataset(hidden)
    table = local.datasets[hidden].tables[0].name
    with pytest.raises(AgentError):
        ext.query_sql(f'SELECT count(*) FROM "{hidden}".{table}')
    sources = ext.query_sql("SELECT DISTINCT source_id FROM measurement").rows
    assert sources == (("tdc",),)
    rid = local.query_sql(f'SELECT _row_id FROM "{hidden}".{table} LIMIT 1').rows[0][0]
    assert local.get_provenance(hidden, table, rid)
    with pytest.raises(AgentError):
        ext.get_provenance(hidden, table, rid)


@needs_raw
def test_external_tool_calls_are_logged_without_rows(mixed) -> None:
    ws, _ = mixed
    ext = ws.catalog(sink=ModelSpec.parse("openai:gpt-4o").sink)
    before = ws.store.events_path.read_text().count("\n") if ws.store.events_path.exists() else 0
    ext.tools()["query_sql"](sql="SELECT record_id, value FROM measurement LIMIT 3")
    lines = ws.store.events_path.read_text().splitlines()[before:]
    events = [json.loads(x) for x in lines if '"external_disclosure"' in x]
    assert [(e["sink"], e["tool"], e["ok"], e["items"]) for e in events] == [
        ("openai:gpt-4o", "query_sql", True, 3)
    ]
    assert "rows" not in events[0]
    n = len(ws.store.events_path.read_text().splitlines())
    ws.catalog().tools()["query_sql"](sql="SELECT 1")
    assert len(ws.store.events_path.read_text().splitlines()) == n, "local calls are not logged"


@needs_raw
def test_chat_refuses_an_external_model_on_a_full_catalog(mixed) -> None:
    from bojagi.serve.chat import build_chat

    ws, _ = mixed
    with pytest.raises(ValueError, match="external"):
        build_chat(ws.catalog(), "openai:gpt-4o")
