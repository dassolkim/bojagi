# bojagi

Bojagi builds AI-ready data packages from tabular research files. For each dataset it writes typed Parquet
tables, a manifest, and a `SKILL.md` card that lists rule-based findings (placeholder codes, text in numeric
columns, units in headers, columns missing from some files, and others) with advice on how to treat them. It serves
the packages to LLM agents over the Model Context Protocol (MCP) with five tools: `search_datasets`,
`describe_dataset`, `query_sql` (read-only DuckDB SQL), `get_provenance` (the source row behind an output row), and
`retrieve`. The build is rule-based and deterministic and calls no LLM; an optional LLM planner (`--planner`) exists
but was not used in the evaluation. The name is the Korean wrapping cloth (보자기) used to bundle things for carrying.

This repository is the code and artifact release for the paper *Packaging Research Data for LLM Agents: Lessons
from a Preregistered Evaluation Against a One-Line Instruction* (EDBT 2027 Industrial & Applications track, under
review).

## Status

Research prototype. Bojagi was evaluated before its planned deployment on AI-OS, the shared AI platform of Korea's
government-funded research institutes. In a preregistered experiment with 22,658 agent runs over five LLMs, for the
two primary models the package improves accuracy on in-scope defects by 13.4 points over raw files (95% CI 9.6 to
17.7). Against a one-line instruction that names the defect types, it shows no detectable gain (+0.2 points, CI
-3.8 to 3.7). See the paper for the full results, including where the package helps and where it hurts.

## Install and quick start

Python 3.12 is required. Use [uv](https://docs.astral.sh/uv/):

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[serve,xlsx]"      # serve: MCP/HTTP server; xlsx: spreadsheets
```

Build a package from a folder (one folder = one dataset) and serve the workspace over MCP (stdio):

```bash
bojagi onboard path/to/dataset-folder --root ws
bojagi serve --root ws                 # MCP over stdio; --http for an HTTP API
```

An MCP client starts the server with the command `bojagi` and the arguments `["serve", "--root", "<workspace>"]`.
The default workspace is `.airt`. Local files given without `--source` are treated as restricted data with an
unknown license; `serve --for-model <model>` hides restricted datasets from an external model. Other commands:
`bojagi export` (Croissant 1.1 metadata with RAI fields), `bojagi report`, `bojagi plan-schema`, `bojagi version`.
Run the tests with `uv pip install -e ".[dev]"` and `pytest`.

## Repository layout

| Path | Contents |
|---|---|
| `src/bojagi/` | The package: `formats` (parsers), `structure` (profiler and finding rules), `plan` (plan IR and DuckDB executor with invariants), `adp` (package, card, Croissant), `serve` (catalog, MCP and HTTP servers), `cli.py` |
| `tests/` | Unit and evaluation-harness tests |
| `scripts/eval_v2/` | Evaluation harness: task assembly and defect injection, leak audit, package builds, agent runner, grader, freeze manifest, `report.py` |
| `scripts/eval_v2_posthoc/` | Post hoc analyses (not preregistered) |
| `scripts/census/` | Zenodo census: sampling, build measurement, finding labels |
| `eval/v2/` | Preregistration (`PREREG.md`, Korean; `PREREG.en.md`, English translation), `DEVIATIONS.md`, `FREEZE.json`, reports, `posthoc/` outputs |
| `data/eval-v2/` | Task files with leak-audit results (`b1/`, `b2/`, `b3/`), run records (`runs/*.jsonl`) |

Condition names in the code and reports: `C0` raw files, `C0i` one-line instruction, `C1` profile, `C2` bojagi
package, `C1p` unrelated card, `C3` tables only.

The evaluation ran under the package name `airt`. The package was renamed to `bojagi` after all analyses, without
behavior change (`eval/v2/DEVIATIONS.md`, item 4); strings that enter hashes or agent context keep the old name
(default workspace `.airt`, MCP server name, Croissant namespace). The tag `agent-eval-v2-frozen` marks the freeze
and `evaluated-airt` the last commit before the rename. The public history is a curated re-commit of the
development repository; the file hashes in `eval/v2/FREEZE.json` verify the frozen evaluation code.

## Reproducing the paper's numbers

No LLM or network is needed to recompute the reported numbers from the run records. Install as above; the analysis
scripts use pandas and numpy, and the figure script also needs matplotlib (`uv pip install matplotlib`).

```bash
# Confirmatory analysis (PREREG section 6): regenerates eval/v2/report.md and report.json
python scripts/eval_v2/report.py --runs data/eval-v2/runs/v2-*.jsonl \
  --tasks data/eval-v2/b1/tasks.audited.jsonl data/eval-v2/b2/tasks.audited.jsonl data/eval-v2/b3/tasks.jsonl \
  --regrade --out-md eval/v2/report.md --out-json eval/v2/report.json
```

`--regrade` grades every answer with the frozen `compare.py`. Add `--strict-leak` or `--include-excluded` for the
sensitivity reports. Post hoc analyses write to `eval/v2/posthoc/`:

```bash
python scripts/eval_v2_posthoc/outcomes.py       # run records and task files only
python scripts/eval_v2_posthoc/card_flag.py      # also needs rebuilt raw files and package builds
python scripts/eval_v2_posthoc/effort_cost.py    # also needs package builds and census results
python paper/edbt27/figures/make_figures.py      # report.json, card_flag.json, run records
```

Package builds are rebuilt with `scripts/eval_v2/build_adps.py --tasks <task file>` (rule-only, no network).

Rerunning the agents (`scripts/eval_v2/run.py`, commands in PREREG section 6) needs `.[agents,eval]`, API keys,
and the third-party data below.

## Data not redistributed

- **DataBench and AnTBench tables.** Task files identify each source table. `scripts/eval_v2/databench_fetch.py`
  downloads DataBench; the released injection code (`inject.py`, `assemble.py`) rebuilds the B1 defects by seed.
  `b3_antbench.py` reads AnTBench from its repository.
- **Three B2 tasks under CC-BY-NC.** Their source files (Zenodo record 15751464) are not included;
  `scripts/eval_v2/b2_zenodo.py` downloads them.
- **Institute datasets** used in the build study. The 15 source records are listed with DOIs and licenses.
- **Package builds**, which contain the data.
- **Full agent transcripts** (`*.messages`). Available on request.

## License

MIT License, copyright (c) 2026 Dasol Kim (see `LICENSE`). Task rows derived from third-party data follow the
licenses of their sources.

## Citation

```bibtex
@inproceedings{kim2027bojagi,
  title     = {Packaging Research Data for {LLM} Agents: Lessons from a Preregistered Evaluation
               Against a One-Line Instruction},
  author    = {Kim, Dasol},
  booktitle = {EDBT 2027 (under review)},
  year      = {2027}
}
```
