# Repository census: Zenodo sampling and download

Builds the sampling frame and downloads files only; it measures nothing.

Frame: Zenodo records of type dataset, open access, published 2019-01-01..2025-12-31, with at least one file
with extension csv, tsv, tab, xlsx, xls or json (`.txt` excluded: mostly READMEs and logs). Per-file limit
50 MB, up to 3 files per record, picked deterministically from the seed.

Queries (`GET https://zenodo.org/api/records`, `type=dataset&access_status=open&sort=oldest`):

    q = filetype:(csv OR tsv OR tab OR xlsx OR xls OR json) AND publication_date:[<from> TO <to>]

One query per calendar month, halved by date until a slice has at most 9000 hits or is one day (Zenodo's 10 000 hit window). `size=1` gives the slice count.
A uniform random rank over the summed slices, seed 20261111, maps to (slice, offset) and is fetched as
`page=offset+1`. The full record then comes from `bojagi.intake.Resolver.zenodo_record`; files go through
`bojagi.intake._download.fetch` (md5 verified). 150 records are drawn, with spare ranks as replacements for failed
lookups. Requests are at most 1 per second with backoff on 429 and a generic `airt-census/0.1` User-Agent.

Outputs (under gitignored `data/census/`): `frame.json` (definition, counts, biases, drawn ids, written before
any download), `sample.jsonl` (one row per file or skipped record), `files/<record_id>/`.

Known biases: see `known_biases` in `frame.json`. Main ones: `.txt`, archives and `.xlsm` are out of frame;
latest version per concept record only; the 50 MB limit is applied after the draw; counts are a snapshot, so a
rerun with `--refresh-frame` gives a different draw; bulk depositors weigh as much as single ones per record.

Rerun (idempotent, verified files are skipped; reuses the saved frame):

    uv run python scripts/census/sample_zenodo.py [--seed 20261111] [--records 150] [--refresh-frame]
