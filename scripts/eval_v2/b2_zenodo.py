"""B2a (design 25 section 3.1): Zenodo records whose authors documented a missing-value code. No LLM calls.

    .venv/bin/python scripts/eval_v2/b2_zenodo.py search            # Zenodo REST search -> data/ext/zenodo-b2/search.json
    .venv/bin/python scripts/eval_v2/b2_zenodo.py build             # download, select, tasks -> data/eval-v2/b2/
    .venv/bin/python scripts/eval_v2/b2_zenodo.py show10            # 10 random B2a tasks for hand checking

Network: generic User-Agent `airt-research/0.1`, no auth, <= 1 request per second (429/5xx back off). Only CSV/TSV files
<= 20 MB and short README-like text files are downloaded, into data/ext/zenodo-b2/<record_id>/ (gitignored). Records are
visited in a seeded shuffle (20261117) and accepted until TARGET_TASKS tasks exist, <= PER_RECORD per record.
Select rule per record: a sentence of the description or a README names exactly one code (b2_docs) and the columns it
applies to (named in the sentence, else every numeric column of the record's files where the code occurs and lies
outside the range of the other values); the code must occur in that column; a task is kept only if naive != gold.
"""

import argparse
import csv
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "eval_v2")]

from scripts.eval_v2 import b2_docs, b2_tasks  # noqa: E402

UA = "airt-research/0.1"
SEED = 20261117
QUERY = '"-9999" OR "-999" OR "missing values were coded"'
# Added after the first query gave ~5% usable records (interpretation, see report): same type/access filters.
QUERIES = [
    QUERY,
    '"coded as -9999" OR "coded as -999" OR "coded as 9999" OR "coded as 999" OR "coded as -99"',
    '("missing" AND ("-9999" OR "-999" OR "-99999")) OR "no data value" OR "missing value code"',
    'filetype:(csv OR tsv) AND ("-9999" OR "-999" OR "-99999")',
    'filetype:(csv OR tsv) AND ("missing" OR "no data" OR "nodata") AND ("9999" OR "999" OR "99999")',
    'filetype:(csv OR tsv) AND ("missing values" OR "missing data") AND ("coded as" OR "denoted by" OR "represented by" OR "indicated by")',
    'filetype:(csv OR tsv) AND ("missing values" OR "missing data" OR "no data" OR "nodata")',
    'filetype:(csv OR tsv) AND ("-99" OR "-9" OR "-1") AND ("missing" OR "not available" OR "not measured")',
    'filetype:(csv OR tsv) AND ("fill value" OR "missing value code" OR "NoData value" OR "null value" OR "sentinel")',
]
MAX_HITS_PER_QUERY = 1000
EXT = ROOT / "data/ext/zenodo-b2"
OUT = ROOT / "data/eval-v2/b2"
MAX_TABLE = 20 * 1024 * 1024
MAX_DOC = 200 * 1024
TARGET_TASKS = 50
PER_RECORD = 2
MAX_TABLES_PER_RECORD = 5
OK_LICENSE = re.compile(
    r"^(cc-by(-\d(\.\d)?)?|cc0-1\.0|cc-zero)$", re.I
)  # CC-BY and CC0 only (no NC, SA, ND)
DOC_NAME = re.compile(
    r"(?i)readme|read_me|metadata|dictionary|codebook|description|variables|columns"
)
_last = [0.0]


def get(url: str, **kw) -> requests.Response:
    for attempt in range(6):
        wait = 1.05 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=120, **kw)
        except requests.RequestException:
            time.sleep(2**attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(min(60, 5 * 2**attempt))
            continue
        return r
    raise RuntimeError(f"giving up on {url}")


# ---- search --------------------------------------------------------------------------------------------------------
def search() -> list[dict]:
    """Union of QUERIES (type=dataset, open access), deduplicated by record id; `queries` lists the matching query indices."""
    by_id: dict[str, dict] = {}
    totals = []
    for qi, q in enumerate(QUERIES):
        page, n = 1, 0
        while True:
            r = get(
                "https://zenodo.org/api/records",
                params={
                    "q": q,
                    "type": "dataset",
                    "access_status": "open",
                    "size": 25,
                    "page": page,
                    "sort": "bestmatch",
                },
            )
            r.raise_for_status()
            d = r.json()
            for h in d["hits"]["hits"]:
                n += 1
                md = h["metadata"]
                rec = by_id.setdefault(
                    str(h["id"]),
                    {
                        "id": str(h["id"]),
                        "conceptrecid": str(h.get("conceptrecid", "")),
                        "doi": h.get("doi"),
                        "title": md.get("title"),
                        "license": (md.get("license") or {}).get("id"),
                        "description": md.get("description") or "",
                        "publication_date": md.get("publication_date"),
                        "files": [
                            {
                                "key": f["key"],
                                "size": f["size"],
                                "md5": f.get("checksum", "").removeprefix("md5:"),
                                "url": f["links"]["self"],
                            }
                            for f in h.get("files", [])
                        ],
                        "queries": [],
                    },
                )
                rec["queries"].append(qi)
            if not d["hits"]["hits"] or n >= min(MAX_HITS_PER_QUERY, d["hits"]["total"]):
                break
            page += 1
        totals.append(n)
    hits = list(by_id.values())
    EXT.mkdir(parents=True, exist_ok=True)
    (EXT / "search.json").write_text(
        json.dumps(
            {"queries": QUERIES, "hits_per_query": totals, "total": len(hits), "records": hits},
            ensure_ascii=False,
        )
    )
    return hits


def md5_of(p: Path) -> str:
    h = hashlib.md5()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def download(rec_id: str, f: dict) -> Path | None:
    dest = EXT / rec_id / f["key"]
    if dest.exists() and (not f["md5"] or md5_of(dest) == f["md5"]):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = get(f["url"], stream=True)
    if r.status_code != 200:
        return None
    tmp = dest.with_suffix(dest.suffix + ".part")
    with tmp.open("wb") as o:
        for b in r.iter_content(1 << 20):
            o.write(b)
    if f["md5"] and md5_of(tmp) != f["md5"]:
        tmp.unlink()
        return None
    tmp.rename(dest)
    return dest


# ---- selection -----------------------------------------------------------------------------------------------------
def excluded_ids() -> set[str]:
    ids: set[str] = set()
    for p in (ROOT / "data/census/sample.jsonl", ROOT / "data/census-holdout/sample.jsonl"):
        if p.exists():
            ids |= {
                str(json.loads(x)["record_id"]) for x in p.read_text().splitlines() if x.strip()
            }
    return ids


def shuffled(records: list[dict], seed: int = SEED) -> list[dict]:
    recs = sorted(records, key=lambda r: int(r["id"]))
    random.Random(seed).shuffle(recs)
    return recs


def eligible(rec: dict, excl: set[str]) -> tuple[bool, str]:
    if rec["id"] in excl or rec["conceptrecid"] in excl:
        return False, "census_overlap"
    if not OK_LICENSE.match(rec["license"] or ""):
        return False, "license"
    if not any(
        f["key"].lower().endswith((".csv", ".tsv")) and f["size"] <= MAX_TABLE for f in rec["files"]
    ):
        return False, "no_small_csv_tsv"
    return True, ""


def candidates(rec: dict, tables: dict[str, "pd.DataFrame"], docs: dict[str, str]) -> list[dict]:  # noqa: F821
    """Every (doc sentence, file, column, code) where the code occurs in a numeric column and the template gives a task."""
    headers = sorted({h for df in tables.values() for h in df.columns})
    out, seen = [], set()
    for src, text in docs.items():
        for sent, code in b2_docs.code_sentences(text):
            named = b2_docs.scope_of(sent, headers)
            for fname, df in tables.items():
                cols = [c for c in named if c in df.columns] if named else list(df.columns)
                for col in cols:
                    if (fname, col, code) in seen or not b2_tasks.is_numeric_column(df[col]):
                        continue
                    x = b2_tasks.numeric(df[col])
                    k = int((x == code).sum())
                    if k == 0:
                        continue
                    if not named:  # global statement: only columns where the code is clearly outside the real range
                        rest = b2_tasks.clean(x, code)
                        if (
                            rest.empty
                            or k > 0.8 * x.notna().sum()
                            or rest.min() <= code <= rest.max()
                        ):
                            continue
                    for t in b2_tasks.make_tasks(df, fname, col, code):
                        seen.add((fname, col, code))
                        out.append(
                            {
                                **t,
                                "file": fname,
                                "column": col,
                                "code": code,
                                "n_code": k,
                                "n_numeric": int(x.notna().sum()),
                                "doc_source": src,
                                "doc_sentence": sent,
                                "scope": "named" if named else "global",
                            }
                        )
    return out


def pick(cands: list[dict], rec_id: str, per: int = PER_RECORD) -> list[dict]:
    """Up to `per` tasks, distinct (file, column) first, then distinct template; seeded per record."""
    rng = random.Random(f"{SEED}-{rec_id}")
    pool = sorted(cands, key=lambda c: (c["file"], c["column"], c["template"]))
    rng.shuffle(pool)
    chosen, cols = [], set()
    for c in pool:
        if (c["file"], c["column"]) not in cols:
            chosen.append(c)
            cols.add((c["file"], c["column"]))
        if len(chosen) == per:
            return chosen
    return chosen


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()[:30]


def to_task(rec: dict, c: dict) -> dict:
    return {
        "task_id": f"b2a-{rec['id']}-{slug(Path(c['file']).stem)}-{slug(c['column'])}-{c['template']}",
        "arm": "B2",
        "stratum": "natural",
        "kind": "documented_code",
        "dataset": f"zenodo-{rec['id']}",
        "question": c["question"],
        "answer_type": "number",
        "gold": c["gold"],
        "naive": c["naive"],
        "files": [f"data/ext/zenodo-b2/{rec['id']}/{c['file']}"],
        "sub": "B2a",
        "template": c["template"],
        "column": c["column"],
        "code": b2_tasks.fmt(c["code"]),
        "n_code_rows": c["n_code"],
        "n_numeric_rows": c["n_numeric"],
        "rel_diff": c["rel_diff"],
        "record_id": rec["id"],
        "doi": rec["doi"],
        "license": rec["license"],
        "doc_source": c["doc_source"],
        "doc_sentence": c["doc_sentence"],
        "scope": c["scope"],
    }


def build(target: int = TARGET_TASKS) -> dict:
    recs = json.loads((EXT / "search.json").read_text())["records"]
    excl = excluded_ids()
    tasks, log = [], []
    for rec in shuffled(recs):
        if len(tasks) >= target:
            break
        ok, why = eligible(rec, excl)
        if not ok:
            log.append({"id": rec["id"], "status": why})
            continue
        tabs = sorted(
            (
                f
                for f in rec["files"]
                if f["key"].lower().endswith((".csv", ".tsv")) and f["size"] <= MAX_TABLE
            ),
            key=lambda f: f["key"],
        )[:MAX_TABLES_PER_RECORD]
        docs = {"description": rec["description"]}
        for f in rec["files"]:
            if (
                DOC_NAME.search(f["key"])
                and f["key"].lower().endswith((".txt", ".md"))
                and f["size"] <= MAX_DOC
            ):
                p = download(rec["id"], f)
                if p:
                    docs[f["key"]] = p.read_text(errors="replace")
        if not any(b2_docs.code_sentences(t) for t in docs.values()):
            # nothing in the description or READMEs states a code: skip the table downloads (same outcome, far fewer requests)
            log.append({"id": rec["id"], "status": "no_documented_code"})
            continue
        paths = {f["key"]: download(rec["id"], f) for f in tabs}
        tables = {}
        for k, p in paths.items():
            if p is None:
                continue
            try:
                tables[k] = b2_tasks.read_table(p)
            except Exception as e:
                log.append({"id": rec["id"], "status": f"unreadable:{k}:{type(e).__name__}"})
        cands = candidates(rec, tables, docs) if tables else []
        if not cands:
            log.append({"id": rec["id"], "status": "no_documented_code_in_data"})
            continue
        got = pick(cands, rec["id"])
        tasks += [to_task(rec, c) for c in got]
        log.append(
            {"id": rec["id"], "status": "accepted", "tasks": len(got), "candidates": len(cands)}
        )
    tasks = tasks[:target]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "b2a_tasks.jsonl").write_text(
        "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks)
    )
    (OUT / "b2a_log.json").write_text(json.dumps(log, indent=1))
    return {"tasks": len(tasks), "log": log}


PROV_COLS = [
    "task_id",
    "sub",
    "record_id",
    "doi",
    "license",
    "doc_source",
    "doc_sentence",
    "file",
    "column",
    "code",
    "scope",
    "template",
    "gold",
    "naive",
    "rel_diff",
    "n_code_rows",
    "n_numeric_rows",
]


def write_provenance(tasks: list[dict], path: Path = OUT / "provenance.csv") -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, PROV_COLS, extrasaction="ignore")
        w.writeheader()
        for t in tasks:
            w.writerow({**t, "file": Path(t["files"][0]).name})


def show10(tasks: list[dict], n: int = 10, seed: int = SEED) -> str:
    pick_ = random.Random(seed).sample(tasks, min(n, len(tasks)))
    blocks = []
    for i, t in enumerate(pick_, 1):
        blocks.append(
            f"[{i}] {t['task_id']}  (record {t['record_id']}, {t['license']}, {t['doi']})\n"
            f"    doc ({t['doc_source']}, scope={t['scope']}): {t['doc_sentence']}\n"
            f"    file: {Path(t['files'][0]).name}   column: {t['column']}   code: {t['code']} "
            f"({t['n_code_rows']} of {t['n_numeric_rows']} numeric rows)\n"
            f"    question: {t['question']}\n"
            f"    gold (code = missing): {t['gold']}    naive (code kept): {t['naive']}"
        )
    return "\n\n".join(blocks)


def column_visible(t: dict) -> bool:
    """The question names a column; it must be a column name in the table every condition reads (DuckDB read_csv
    with auto-detection, the C0 view). A header sniffed from a sub-header or units row fails this."""
    import duckdb

    p = str(ROOT / t["files"][0]).replace("'", "''")
    try:
        names = [d[0] for d in duckdb.sql(f"SELECT * FROM read_csv('{p}') LIMIT 0").description]
    except duckdb.Error:
        names = [d[0] for d in duckdb.sql(f"SELECT * FROM read_csv('{p}', all_varchar=true) LIMIT 0").description]
    if t["column"] in names:
        return True
    # a metadata preamble hides the header from auto-detection; the name must still be a field of some early line
    # (a pandas-mangled duplicate such as "FTW.5", or a units row, is not)
    import csv
    import io

    head = (ROOT / t["files"][0]).read_text(errors="replace").splitlines()[:60]
    for line in head:
        for sep in (",", ";", "\t"):
            if t["column"] in next(csv.reader(io.StringIO(line), delimiter=sep), []):
                return True
        if t["column"] in line.split():
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["search", "build", "assemble", "show10"])
    ap.add_argument("--target", type=int, default=TARGET_TASKS)
    a = ap.parse_args()
    if a.cmd == "search":
        h = search()
        print(len(h), "records")
    elif a.cmd == "build":
        r = build(a.target)
        from collections import Counter

        print(r["tasks"], "tasks;", dict(Counter(x["status"].split(":")[0] for x in r["log"])))
    elif a.cmd == "assemble":
        from collections import Counter

        from scripts.eval_v2 import b2_holdout

        a_tasks = [
            json.loads(x) for x in (OUT / "b2a_tasks.jsonl").read_text().splitlines() if x.strip()
        ]
        kept = [t for t in a_tasks if column_visible(t)]
        print(f"B2a: {len(a_tasks) - len(kept)} tasks dropped, their column name is not a header the agent sees")
        allt = kept + b2_holdout.build()
        (OUT / "tasks.jsonl").write_text(
            "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in allt)
        )
        write_provenance(allt)
        print(
            len(allt),
            "tasks:",
            dict(Counter(t["sub"] for t in allt)),
            "records:",
            len({t["record_id"] for t in allt}),
        )
        print("licenses:", dict(Counter(t["license"] for t in allt)))
    else:
        tasks = [
            json.loads(x) for x in (OUT / "b2a_tasks.jsonl").read_text().splitlines() if x.strip()
        ]
        print(show10(tasks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
