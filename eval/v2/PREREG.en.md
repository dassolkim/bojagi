# agent-eval-v2 preregistration (English translation)

> **Translation note.** This is an English translation of `eval/v2/PREREG.md`, which was written in Korean, committed, and tagged `agent-eval-v2-frozen` (commit `2549b36`, 2026-11-13 10:21 KST) before the first main run. The translation was made after the runs (2026-11-13) for reviewers and changes no content. Where the two differ, the Korean original at the tag is authoritative. Comments in square brackets are translator's notes, not part of the original.

Fixes from the independent pre-freeze audit (11/13, Opus): model errors count as wrong answers instead of being re-run; B3 clusters are the original tables; B3 file names are neutralized (label cues removed) and the dataset name is part of the ADP cache key; the B2 Excel sheet is specified; 4 B2a tasks whose column names are not visible are excluded; NaN elements in gold answers are graded; the raw-condition row cap equals airt's (10,000); run records store the end of the final text and all messages; the freeze list is extended (`eval_baselines.py`, the ADP build list, package hashes).

Design: `docs/research/25-dryrun-design.md` v1.3 (§13 strong-model stage, approved by the user 11/13). This document is committed before the main runs and fixed with the tag `agent-eval-v2-frozen`. After the freeze, only bug fixes may change, and they are recorded in `eval/v2/DEVIATIONS.md`. Input hashes are in `eval/v2/FREEZE.json` (checked with `scripts/eval_v2/freeze.py --verify`).

## 1. Question
For the same model and the same task, is an agent given airt's output (Parquet + SKILL.md card + airt tools) more accurate than an agent given the raw files? Does it do no harm on defects outside airt's scope and on out-of-scope tables?

## 2. Tasks (fixed)
| Set | File | Tasks | In primary analysis |
|---|---|---|---|
| B1-A (defects in airt's scope: placeholder numbers K1, split files K6, thousands separators K3) | `data/eval-v2/b1/tasks.audited.jsonl` | 360 | 283 passing the leak audit (K1 141, K6 133, K3 9), 55 datasets |
| B1-S (control: answer does not change) | same file | 150 | 126 |
| B1-O (outside airt's scope: duplicated rows K7, ×10 errors K8) | same file | 100 | 89 |
| B1-U (ambiguous gold: unit in header K4, "(est.)" annotation K3) | same file | 100 | 88, exploratory |
| B2 (natural defects: 36 Zenodo documented codes, 9 census holdout) | `data/eval-v2/b2/tasks.audited.jsonl` | 45 | 25, secondary |
| B3 (AnTBench, out-of-scope tables) | `data/eval-v2/b3/tasks.jsonl` | 400 (200 Wrong + 200 paired Correct), cluster = original table, 142 | 400 |

- Gold: for B1, the value of oracle code, verified by reproducing the DataBench gold, run on the table with the defect repaired. For B2, the value with the codes removed as missing, following the authors' documentation and the user's adjudication. For B3, the AnTBench label.
- Leak audit (§2.5 v1.1): if a numeric gold answer is visible in the context of any condition, the task is removed from the primary analysis under all conditions. Categorical gold answers that appear as data values stay in the primary analysis and are removed in a sensitivity analysis (`--strict-leak`). Tasks removed by the audit are still run (for an inclusive sensitivity analysis).

## 3. Conditions, models, repetitions
- Conditions: C0 raw, C0i raw + one-line check instruction, C1 profile, C2 airt, (secondary) C1′ unrelated card, C3 airt tables only. B3 uses C0 and C2 only.
- Primary models: `openai:gpt-6-luna`, `openrouter:anthropic/claude-haiku-5.5`. Primary conditions × 2 runs. C1′ and C3 × 1 run.
- Secondary models: `openrouter:deepseek/deepseek-v4.1-flash`, B1 primary conditions × 1 run (pilot tool errors 0/240, passed the retention criterion). Strong models `openai:gpt-6.1-sol`, `openrouter:anthropic/claude-sonnet-5.5`: all 283 B1-A tasks (`data/eval-v2/b1/sol_task_ids.txt`) × C0, C0i, C2 × 1 run; B3 400 × C0, C2 × 1 run. Sonnet passed the retention criterion with pilot tool errors 0/120.
- The base system prompt is byte-identical across conditions. Turn cap 10, tool-call cap 40, 300 s.

## 4. Hypotheses and decision rules
- H1 (fixed sequence): on B1-A, C2 − C0 > 0 (H1a), then C2 − C0i > 0 (H1b), then C2 − C1 > 0 (H1c). A step is tested only if the previous null is rejected.
- Estimand: per task, average the success rate over the two primary models and their repetitions, take the condition difference, then average over tasks.
- Inference: dataset-cluster BCa bootstrap, 10,000 resamples (seed 20261119), and a cluster sign-flip permutation test. Reject only if the estimate > 0, permutation p < 0.05 (two-sided), and the 95% CI excludes 0. If the two disagree, take the conservative one.
- H2 non-inferiority: on B1-S, the lower bound of the 95% CI of C2 − C0 > −0.05.
- H3 equivalence: on B1-O and B3, the 90% CI of C2 − C0 lies within ±0.05. For B3, AnTBench label-mode metrics (macro F1, Wrong recall, Correct F1) are also reported.
- Errors, timeouts, format failures, and model errors (`model_error`) are wrong answers. Error rates are reported per condition. Only transient provider errors (HTTP 408/409/429/5xx, connection errors, `infra`) are re-run.
- airt build failures (2 B2 tasks, 1 B3 task) count as wrong answers under C2 and C3 (conservative, against airt). Their number is reported separately.
- By defect type, by model, outcome category (CA/CR/FR/MR/WBC/WF/FMT), cost and tokens, and the number of C2 automatic repairs are reported descriptively.
- Strong models (sol, Sonnet) are reported per model and pooled as a strong tier (B1-A C2−C0, C2−C0i, B3 C2−C0) as exploratory results. They are not used for the primary decisions.
- All numbers are produced by one run of `scripts/eval_v2/report.py`. Sensitivity analyses: excluding format failures, excluding automatic-repair runs and tasks, strict leak, leak-inclusive.

## 5. What was already seen in the pilot (disclosed)
The pilot used 5 datasets and 60 tasks (B1) that do not overlap the main tasks, and 20 AnTBench items (B3) whose tables do not overlap. It is not used for the main decisions. Changes made after the pilot are v1.2 (§2.4a): K3 "(est.)" annotations moved to U, 360 A tasks sampled, categorical comparator fixed.
- B1-A (pilot, including K3 annotations, primary models): C2 − C0 −0.03 [−0.16, +0.07]. K1 +0.05, K6 0.00, K3 −0.21.
- C0i (one-line instruction) was highest on K1 (0.91 vs. C2 0.82).
- B3 (pilot, 20 items): C2 − C0 −0.18 [−0.34, −0.03], because airt read the header rows of report-style tables as data and turned text values in numeric columns into missing values.
- Strong-model compatibility pilot (v1.3): Sonnet on the 60 B1 pilot tasks C0 0.78, C2 0.70 (errors 0/120). B3 pilot, 20 items: sol C0 1.00, C2 1.00; Sonnet 0.95, 0.90 (errors 0/80).

## 6. Run order and cost gate
Gate: before a stage starts, cumulative actual cost + the stage estimate ≤ 80% of the limit (OpenAI $80, OpenRouter $120). `run.py` enforces it. Runs are not repeated after seeing results. Only `infra` errors are re-run with the same seed.

| Stage | Content | Estimate (OpenAI / OpenRouter) |
|---|---|---|
| S6a | B1 710 tasks × C0, C0i, C1, C2 × 2 runs × luna, Haiku | $6.4 / $9.2 |
| S6b | B3 400 × C0, C2 × 1 run × luna, Haiku | $1.5 / $2.5 |
| S6c | B2 45 × C0, C0i, C1, C2 × 2 runs × luna, Haiku | $0.5 / $0.7 |
| S7a | B1 710 × C1′, C3 × 1 run × luna, Haiku | $1.0 / $2.3 |
| S7b | DeepSeek B1 710 × primary conditions × 1 run | — / $10.7 |
| S7c | sol B1-A 283 × C0, C0i, C2 × 1 run | $15 / — |
| S7d | Sonnet B1-A 283 × C0, C0i, C2 × 1 run | — / $19 |
| S7e | sol, Sonnet B3 400 × C0, C2 × 1 run | $27 / $25 |
| Total | (actual so far: OpenAI about $3.6, OpenRouter about $5.9) | ≈ $55 / ≈ $75 |

Commands (all `PYTHONPATH=. .venv/bin/python scripts/eval_v2/run.py`; the OpenRouter key is read into an environment variable only at run time):
```
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C0,C0i,C1,C2 --models openai:gpt-6-luna,openrouter:anthropic/claude-haiku-5.5 --reps 2 --run-id v2-b1-primary --max-usd 25
--tasks data/eval-v2/b3/tasks.jsonl --conditions C0,C2 --models openai:gpt-6-luna,openrouter:anthropic/claude-haiku-5.5 --reps 1 --run-id v2-b3 --max-usd 8
--tasks data/eval-v2/b2/tasks.audited.jsonl --conditions C0,C0i,C1,C2 --models openai:gpt-6-luna,openrouter:anthropic/claude-haiku-5.5 --reps 2 --run-id v2-b2 --max-usd 3
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C1p,C3 --models openai:gpt-6-luna,openrouter:anthropic/claude-haiku-5.5 --reps 1 --run-id v2-b1-secondary --max-usd 6
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C0,C0i,C1,C2 --models openrouter:deepseek/deepseek-v4.1-flash --reps 1 --run-id v2-b1-deepseek --max-usd 15
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C0,C0i,C2 --models openai:gpt-6.1-sol --reps 1 --run-id v2-b1-sol --task-ids "$(paste -sd, data/eval-v2/b1/sol_task_ids.txt)" --max-usd 25
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C0,C0i,C2 --models openrouter:anthropic/claude-sonnet-5.5 --reps 1 --run-id v2-b1-sonnet --task-ids "$(paste -sd, data/eval-v2/b1/sol_task_ids.txt)" --max-usd 30
--tasks data/eval-v2/b3/tasks.jsonl --conditions C0,C2 --models openai:gpt-6.1-sol,openrouter:anthropic/claude-sonnet-5.5 --reps 1 --run-id v2-b3-strong --max-usd 70
```
Analysis: `report.py --runs data/eval-v2/runs/v2-*.jsonl --tasks <the three task files> --regrade --out-md eval/v2/report.md --out-json eval/v2/report.json`. With `--regrade`, grading always follows the frozen `compare.py`.

## 7. Known limitations
- The injected defects are semi-synthetic: questions and gold answers are external, but we chose the defect types and rates.
- The leak audit is conservative (decoy gold exposure rate for numbers 25%). Many numeric questions are removed. Most clean numeric questions in S are removed, so H2 rests mostly on categorical and list questions.
- The missing-code statements in B2a all refer to the whole dataset (no statement names a column).
- The 3 B2b tasks use CC-BY-NC material. They are used only for internal evaluation and are not redistributed.
- For top-k questions with ties, the gold depends on tie handling (the same noise under every condition).
- airt build failures: 2 B2 tasks (whitespace-delimited files), 1 B3 task (multi-line title). They count as wrong under C2 and C3.
- The base prompt's sentence "do not put units or ids in answer" conflicts with questions that ask for an id (e.g., Delicatessen-q010). It is the same under every condition.
- The C2 tool descriptions contain wording from airt's bio pack (measurement, compound, citing via get_provenance). This is the result of using airt as shipped.
- Some tasks have gold answers that depend on interpretation (e.g., 011_SF-q007, whether events with unknown year enter the denominator). The same noise under every condition.
- Sonnet 5.5 was the second-attempt author of oracle code (25 of 766 accepted; the rest luna). Oracle code is not visible under any condition.
- 3 tasks whose gold strings were broken by commas inside elements, so that no answer could be correct, were found with `winnable_check.py` and removed under all conditions.
