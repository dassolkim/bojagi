"""Catalog, its SQL sandbox, the MCP adapter and the CLI, on the real pilot files."""

import asyncio
import json
import shutil
from pathlib import Path

import duckdb
import pytest
from typer.testing import CliRunner

from bojagi._types import BuildId, DatasetId
from bojagi.adp import ARL, assess
from bojagi.cli import app
from bojagi.domains.bio import inchikey
from bojagi.serve import Catalog, QueryRejected, build_report
from bojagi.serve.mcp import build_server
from bojagi.store import Store

ROOT = Path(__file__).resolve().parents[1]
TDC = ROOT / "data" / "raw" / "tdc"
CHEMBL = ROOT / "data" / "raw" / "chembl" / "CHEMBL240_IC50"
needs_raw = pytest.mark.skipif(not TDC.exists(), reason="data/raw is absent")
CH = DatasetId("chembl/CHEMBL240_IC50")


@pytest.fixture(scope="session")
def cat(onboarded) -> Catalog:
    return onboarded[0].catalog()


@needs_raw
def test_search_maps_user_words_to_datasets(cat: Catalog) -> None:
    hits = cat.search_datasets("hERG inhibition")
    assert hits[0].dataset_id == "tdc/herg" and "endpoint:herg_blocker" in hits[0].matched
    assert CH in {h.dataset_id for h in cat.search_datasets("hERG IC50")}
    assert cat.search_datasets("quantum chromodynamics") == []
    assert cat.search_datasets("aqueous solubility")[0].dataset_id == ("tdc/solubility_aqsoldb")


@needs_raw
def test_describe_dataset_tells_an_agent_what_not_to_do(cat: Catalog) -> None:
    d = cat.describe_dataset(CH)
    m = next(t for t in d.tables if t.name == "measurement")
    assert any("not comparable" in c for c in m.caveats)
    assert m.rows + m.dropped_by_filter == m.source_rows == 19130
    assert d.access.training_export_allowed is True and d.readiness.level == ARL.L3_TRUSTED
    assert d.conformed_views == ("compound", "measurement")
    herg = cat.describe_dataset(DatasetId("tdc/herg"))
    assert herg.readiness.level == ARL.L2_CONFORMED and herg.readiness.open_items
    with pytest.raises(KeyError, match="unknown dataset"):
        cat.describe_dataset(DatasetId("nope/none"))


@needs_raw
def test_conformed_views_union_every_dataset_and_keep_citation_columns(cat: Catalog) -> None:
    r = cat.query_sql(
        "SELECT dataset_id, count(*) n, count(record_id) r FROM measurement GROUP BY 1"
    )
    counts = {row[0]: row[1] for row in r.rows}
    assert counts == {
        "tdc/ames": 7278,
        "tdc/caco2_wang": 910,
        "tdc/herg": 655,
        "tdc/ld50_zhu": 7385,
        "tdc/solubility_aqsoldb": 9982,
        str(CH): 19130,
    }
    assert all(row[1] == row[2] for row in r.rows)
    c = cat.query_sql(
        "SELECT count(*), count(DISTINCT compound_key), count(record_id) FROM compound"
    )
    total, distinct, cited = c.rows[0]
    assert total == cited, "every compound row is citable"
    assert distinct < total, "a compound shared by datasets keeps one row per dataset"
    per_ds = cat.query_sql("SELECT count(*) FROM compound GROUP BY dataset_id").rows
    assert sum(n for (n,) in per_ds) == total


@needs_raw
def test_query_result_is_capped_and_says_so(cat: Catalog) -> None:
    r = cat.query_sql("SELECT record_id FROM measurement", max_rows=5)
    assert len(r.rows) == 5 and r.truncated and "LIMIT 6" in r.sql_run
    assert not cat.query_sql("SELECT 1 -- trailing comment").truncated


@needs_raw
@pytest.mark.parametrize(
    ("sql", "why"),
    [
        ("SELECT * FROM read_csv('/etc/passwd')", "files and external resources are disabled"),
        ("SELECT * FROM read_parquet('/etc/passwd')", "files and external resources are disabled"),
        ("ATTACH '/tmp/x.db' AS x", "only SELECT statements are allowed, got ATTACH"),
        ("SELECT 1; SELECT 2", "exactly one SELECT statement"),
        ("COPY (SELECT 1) TO '/tmp/x.csv'", "only SELECT statements are allowed, got COPY"),
        ("SET enable_external_access=true", "only SELECT statements are allowed, got SET"),
        ("DROP VIEW measurement", "only SELECT statements are allowed, got DROP"),
        ("PRAGMA database_list", "only SELECT statements are allowed, got PRAGMA"),
        ("", "exactly one SELECT statement"),
        ("SELEC 1", "does not parse"),
    ],
)
def test_sandbox_refuses_with_a_clear_error(cat: Catalog, sql: str, why: str) -> None:
    with pytest.raises(QueryRejected, match=why):
        cat.query_sql(sql)
    assert cat.query_sql("SELECT count(*) FROM measurement").rows[0][0] > 0, "still serving"


@needs_raw
@pytest.mark.parametrize(
    "ref",
    [
        "tdc/herg measurement",
        "tdc.herg.measurement",
        "tdc.herg measurement",
        '"tdc/herg.measurement"',
        "herg.measurement",
        '"herg.measurement"',
    ],
)
def test_a_misspelled_dataset_reference_is_corrected_and_the_agent_is_told(
    cat: Catalog, ref: str
) -> None:
    want = cat.query_sql('SELECT count(*) FROM "tdc/herg".measurement').rows

    r = cat.query_sql(f"SELECT count(*) FROM {ref} WHERE value = 1")

    assert r.rows != want and r.rows[0][0] > 0
    assert r.note is not None and '"tdc/herg"."measurement"' in r.note


@needs_raw
def test_a_reference_inside_a_string_literal_is_left_alone(cat: Catalog) -> None:
    r = cat.query_sql("SELECT 'tdc/herg measurement' AS s")

    assert r.rows == (("tdc/herg measurement",),) and r.note is None


@needs_raw
def test_a_missing_column_error_lists_the_columns_and_where_the_column_lives(cat: Catalog) -> None:
    with pytest.raises(QueryRejected) as e:
        cat.query_sql("SELECT m.name FROM measurement m WHERE m.dataset_id = 'tdc/caco2_wang'")
    msg = str(e.value)
    assert "measurement has columns: dataset_id, record_id" in msg and "value_nM" in msg
    assert "'name' is a column of: compound," in msg, (
        "the S3-04 trap: the source name lives in compound"
    )
    with pytest.raises(QueryRejected) as e:
        cat.query_sql('SELECT drug_id FROM "tdc/caco2_wang".compound')
    assert '"tdc/caco2_wang".compound has columns:' in str(e.value)
    assert "compound has columns: dataset_id" not in str(e.value), "a quoted table is not the view"


@needs_raw
def test_a_failing_query_with_correct_references_does_not_claim_a_rewrite(cat: Catalog) -> None:
    with pytest.raises(QueryRejected) as e:
        cat.query_sql('SELECT count(*), endpoint FROM "tdc/herg".measurement')

    assert "rewriting" not in str(e.value) and "GROUP BY" in str(e.value)


@needs_raw
def test_an_unknown_table_error_says_how_tables_are_named(cat: Catalog) -> None:
    with pytest.raises(QueryRejected, match=r'"<dataset_id>".<table>.*WHERE dataset_id'):
        cat.query_sql("SELECT * FROM herg_table")


@needs_raw
def test_config_stays_locked_after_loading(cat: Catalog) -> None:
    with pytest.raises(duckdb.Error, match="locked"):
        cat._db().cursor().execute("SET enable_external_access=true")


@needs_raw
def test_provenance_of_a_chembl_row_points_at_the_page_and_array_index(cat: Catalog) -> None:
    r = cat.query_sql(
        "SELECT record_id, assay_id, document_id FROM measurement WHERE dataset_id = ? "
        "AND value_nM IS NOT NULL ORDER BY record_id::BIGINT OFFSET 4321 LIMIT 1".replace(
            "?", f"'{CH}'"
        )
    )
    rid, assay, doc = r.rows[0]
    trace = cat.get_provenance(CH, "measurement", rid)
    page, path = trace.location.split(":", 1)
    assert page.startswith("page_") and path.startswith("$.activities[")
    idx = int(path.removeprefix("$.activities[").removesuffix("]"))
    raw = json.loads((CHEMBL / page).read_text())["activities"][idx]
    assert str(raw["activity_id"]) == rid
    assert trace.evidence == {
        "assay_id": raw["assay_chembl_id"],
        "document_id": raw["document_chembl_id"],
    }
    assert (assay, doc) == (raw["assay_chembl_id"], raw["document_chembl_id"])
    assert trace.resource_uri.endswith(page) and len(trace.content_hash) == 64
    assert (
        trace.plan.pack.name == "bio" and trace.verification_ok and trace.license == "CC-BY-SA-3.0"
    )


@needs_raw
def test_provenance_of_a_tdc_row_points_at_the_line(cat: Catalog) -> None:
    rid = cat.query_sql(
        "SELECT record_id FROM measurement WHERE dataset_id = 'tdc/herg' ORDER BY record_id LIMIT 1 OFFSET 40"
    ).rows[0][0]
    trace = cat.get_provenance(DatasetId("tdc/herg"), "measurement", rid)
    name, line = trace.location.split(":L")
    assert name == "herg.tab"
    text = (TDC / "herg.tab").read_text().splitlines()[int(line) - 1]
    assert inchikey(text.split("\t")[1].strip('"')) == trace.row["compound_key"]
    comp = cat.get_provenance(DatasetId("tdc/herg"), "compound", trace_row_id(cat))
    assert comp.location.startswith("herg.tab:L")
    with pytest.raises(KeyError):
        cat.get_provenance(DatasetId("tdc/herg"), "measurement", "row:99999999")


def trace_row_id(cat: Catalog) -> str:
    return cat.query_sql(
        "SELECT record_id FROM compound WHERE dataset_id = 'tdc/herg' LIMIT 1"
    ).rows[0][0]


@needs_raw
def test_retrieve_is_empty_without_document_chunks_and_ranks_chunks_when_present(
    cat: Catalog, tmp_path: Path
) -> None:
    assert cat.retrieve("hERG blockers") == []
    store = _chunk_store(tmp_path)
    hits = Catalog(store).retrieve("hERG channel inhibition", k=2)
    assert [h.record_id for h in hits][:1] == ["c0:1"] and len(hits) == 2
    assert Catalog(store).retrieve("hERG", dataset_id=DatasetId("docs/none")) == []


def _chunk_store(root: Path) -> Store:
    """A hand-built document-chunk ADP: the contract retrieve reads (a column with concept doc.chunk_text)."""
    from bojagi.adp import (
        AccessPolicy,
        Adp,
        ColumnEntry,
        Provenance,
        Readiness,
        ResourceRef,
        TableEntry,
    )
    from bojagi.domains.bio import PACK
    from bojagi.formats import Layout, TableRef
    from bojagi.plan import (
        Binding,
        Col,
        ColumnSlot,
        InvariantReport,
        Origin,
        OutCol,
        PackRef,
        Plan,
        TableSpec,
    )
    from bojagi.sources import AccessClass, License, Resource

    store = Store(root / ".airt")
    bid = BuildId("chunks")
    out = store.build_dir(bid)
    (out / "tables").mkdir(parents=True)
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT * FROM (VALUES "
        "(0, 'c0:0', 'Fatty acid synthesis in liver cells'), "
        "(1, 'c0:1', 'hERG channel inhibition causes QT prolongation; hERG screens are routine'), "
        "(2, 'c0:2', 'The hERG assay protocol was patch clamp')) t(_src_row, _row_id, text)) "
        f"TO '{out / 'tables' / 'chunks.parquet'}' (FORMAT PARQUET)"
    )

    def col(n: str, d: str, **kw) -> ColumnEntry:
        return ColumnEntry(
            name=n, dtype=d, nullable=False, description="x", null_rate=0, n_distinct=3, **kw
        )

    plan = Plan(
        pack=PackRef(name="docs", version="1"),
        requires=(ColumnSlot(name="t", kinds=("text",)),),  # type: ignore[arg-type]
        outputs=(
            TableSpec(
                name="chunks", columns=(OutCol(name="text", expr=Col(slot="t"), dtype="text"),)
            ),
        ),  # type: ignore[arg-type]
    )
    res = Resource(uri="file:///d.txt", size_bytes=1, content_hash="0" * 64)  # type: ignore[arg-type]
    adp = Adp(
        build_id=bid,
        dataset_id=DatasetId("docs/notes"),
        title="notes",
        source_id="docs",
        tables=(
            TableEntry(
                name="chunks",
                path="tables/chunks.parquet",
                rows=3,
                rows_in=3,
                sha256="0",
                conforms_to=None,
                primary_key=(),
                columns=(
                    col("_src_row", "bigint"),
                    col("_row_id", "text"),
                    col("text", "text", concept="doc.chunk_text"),
                ),  # type: ignore[arg-type]
            ),
        ),
        semantics={},
        access=AccessPolicy(access_class=AccessClass.PUBLIC, license=License()),
        provenance=Provenance(
            resources=(
                ResourceRef(
                    ref=TableRef(resource=res, format="delimited", layout=Layout()), rows=3
                ),
            ),
            plan_hash=plan.hash,
            plan=plan,
            plan_origin=Origin(planner="t", created_at="t"),
            binding=Binding(columns={"t": "text"}),
            engine="e",
            verification=InvariantReport(results=()),
            built_at="t",
        ),
        readiness=Readiness(level=ARL.L0_READABLE, gates=(), open_items=()),
    )
    adp = adp.model_copy(update={"readiness": assess(adp)})
    (out / "manifest.json").write_text(adp.model_dump_json())
    store.set_current(adp.dataset_id, bid)
    _ = PACK
    return store


@needs_raw
def test_mcp_server_lists_the_five_tools_and_answers_over_the_protocol(cat: Catalog) -> None:
    from mcp.client import Client

    server = build_server(cat)
    assert "value 1 = positive" in cat.instructions(), "the pack's guidance reaches the agent"
    assert '"chembl/CHEMBL240_IC50".' in cat.instructions(), (
        "the SQL example names a dataset of this catalog"
    )

    async def go():
        async with Client(server) as client:
            tools = await client.list_tools()
            hit = await client.call_tool("search_datasets", {"query": "hERG inhibition"})
            bad = await client.call_tool(
                "query_sql", {"sql": "SELECT * FROM read_csv('/etc/passwd')"}
            )
            return tools, hit, bad

    tools, hit, bad = asyncio.run(go())
    assert {t.name for t in tools.tools} == {
        "search_datasets",
        "describe_dataset",
        "query_sql",
        "retrieve",
        "get_provenance",
    }
    sql = next(t for t in tools.tools if t.name == "query_sql")
    assert "sql" in sql.input_schema["properties"] and "max_rows" in sql.input_schema["properties"]
    assert "tdc/herg" in json.dumps(hit.structured_content or hit.content[0].model_dump())
    assert bad.is_error and "disabled" in json.dumps(bad.content[0].model_dump())


@needs_raw
def test_report_is_derived_from_events_and_manifests(onboarded) -> None:
    ws, _ = onboarded
    r = build_report(ws.store)
    assert r.datasets == 6 and r.distinct_plans == 2 and r.plans_new == 2 and r.plan_hits >= 4
    assert r.plan_reuse_ratio == r.plan_hits / (r.plan_hits + r.plans_new)
    assert r.arl_histogram == {2: 5, 3: 1} and r.llm_calls_total == 0
    assert set(r.llm_calls_per_dataset.values()) == {0}


def test_cli_plan_schema_matches_the_committed_contract() -> None:
    out = CliRunner().invoke(app, ["plan-schema"])
    assert out.exit_code == 0
    assert out.output == (ROOT / "docs/design/plan.schema.json").read_text()


@needs_raw
def test_cli_onboard_then_report(tmp_path: Path) -> None:
    root = tmp_path / ".airt"
    src = tmp_path / "herg.tab"
    shutil.copy(TDC / "herg.tab", src)
    run = CliRunner().invoke(app, ["onboard", str(src), "--source", "tdc", "--root", str(root)])
    assert run.exit_code == 0, run.output
    assert "built" in run.output and "ARL2" in run.output and "semantics_curated" in run.output
    again = CliRunner().invoke(app, ["onboard", str(src), "--source", "tdc", "--root", str(root)])
    assert "reused" in again.output
    rep = CliRunner().invoke(app, ["report", "--root", str(root), "--json"])
    doc = json.loads(rep.output)
    assert doc["datasets"] == 1 and doc["arl_histogram"] == {"2": 1} and doc["plan_hits"] == 1
    bad = CliRunner().invoke(app, ["onboard", str(src), "--source", "tdc", "--pack", "none"])
    assert bad.exit_code != 0


@needs_raw
def test_filtering_the_conformed_compound_view_by_dataset_matches_that_dataset(
    cat: Catalog,
) -> None:
    one = lambda sql: cat.query_sql(sql).rows[0][0]  # noqa: E731
    for ds in ("tdc/herg", "chembl/CHEMBL240_IC50"):
        assert one(f"SELECT count(*) FROM compound WHERE dataset_id = '{ds}'") == one(
            f'SELECT count(*) FROM "{ds}".compound'
        ), ds
    assert one("SELECT count(DISTINCT compound_key) FROM compound") < one(
        "SELECT count(*) FROM compound"
    )
