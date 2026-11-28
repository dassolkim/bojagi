# Data in this repository

This directory holds the records of the agent-eval-v2 evaluation and of the repository census. It does not hold
third-party tables. Each source is identified below, with the script that fetches or rebuilds it.

## Published

| Path | Content |
|---|---|
| `eval-v2/b1/tasks.audited.jsonl` | B1 tasks (710): question, gold, naive answer, injection parameters (kind, seed, target), leak-audit decision. Frozen (`eval/v2/FREEZE.json`). |
| `eval-v2/b1/tasks.jsonl`, `leak_audit.jsonl` | B1 tasks before the leak audit, and the per-condition audit that `scripts/eval_v2/apply_leak_audit.py` merges into the audited file. |
| `eval-v2/b1/oracle.jsonl` | Oracle answers for DataBench questions: the code an LLM wrote, its answer, and the agreement with the original DataBench answer. Frozen. |
| `eval-v2/b1/fetch_log.json`, `unwinnable.json`, `sol_task_ids.txt`, `supply*.txt`, `pilot_datasets.json` | Fetch log (rows kept per dataset), tasks excluded as unwinnable, strong-model task list (frozen), supply summaries, pilot draw. |
| `eval-v2/b2/` | B2 tasks (45) over Zenodo files whose documentation names a missing-value code: `tasks.audited.jsonl` (frozen), `provenance.csv` (record id, DOI, license, the documenting sentence), supply log and leak audit. |
| `eval-v2/b3/tasks.jsonl` | B3 tasks (400) from AnTBench: question, label, AnTBench id and error location. Frozen. |
| `eval-v2/*/tasks.adp_build.jsonl` | Build outcome of the ADP for each task (frozen). |
| `eval-v2/runs/v2-*.jsonl` | One summary record per agent run of the main study (22,658 records): task, condition, model, answer, grade, tokens, cost, tool counts, and the final message truncated to 1,500 characters. |
| `eval-v2/runs/pilot-*.jsonl`, `eval-v2/pilot/` | Summary records and report of the preregistered pilot. Smoke-test runs of the harness are not included. |
| `eval-v2/spend.json` | API spend ledger. |
| `census-holdout/` | Census holdout: sampling frame, sample (record id, DOI, title, license, file name, md5), per-file build results, summary, label items, the label of each model family, the human review sheet and the precision scores. |

`sha256sum` of the frozen files matches `eval/v2/FREEZE.json`.

## Not published (fetch or rebuild)

| Source | License | Used for | How to get it |
|---|---|---|---|
| DataBench (`cardiffnlp/databench` on Hugging Face) | see the dataset card | B1 tables | `scripts/eval_v2/databench_fetch.py`, then `PYTHONPATH=. python -m scripts.eval_v2.assemble` rebuilds the injected copies (seeded); each task records its injection kind, seed and target |
| AnTBench (https://github.com/Wei12097/AnTBench) | Apache-2.0 | B3 tables | place `all.json` and `csv/` under `data/ext/antbench/`, then `scripts/eval_v2/b3_antbench.py` |
| Zenodo records listed in `eval-v2/b2/provenance.csv` (three files of record 15751464 are CC-BY-NC-4.0) | per record | B2 tables | `scripts/eval_v2/b2_zenodo.py`, `scripts/eval_v2/b2_holdout.py` |
| Zenodo census sample (`census-holdout/sample.jsonl`) | per record | census | `scripts/census/sample_zenodo.py --out data/census-holdout --seed 20261112` (reuses the saved `frame.json`; md5-verified), then `scripts/census/measure.py --sample data/census-holdout/sample.jsonl --out data/census-holdout/results.jsonl --workspace data/census-holdout/ws` |
| Institute datasets of the build study | per record | Section 6 | see `paper/edbt27/dataon-records.md` (DOIs) |
| ADP builds (`eval-v2/ws/`) and full agent transcripts (`runs/*.messages/`) | derived from the tables above | post hoc card analyses | rebuilt by `scripts/eval_v2/build_adps.py`; transcripts are not published because tool results contain table rows |

## Regenerating the reported numbers

    python scripts/eval_v2/report.py --runs data/eval-v2/runs/v2-*.jsonl \
      --tasks data/eval-v2/b1/tasks.audited.jsonl data/eval-v2/b2/tasks.audited.jsonl data/eval-v2/b3/tasks.jsonl \
      --regrade --out-md eval/v2/report.md --out-json eval/v2/report.json

This needs only the files above. `scripts/eval_v2_posthoc/outcomes.py` also runs from them; `card_flag.py` and
`effort_cost.py` read the ADP builds and therefore need the third-party tables.
