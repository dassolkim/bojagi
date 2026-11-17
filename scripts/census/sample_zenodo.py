"""Sampling frame + downloads for the repository census (Zenodo only). Measures nothing.

Frame: Zenodo records, resource type dataset, open access, publication_date 2019-01-01..2025-12-31, with at
least one file whose extension is in EXTS. The frame is written to data/census/frame.json before any download.
Draw: month slices (each < 10 000 hits, the search window limit); one uniform random rank over the whole frame
per sample, mapped to (slice, offset) and fetched as page=offset+1 with size=1. Seeded, so rerunning reproduces
the draw from the saved frame. Reuses bojagi.intake.Resolver / RemoteFile / fetch (md5-checked, idempotent).
"""

import argparse
import hashlib
import json
import random
import time
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from bojagi.intake._download import fetch
from bojagi.intake._resolve import ZENODO, IntakeError, RemoteFile, RemoteRecord, Resolver

UA = "airt-census/0.1"
EXTS = ("csv", "tsv", "tab", "xlsx", "xls", "json")  # .txt deliberately excluded, see BIASES
START, END = "2019-01-01", "2025-12-31"
MAX_FILE = 50 * 1024 * 1024
PER_RECORD = 3
MIN_INTERVAL = 1.0
FILETYPE_Q = f"filetype:({' OR '.join(EXTS)})"
BASE_PARAMS = {"type": "dataset", "access_status": "open", "sort": "oldest"}
BIASES = [
    "txt excluded: most .txt files are READMEs/logs; tab-delimited .txt datasets are therefore outside the frame.",
    "xlsm/ods/gz/zip excluded: tabular data inside archives or compressed files is not reachable.",
    "Zenodo search shows the latest version of each concept record only; publication_date is that version's.",
    "filetype: matches the extension facet; the 50 MB limit cannot be expressed in a query, so it is applied "
    "per file after the draw (records whose tabular files are all too big are drawn but skipped as too_big).",
    "Records with many files: the full file list is read from /records/<id>; up to 3 eligible files are kept.",
    "Index drift: counts are a snapshot at frame time; offsets past a slice's current end are redrawn.",
    "Sort order within a slice is 'oldest' (creation time); ranks are uniform so order does not bias the draw.",
    "Zenodo skews toward a few prolific depositors (bulk uploads); each record is weighted equally, not each depositor.",
]


class Polite(httpx.Client):
    """<= 1 request/second across the whole run, backoff on 429/5xx/network errors."""

    last = 0.0

    def send(self, request, **kw):  # type: ignore[override]
        for attempt in range(6):
            wait = MIN_INTERVAL - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                r = super().send(request, **kw)
            except httpx.TransportError:
                if attempt == 5:
                    raise
                time.sleep(2 ** (attempt + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 5:
                ra = r.headers.get("retry-after", "")
                r.close()
                time.sleep(max(int(ra) if ra.isdigit() else 0, 2 ** (attempt + 2)))
                continue
            return r
        raise RuntimeError("unreachable")


def months() -> list[tuple[str, str]]:
    out = []
    for y in range(2019, 2026):
        for m in range(1, 13):
            out.append((f"{y}-{m:02d}-01", f"{y}-{m:02d}-{monthrange(y, m)[1]:02d}"))
    return out


def query(a: str, b: str) -> str:
    return f"{FILETYPE_Q} AND publication_date:[{a} TO {b}]"


def search(client: httpx.Client, a: str, b: str, **extra: int) -> dict:
    r = client.get(f"{ZENODO}/records", params={**BASE_PARAMS, "q": query(a, b), **extra})
    r.raise_for_status()
    return r.json()


def build_frame(client: httpx.Client, seed: int, target: int) -> dict:
    slices: list[dict] = []

    def add(a: str, b: str) -> None:
        total = search(client, a, b, size=1)["hits"]["total"]
        da, db = date.fromisoformat(a), date.fromisoformat(b)
        if total > 9000 and da != db:  # keep margin under the 10 000 window; halve the date range
            mid = da + (db - da) // 2
            add(a, mid.isoformat())
            add((mid + timedelta(days=1)).isoformat(), b)
        else:
            if total > 10000:
                raise SystemExit(f"single day {a} has {total} > 10000 hits")
            slices.append({"from": a, "to": b, "count": total})

    for a, b in months():
        add(a, b)
    return {
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "repository": "zenodo",
        "definition": {
            "resource_type": "dataset",
            "access": "open",
            "published": [START, END],
            "extensions": list(EXTS),
            "max_file_bytes": MAX_FILE,
            "files_per_record": PER_RECORD,
        },
        "api": {
            "endpoint": f"{ZENODO}/records",
            "params": BASE_PARAMS,
            "q_template": "filetype:(csv OR tsv OR tab OR xlsx OR xls OR json) AND publication_date:[<from> TO <to>]",
            "count_call": "GET with size=1 per slice (calendar month, halved by date until <= 9000 hits or a single day); hits.total is the slice count",
            "draw_call": "GET same query with size=1&page=<offset+1>, then GET /records/<id> via airt Resolver.zenodo_record",
            "user_agent": UA,
        },
        "slices": slices,
        "frame_size": sum(s["count"] for s in slices),
        "frame_size_note": "records with >=1 file of those extensions; the 50 MB condition is not in the count",
        "seed": seed,
        "target_records": target,
        "scheme": "uniform random ranks over the concatenated month slices, without replacement",
        "known_biases": BIASES,
    }


def draw(frame: dict, extra: int) -> list[int]:
    """Ordered ranks; the first `target` are the sample, the rest are replacements if a fetch fails."""
    rng = random.Random(frame["seed"])
    return rng.sample(range(frame["frame_size"]), frame["target_records"] + extra)


def locate(frame: dict, rank: int) -> tuple[dict, int]:
    for s in frame["slices"]:
        if rank < s["count"]:
            return s, rank
        rank -= s["count"]
    raise IndexError(rank)


def ext_of(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def row(rec: RemoteRecord | None, rid: str, **kw) -> dict:
    base = {
        "record_id": rid,
        "doi": None,
        "title": None,
        "keywords": [],
        "license": None,
        "file": None,
        "extension": None,
        "size": None,
        "md5": None,
        "path": None,
    }
    if rec:
        doi = next((i[4:] for i in rec.meta.identifiers if i.startswith("doi:")), None)
        base.update(
            doi=doi,
            title=rec.meta.title,
            keywords=list(rec.meta.keywords),
            license=rec.license_spdx,
        )
    return {**base, **kw}


def process(
    client, rid: str, root: Path, seed: int, spent: int, budget: int
) -> tuple[list[dict], int]:
    try:
        rec = Resolver(client).zenodo_record(rid)
    except (IntakeError, httpx.HTTPError) as e:
        return [row(None, rid, status="skipped", reason="http_error", detail=str(e)[:200])], 0
    if not rec.open_access:
        return [row(rec, rid, status="skipped", reason="not_open")], 0
    tab = [f for f in rec.files if ext_of(f.name) in EXTS]
    if not tab:
        return [row(rec, rid, status="skipped", reason="no_tabular_file")], 0
    ok = sorted((f for f in tab if f.size is not None and f.size <= MAX_FILE), key=lambda f: f.name)
    if not ok:
        return [
            row(
                rec,
                rid,
                file=tab[0].name,
                extension=ext_of(tab[0].name),
                size=tab[0].size,
                status="skipped",
                reason="too_big",
            )
        ], 0
    h = int(hashlib.sha256(f"{seed}:{rid}".encode()).hexdigest(), 16)
    pick = random.Random(h).sample(ok, min(PER_RECORD, len(ok)))
    rows, got = [], 0
    for f in sorted(pick, key=lambda f: f.name):
        dest = root / "files" / rid / f.name.replace("/", "_")
        kw = dict(file=f.name, extension=ext_of(f.name), size=f.size, md5=f.md5, path=str(dest))
        if spent + got + (f.size or 0) > budget:
            rows.append(row(rec, rid, **{**kw, "path": None}, status="skipped", reason="budget"))
            continue
        try:
            if fetch(
                client,
                RemoteFile(name=f.name, url=f.url, size=f.size, md5=f.md5),
                dest,
                max_bytes=MAX_FILE,
            ):
                got += f.size or 0
            rows.append(row(rec, rid, **kw, status="downloaded"))
        except (IntakeError, httpx.HTTPError) as e:
            rows.append(
                row(
                    rec,
                    rid,
                    **{**kw, "path": None},
                    status="skipped",
                    reason="http_error",
                    detail=str(e)[:200],
                )
            )
    return rows, got


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path("data/census"))
    ap.add_argument("--seed", type=int, default=20261111)
    ap.add_argument("--records", type=int, default=150)
    ap.add_argument(
        "--spare", type=int, default=30, help="extra ranks kept in the frame file as replacements"
    )
    ap.add_argument("--max-total-bytes", type=int, default=3 * 1024**3)
    ap.add_argument(
        "--refresh-frame", action="store_true", help="recount slices (changes the draw)"
    )
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    fp = a.out / "frame.json"
    client = Polite(timeout=120, headers={"User-Agent": UA})

    if fp.exists() and not a.refresh_frame:
        frame = json.loads(fp.read_text())
        if frame["seed"] != a.seed or frame["target_records"] != a.records:
            raise SystemExit("frame.json has another seed/record count; pass --refresh-frame")
    else:
        frame = build_frame(client, a.seed, a.records)
        fp.write_text(json.dumps(frame, indent=1))  # frame is on disk before any download
    print(f"frame: {frame['frame_size']:,} records")

    ranks = draw(frame, a.spare)
    # resolve ranks -> record ids (cached in frame.json so reruns do no searching)
    ids: dict[str, str] = frame.setdefault("rank_to_record", {})
    for rk in ranks:
        if str(rk) in ids:
            continue
        s, off = locate(frame, rk)
        try:
            d = search(client, s["from"], s["to"], size=1, page=off + 1)
            hit = d["hits"]["hits"]
            ids[str(rk)] = str(hit[0]["id"]) if hit else ""
        except httpx.HTTPError:
            ids[str(rk)] = ""
        fp.write_text(json.dumps(frame, indent=1))
        if sum(1 for r in ranks if ids.get(str(r))) >= a.records + a.spare:
            break
    chosen: list[str] = []
    for rk in ranks:
        rid = ids.get(str(rk))
        if rid and rid not in chosen and len(chosen) < a.records:
            chosen.append(rid)
    frame["sample_record_ids"] = chosen
    fp.write_text(json.dumps(frame, indent=1))

    rows, spent = [], 0
    for i, rid in enumerate(chosen, 1):
        r, got = process(client, rid, a.out, a.seed, spent, a.max_total_bytes)
        spent += got
        rows += r
        print(
            f"[{i}/{len(chosen)}] {rid}: "
            + ", ".join(x.get("status", "") + ":" + (x.get("reason") or "") for x in r),
            flush=True,
        )
    with (a.out / "sample.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows; bytes newly downloaded {spent:,}")


if __name__ == "__main__":
    main()
