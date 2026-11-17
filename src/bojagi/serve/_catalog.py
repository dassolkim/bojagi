"""The read side. Everything an agent, an MCP server, or a notebook does with ADPs goes through Catalog.

Catalog holds no state of its own: on open it scans datasets/*.current -> builds/<id>/manifest.json, so it
cannot disagree with the files. Methods marked @tool are the agent surface; the MCP adapter derives its
tool list and JSON schemas from them (nothing is registered twice).
"""

import functools
import math
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from bojagi._types import ConceptId, DatasetId, Frozen
from bojagi.adp import Adp, TableEntry, attention, open_adp, suspect_values
from bojagi.formats import locate
from bojagi.plan import Binding, ExampleQuery, Plan, ValueChange
from bojagi.planning import Sink
from bojagi.sources import AccessClass
from bojagi.store import Store

MAX_ROWS_LIMIT = 10_000
CHUNK_TEXT = (
    "doc.chunk_text"  # concept of the text column of a document-chunk table (retrieve reads these)
)
_STOP = frozenset(
    [
        "the",
        "a",
        "an",
        "of",
        "in",
        "on",
        "for",
        "to",
        "and",
        "or",
        "is",
        "are",
        "was",
        "with",
        "by",
        "from",
        "at",
        "as",
        "that",
        "this",
        "which",
        "what",
    ]
)


def tool[F: Callable](fn: F) -> F:
    fn.__bojagi_tool__ = True  # type: ignore[attr-defined]
    return fn


class AgentError(Exception):
    """An error whose message is written for the calling agent; the MCP adapter passes it through verbatim."""


class QueryRejected(AgentError, ValueError):
    """The statement is not an allowed read-only query, or it failed."""


class NotFound(AgentError, KeyError):
    """Unknown dataset, table or record."""

    def __str__(self) -> str:
        return str(self.args[0])


Cell = str | int | float | bool | None  # what `_plain` leaves of a DuckDB value


class DatasetHit(Frozen):
    dataset_id: DatasetId
    title: str
    source_id: str
    arl: int
    tables: tuple[str, ...]
    matched: tuple[str, ...]  # which concepts / endpoints / column names matched the query
    score: float = 0.0


class ColumnDoc(Frozen):
    name: str
    dtype: str
    unit: str | None
    description: str
    null_rate: float
    n_distinct: int
    min: float | None
    max: float | None
    top_values: tuple[tuple[str, int], ...]  # (value, count), most frequent first
    evidence: bool
    changed: ValueChange | None = (
        None  # value accounting: what the plan's rule did to the source values
    )


class TableDoc(Frozen):
    name: str
    rows: int
    source_rows: int
    dropped_by_filter: int
    dropped_by_dedupe: int
    filter_drops: tuple[tuple[str, int], ...]  # (filter rule, rows failing it)
    doc: str
    conforms_to: str | None
    primary_key: tuple[str, ...]
    caveats: tuple[str, ...]
    columns: tuple[ColumnDoc, ...]
    examples: tuple[ExampleQuery, ...]


class ReadinessSummary(Frozen):
    level: int
    name: str
    open_items: tuple[str, ...]


class AccessSummary(Frozen):
    access_class: str
    license: str | None
    ai_use: str
    training_export_allowed: bool


class DatasetDescription(Frozen):
    """Compact enough to read in one agent turn: what is here, what each column means, what NOT to do."""

    dataset_id: DatasetId
    title: str
    description: str  # what the publisher says the data is; may be empty
    keywords: tuple[str, ...]
    identifiers: tuple[str, ...]  # cite these (DOI) when answering from this dataset
    landing_page: str | None
    summary: str
    tables: tuple[TableDoc, ...]
    readiness: ReadinessSummary  # how far to trust it
    suspect_values: tuple[
        str, ...
    ] = ()  # source values the build reports as possibly not real (placeholders...)
    access: AccessSummary
    conformed_views: tuple[
        str, ...
    ]  # cross-source views this dataset participates in ("measurement", "compound")


class QueryResult(Frozen):
    columns: tuple[str, ...]
    rows: tuple[tuple, ...]
    truncated: bool
    sql_run: str  # the statement actually executed (after the row cap), for the agent's citation
    note: str | None = (
        None  # set when a misspelled dataset reference was rewritten: write it this way next time
    )


class RetrieveHit(Frozen):
    dataset_id: DatasetId
    table: str
    record_id: str
    text: str
    score: float


class ProvenanceTrace(Frozen):
    dataset_id: DatasetId
    table: str
    record_id: str
    row: dict[str, Cell]  # the output row as published (without system columns)
    resource_uri: str
    content_hash: str
    source_row: int  # zero-based row in the concatenated source tables
    location: str  # "page_0004000.json:$.activities[16]" / "herg.tab:L17": human-checkable
    evidence: dict[str, Cell]  # source assay/document ids where the pack marks evidence columns
    license: str | None
    plan_hash: str
    plan_origin: str
    plan: Plan
    binding: Binding
    verification_ok: bool


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP]


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _lit(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _plain(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, date | datetime | time):
        return v.isoformat()
    if isinstance(v, bytes | bytearray):
        return v.hex()
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, list | tuple | dict | set):
        return str(v)
    return v


class Catalog:
    def __init__(
        self,
        store: Store,
        *,
        glossary: Mapping[str, Sequence[str]] | None = None,
        join_concepts: Collection[ConceptId] = (),
        sink: Sink | None = None,
        guidance: str = "",
    ) -> None:
        """`glossary`: endpoint id -> words a user may use for it (the pack's labels and aliases).
        `sink`: who reads the tool results. An external sink sees public datasets only, as if the restricted
        ones did not exist (search, describe, SQL and provenance alike), and every tool call is logged.
        `guidance`: the pack's sentences for an agent, appended to `instructions()`."""
        self.store = store
        self.glossary = glossary or {}
        self.join_concepts = join_concepts
        self.guidance = guidance
        self.sink = sink
        self._adps: dict[DatasetId, Adp] = self._open()
        self._con: duckdb.DuckDBPyConnection | None = None
        self._views: dict[str, list[DatasetId]] = {}

    def view_names(self) -> list[str]:
        """The conformed views SQL can see: one per target schema some current ADP table conforms to."""
        return sorted({t.name for a in self._adps.values() for t in a.tables if t.conforms_to})

    def instructions(self) -> str:
        """What an agent is told before its first call: the tool order, the SQL naming rule with an example from
        this catalog, and the domain pack's own guidance. Composed here so MCP and chat say the same thing."""
        views = self.view_names()
        example = next(iter(sorted(self._adps)), DatasetId("source/name"))
        table = (
            next((t.name for t in self._adps[example].tables), "table")
            if example in self._adps
            else "table"
        )
        view_rule = (
            f" The conformed views {', '.join(f'`{v}`' for v in views)} union every dataset's table of that "
            f"name and take WHERE dataset_id = '{example}'."
            if views
            else ""
        )
        generic = (
            "Agent-ready data products. Start with search_datasets, read describe_dataset (units, caveats, "
            "readiness), answer with query_sql, and cite rows by dataset_id + record_id through get_provenance. "
            "SQL: one SELECT per call; a dataset's own table is written with the dataset id in double quotes, "
            f'"{example}".{table}, never {example}.{table} or {example.split("/")[-1]}.{table}.{view_rule}'
        )
        return f"{generic} {self.guidance}".strip()

    def _open(self) -> dict[DatasetId, Adp]:
        adps = {ds: open_adp(self.store.build_dir(b)) for ds, b in self.store.current_builds()}
        if self.sink is not None and self.sink.locality == "external":
            adps = {ds: a for ds, a in adps.items() if a.access.access_class is AccessClass.PUBLIC}
        return adps

    def refresh(self) -> None:
        """Pick up builds committed since this catalog opened (an intake through the HTTP API)."""
        self._adps = self._open()
        self._con, self._views = None, {}

    def tools(self) -> dict[str, Callable]:
        found = {n: m for n in dir(self) if getattr(m := getattr(self, n), "__bojagi_tool__", False)}
        if self.sink is None or self.sink.locality == "local":
            return found
        return {n: self._audited(n, m) for n, m in found.items()}

    def _audited(self, name: str, fn: Callable) -> Callable:
        """What left for an external model: the call and the size of the answer, never the rows themselves."""
        sink = self.sink
        assert sink is not None

        @functools.wraps(fn)
        def run(*args, **kwargs):
            event = {
                "kind": "external_disclosure",
                "at": datetime.now(UTC).isoformat(),
                "sink": sink.name,
                "tool": name,
                "args": {k: str(v)[:2000] for k, v in kwargs.items()}
                | {"_positional": [str(a)[:2000] for a in args]},
            }
            try:
                out = fn(*args, **kwargs)
            except Exception as e:
                self.store.append_event(event | {"ok": False, "error": type(e).__name__})
                raise
            size = (
                len(out.rows)
                if isinstance(out, QueryResult)
                else len(out)
                if isinstance(out, list)
                else 1
            )
            self.store.append_event(event | {"ok": True, "items": size})
            return out

        return run

    @property
    def datasets(self) -> dict[DatasetId, Adp]:
        return dict(self._adps)

    # ---- SQL surface -----------------------------------------------------------------------------------
    def _db(self) -> duckdb.DuckDBPyConnection:
        """Parquet is loaded into memory once; then the file system is closed and the configuration locked, so no
        statement can read a file, attach a database or change a setting. Queries run on cursors of this DB."""
        if self._con is not None:
            return self._con
        con = duckdb.connect(":memory:")
        members: dict[str, list[tuple[Adp, TableEntry]]] = {}
        for ds, adp in sorted(self._adps.items()):
            con.execute(f"CREATE SCHEMA {_q(ds)}")
            for t in adp.tables:
                path = self.store.build_dir(adp.build_id) / t.path
                con.execute(
                    f"CREATE TABLE {_q(ds)}.{_q(t.name)} AS SELECT * FROM read_parquet({_lit(str(path))})"
                )
                if t.conforms_to:
                    members.setdefault(t.name, []).append((adp, t))
        for name, group in members.items():
            parts = []
            for adp, t in group:
                have = {c.name for c in t.columns}
                extra = [] if "dataset_id" in have else [f"{_lit(adp.dataset_id)} AS dataset_id"]
                extra += [] if "record_id" in have else ["_row_id AS record_id"]
                parts.append(
                    f"SELECT *{''.join(', ' + e for e in extra)} FROM {_q(adp.dataset_id)}.{_q(name)}"
                )
            union = " UNION ALL BY NAME ".join(parts)
            key = [k for k in group[0][1].primary_key if k != "dataset_id"]
            if group[0][1].merge == "dedupe" and key:
                union = (
                    f"SELECT * FROM ({union}) QUALIFY row_number() OVER "
                    f"(PARTITION BY {', '.join(map(_q, key))} ORDER BY dataset_id) = 1"
                )
            con.execute(f"CREATE VIEW {_q(name)} AS {union}")
            self._views[name] = [adp.dataset_id for adp, _ in group]
        con.execute("SET enable_external_access=false")
        con.execute("SET lock_configuration=true")
        self._con = con
        return con

    @tool
    def query_sql(self, sql: str, *, max_rows: int = 200) -> QueryResult:
        """Read-only SQL over the current ADPs (DuckDB dialect). Exactly one SELECT statement; no file, network
        or catalog access. Names visible to SQL: `"<dataset_id>".<table>` for every ADP table, plus one conformed
        view per target schema of the domain pack (describe_dataset names the views a dataset joins) = UNION ALL
        BY NAME of the current ADP tables that conform to it. Rows keep `dataset_id` and `record_id` (cite them).
        The result is capped at `max_rows`."""
        max_rows = max(1, min(max_rows, MAX_ROWS_LIMIT))
        cur = self._db().cursor()
        try:
            stmts = cur.extract_statements(sql)
        except duckdb.Error as e:
            bad = QueryRejected(f"the SQL does not parse: {_first_line(e)}")
            fixed, changes = self._repair_refs(sql)
            if not changes:
                raise QueryRejected(f"{bad}{self._ref_hint(bad)}") from e
            return _rewritten(lambda: self.query_sql(fixed, max_rows=max_rows), changes)
        if len(stmts) != 1:
            raise QueryRejected(f"exactly one SELECT statement is allowed, got {len(stmts)}")
        if stmts[0].type != duckdb.StatementType.SELECT:
            raise QueryRejected(
                f"only SELECT statements are allowed, got {stmts[0].type.name}: "
                "this catalog is read-only (no ATTACH, COPY, SET, PRAGMA or DDL)"
            )
        body = stmts[0].query.strip().rstrip(";")
        try:
            return self._run_hinted(cur, body, max_rows)
        except QueryRejected as first:
            fixed, changes = self._repair_refs(body)
            if not changes:
                raise QueryRejected(f"{first}{self._ref_hint(first)}") from first
            return _rewritten(lambda: self._run_hinted(cur, fixed, max_rows), changes)

    def _run_hinted(self, cur: duckdb.DuckDBPyConnection, body: str, max_rows: int) -> QueryResult:
        try:
            return self._run(cur, body, max_rows)
        except QueryRejected as e:
            if hint := self._column_hint(e, body):
                raise QueryRejected(f"{e}{hint}") from e
            raise

    def _columns(self) -> dict[str, list[str]]:
        """SQL name -> its columns, for every table and conformed view, without system columns but `_row_id`."""
        out: dict[str, list[str]] = {}
        for ds, adp in sorted(self._adps.items()):
            for t in adp.tables:
                cols = [
                    c.name for c in t.columns if not c.name.startswith("_") or c.name == "_row_id"
                ]
                out[f"{_q(ds)}.{t.name}"] = cols
                if t.conforms_to:
                    view = out.setdefault(t.name, ["dataset_id", "record_id"])
                    view += [c for c in cols if c not in view]
        return out

    def _column_hint(self, e: QueryRejected, sql: str) -> str:
        """A binder error names the missing column but DuckDB's candidate list is cut with the first line: say
        which columns the queried tables have, and which tables do have the missing one."""
        m = re.search(
            r'Referenced column "([^"]+)" not found|does not have a column named "([^"]+)"', str(e)
        )
        if not m:
            return ""
        missing = (m[1] or m[2]).lower()
        cols = self._columns()
        low = sql.lower()
        used = [
            name
            for name in cols
            if (
                name.lower() in low
                if "." in name
                else re.search(rf'(?<![."\w]){re.escape(name)}\b', low)
            )
        ]
        parts = [f"{n} has columns: {', '.join(cols[n])}" for n in used[:3]]
        have = sorted(
            (n for n, cs in cols.items() if missing in (c.lower() for c in cs) and n not in used),
            key=lambda n: ("." in n, n),  # conformed views first
        )
        if have:
            parts.append(f"'{missing}' is a column of: {', '.join(have[:5])}")
        return (". " + ". ".join(parts)) if parts else ""

    def _run(self, cur: duckdb.DuckDBPyConnection, body: str, max_rows: int) -> QueryResult:
        run = f"SELECT * FROM (\n{body}\n) LIMIT {max_rows + 1}"
        try:
            res = cur.execute(run)
            cols = tuple(d[0] for d in (res.description or ()))
            fetched = res.fetchall()
        except duckdb.PermissionException as e:
            raise QueryRejected(
                f"access refused: files and external resources are disabled ({_first_line(e)})"
            ) from e
        except duckdb.Error as e:
            raise QueryRejected(f"the query failed: {_first_line(e)}") from e
        return QueryResult(
            columns=cols,
            rows=tuple(tuple(_plain(v) for v in r) for r in fetched[:max_rows]),
            truncated=len(fetched) > max_rows,
            sql_run=run,
        )

    def _ref_patterns(self) -> list[tuple[re.Pattern[str], str, re.Pattern[str]]]:
        """Misspellings of `"<source>/<name>".<table>` seen from agents, each mapped to the right spelling:
        source/name table, source.name.table, source.X table, "source/name.table", "name.table", name.table
        (bare name only when it names one dataset)."""
        names: dict[str, list[DatasetId]] = {}
        for ds in self._adps:
            names.setdefault(ds.split("/", 1)[-1].lower(), []).append(ds)
        out: list[tuple[re.Pattern[str], str, re.Pattern[str]]] = []
        for ds, adp in sorted(self._adps.items(), key=lambda kv: -len(kv[0])):
            src, _, name = ds.partition("/")
            for t in adp.tables:
                right = f"{_q(ds)}.{_q(t.name)}"
                e_src, e_name, e_t = map(re.escape, (src, name, t.name))
                forms = [
                    rf'"{e_src}/{e_name}\.{e_t}"',
                    rf'"?{e_src}/{e_name}"?(?:\s*\.\s*|\s+)"?{e_t}"?',
                    rf'"?{e_src}"?\.\s*"?{e_name}"?(?:\s*\.\s*|\s+)"?{e_t}"?',
                ]
                if len(names[name.lower()]) == 1:
                    forms += [rf'"{e_name}\.{e_t}"', rf'"?{e_name}"?\.\s*"?{e_t}"?']
                pat = "|".join(f"(?:{f})" for f in forms)
                ok = re.compile(rf'"{e_src}/{e_name}"\s*\.\s*"?{e_t}"?', re.I)
                out.append((re.compile(rf'(?<![\w"./])(?:{pat})(?![\w"])', re.I), right, ok))
        return out

    def _repair_refs(self, sql: str) -> tuple[str, list[tuple[str, str]]]:
        changes: list[tuple[str, str]] = []
        parts = re.split(r"('(?:[^']|'')*')", sql)  # never touch string literals
        patterns = self._ref_patterns()
        for i in range(0, len(parts), 2):
            for pat, right, ok in patterns:

                def sub(m: re.Match[str], right: str = right, ok: re.Pattern[str] = ok) -> str:
                    if ok.fullmatch(
                        m[0]
                    ):  # already written correctly: leave it as the agent wrote it
                        return m[0]
                    changes.append((m[0], right))
                    return right

                parts[i] = pat.sub(sub, parts[i])
        return "".join(parts), changes

    def _ref_hint(self, e: QueryRejected) -> str:
        msg = str(e)
        if not any(k in msg for k in ("Table with name", "Referenced table", "does not parse")):
            return ""
        example = next(iter(sorted(self._adps)), DatasetId("source/name"))
        table = (
            next((t.name for t in self._adps[example].tables), "table")
            if example in self._adps
            else "table"
        )
        views = self.view_names()
        hint = (
            f'. Tables are named "<dataset_id>".<table> with the dataset id in double quotes, e.g. '
            f"SELECT * FROM {_q(example)}.{_q(table)}"
        )
        if views:
            hint += f"; or query the conformed views {' / '.join(views)} and filter WHERE dataset_id = '{example}'"
        return hint

    # ---- discovery -------------------------------------------------------------------------------------
    def _index(self, adp: Adp) -> list[tuple[str, float, str]]:
        """(token, weight, label) triples: where a query word may land in this dataset."""
        out: list[tuple[str, float, str]] = []

        def add(text: str, w: float, label: str) -> None:
            out.extend((t, w, label) for t in _tokens(text))

        add(adp.dataset_id, 3, "dataset")
        add(adp.title, 3, "title")
        add(adp.description, 1, "description")
        for k in adp.keywords:
            add(k, 3, f"keyword:{k}")
        for ident in adp.identifiers:
            add(ident, 3, f"identifier:{ident}")
        for slot, sb in adp.semantics.items():
            add(sb.endpoint, 3, f"endpoint:{sb.endpoint}")
            for word in self.glossary.get(sb.endpoint, ()):
                add(word, 3, f"endpoint:{sb.endpoint}")
            if sb.target:
                add(sb.target, 3, f"target:{sb.target}")
            add(slot, 0.5, f"column:{slot}")
        for t in adp.tables:
            add(t.name, 1, f"table:{t.name}")
            for c in t.columns:
                add(c.name.lstrip("_"), 1, f"column:{c.name}")
                add(c.description, 0.5, f"column:{c.name}")
                if c.concept:
                    add(c.concept, 1, f"concept:{c.concept}")
                if c.dtype == "text":
                    for v, _ in c.top_values:
                        add(v, 2, f"value:{c.name}={v}")
                        for word in self.glossary.get(v, ()):
                            add(word, 2, f"value:{c.name}={v}")
        return out

    @tool
    def search_datasets(self, query: str, *, limit: int = 10) -> list[DatasetHit]:
        """Token-overlap score over title, keywords, column names/descriptions, concepts, the values a low-cardinality
        column takes (endpoints, targets) and the pack's endpoint aliases (the glossary). In-memory scan of the
        manifests: O(#datasets), fine to ~10^4; replace the body, not the signature."""
        want = set(_tokens(query))
        hits = []
        for ds, adp in self._adps.items():
            best: dict[str, tuple[float, str]] = {}
            for tok, w, label in self._index(adp):
                if tok in want and w > best.get(tok, (0.0, ""))[0]:
                    best[tok] = (w, label)
            if best:
                hits.append(
                    DatasetHit(
                        dataset_id=ds,
                        title=adp.title,
                        source_id=adp.source_id,
                        arl=int(adp.readiness.level),
                        tables=tuple(t.name for t in adp.tables),
                        matched=tuple(sorted({label for _, label in best.values()})),
                        score=round(sum(w for w, _ in best.values()) / max(len(want), 1), 3),
                    )
                )
        hits.sort(key=lambda h: (-h.score, h.dataset_id))
        return hits[:limit]

    @tool
    def describe_dataset(self, dataset_id: DatasetId) -> DatasetDescription:
        """Tables, column meanings and units, caveats (what NOT to do), readiness and license of one dataset."""
        adp = self._adp(dataset_id)
        self._db()
        tables = tuple(
            TableDoc(
                name=t.name,
                rows=t.rows,
                source_rows=t.rows_in,
                dropped_by_filter=t.dropped_by_filter,
                dropped_by_dedupe=t.dropped_by_dedupe,
                filter_drops=t.filter_drops,
                doc=t.doc,
                conforms_to=t.conforms_to,
                primary_key=t.primary_key,
                caveats=t.caveats,
                columns=tuple(
                    ColumnDoc(
                        name=c.name,
                        dtype=c.dtype,
                        unit=c.unit,
                        description=c.description,
                        null_rate=round(c.null_rate, 4),
                        n_distinct=c.n_distinct,
                        min=c.min,
                        max=c.max,
                        top_values=c.top_values[:12],
                        evidence=c.evidence,
                        changed=c.changed,
                    )
                    for c in t.columns
                ),
                examples=t.examples,
            )
            for t in adp.tables
        )
        meaning = "; ".join(
            f"{s}: {b.endpoint} ({b.trust.value})" for s, b in adp.semantics.items()
        )
        r = adp.readiness
        return DatasetDescription(
            dataset_id=dataset_id,
            title=adp.title,
            description=adp.description,
            keywords=adp.keywords,
            identifiers=adp.identifiers,
            landing_page=adp.landing_page,
            summary=f"{adp.title} from {adp.source_id}, ARL {int(r.level)} ({r.level.name})"
            + (f". Meaning: {meaning}" if meaning else ""),
            tables=tables,
            readiness=ReadinessSummary(
                level=int(r.level), name=r.level.name, open_items=r.open_items
            ),
            suspect_values=suspect_values(adp, limit=20),
            access=AccessSummary(
                access_class=adp.access.access_class.value,
                license=adp.access.license.spdx,
                ai_use=adp.access.license.ai_use.value,
                training_export_allowed=adp.access.training_export_allowed,
            ),
            conformed_views=tuple(sorted(v for v, ids in self._views.items() if dataset_id in ids)),
        )

    def attention(self, dataset_id: str) -> tuple[str, ...]:
        """What a human must look at before trusting this dataset further (not an agent tool)."""
        return attention(self._adp(dataset_id), self.join_concepts)

    def _adp(self, dataset_id: str) -> Adp:
        try:
            return self._adps[DatasetId(dataset_id)]
        except KeyError:
            raise NotFound(f"unknown dataset {dataset_id!r}; known: {sorted(self._adps)}") from None

    # ---- evidence --------------------------------------------------------------------------------------
    @tool
    def get_provenance(self, dataset_id: DatasetId, table: str, record_id: str) -> ProvenanceTrace:
        """Where one output row came from: source file, human-checkable location (file:line or page:array index),
        the source assay/document ids, and the plan and binding that produced it. `record_id` is the row's
        `record_id` (conformed views carry it) or its `_row_id`."""
        adp = self._adp(dataset_id)
        entry = next((t for t in adp.tables if t.name == table), None)
        if entry is None:
            raise NotFound(f"{dataset_id} has no table {table!r}: {[t.name for t in adp.tables]}")
        names = [c.name for c in entry.columns]
        cond = "_row_id = ?" + (" OR record_id = ?" if "record_id" in names else "")
        params = [record_id] * (2 if "record_id" in names else 1)
        cur = self._db().cursor()
        res = cur.execute(
            f"SELECT * FROM {_q(dataset_id)}.{_q(table)} WHERE {cond} ORDER BY _src_row LIMIT 1",
            params,
        )
        found = res.fetchone()
        if found is None:
            raise NotFound(
                f"{dataset_id}.{table} has no row with record_id or _row_id {record_id!r}"
            )
        row = dict(zip((d[0] for d in res.description), found, strict=True))
        src = int(row["_src_row"])
        first = 0
        for r in adp.provenance.resources:
            if src < first + r.rows:
                break
            first += r.rows
        else:
            raise ValueError(f"{dataset_id}: _src_row {src} is beyond the recorded source rows")
        name = Path(r.ref.resource.uri).name
        where = locate(r.ref, src - first)
        p = adp.provenance
        return ProvenanceTrace(
            dataset_id=dataset_id,
            table=table,
            record_id=str(row.get("record_id", row["_row_id"])),
            row={k: _plain(v) for k, v in row.items() if not k.startswith("_")},
            resource_uri=r.ref.resource.uri,
            content_hash=r.ref.resource.content_hash,
            source_row=src,
            location=where if where.startswith(name) else f"{name}:{where}",
            evidence={c.name: _plain(row[c.name]) for c in entry.columns if c.evidence},
            license=adp.access.license.spdx,
            plan_hash=p.plan_hash,
            plan_origin=p.plan_origin.planner,
            plan=p.plan,
            binding=p.binding,
            verification_ok=p.verification.ok,
        )

    @tool
    def retrieve(
        self, query: str, *, dataset_id: DatasetId | None = None, k: int = 8
    ) -> list[RetrieveHit]:
        """Lexical (BM25) retrieval over document-chunk tables: any ADP table with a column whose concept is
        `doc.chunk_text`. Hits carry dataset_id, table, record_id (`_row_id`) and the text. Datasets without chunk
        tables give []. Embedding rerank is a later addition to this body."""
        want = _tokens(query)
        docs: list[tuple[str, str, str, str, list[str]]] = []
        cur = self._db().cursor()
        for ds, adp in self._adps.items():
            if dataset_id not in (None, ds):
                continue
            for t in adp.tables:
                col = next((c.name for c in t.columns if c.concept == CHUNK_TEXT), None)
                if col is None:
                    continue
                for rid, text in cur.execute(
                    f"SELECT _row_id, {_q(col)} FROM {_q(ds)}.{_q(t.name)}"
                ).fetchall():
                    docs.append((ds, t.name, rid, text or "", _tokens(text or "")))
        if not docs or not want:
            return []
        n = len(docs)
        avg = sum(len(d[4]) for d in docs) / n or 1.0
        df = Counter(tok for d in docs for tok in set(d[4]))
        scored = []
        for ds, tname, rid, text, toks in docs:
            tf = Counter(toks)
            s = sum(
                math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                * tf[w]
                * 2.2
                / (tf[w] + 1.2 * (0.25 + 0.75 * len(toks) / avg))
                for w in set(want)
                if tf[w]
            )
            if s > 0:
                scored.append((s, ds, tname, rid, text))
        scored.sort(key=lambda x: (-x[0], x[1], x[3]))
        return [
            RetrieveHit(dataset_id=ds, table=t, record_id=rid, text=text, score=round(s, 4))
            for s, ds, t, rid, text in scored[: max(1, k)]
        ]


def _rewritten(run: Callable[[], QueryResult], changes: list[tuple[str, str]]) -> QueryResult:
    """Run the query with corrected dataset references and say what was corrected, success or not."""
    what = "; ".join(f"{a} -> {b}" for a, b in changes)
    try:
        out = run()
    except QueryRejected as e:
        raise QueryRejected(f"{e} (after rewriting dataset references: {what})") from e
    return out.model_copy(
        update={"note": f"rewrote dataset references ({what}); write them this way next time"}
    )


def _first_line(e: Exception) -> str:
    return str(e).strip().splitlines()[0]
