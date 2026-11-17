# Effort and cost (post hoc)

Post hoc, computed after unblinding, not preregistered. Produced by `scripts/eval_v2_posthoc/effort_cost.py` from the run records loaded as in `scripts/eval_v2/report.py --regrade` (19,362 analysed runs, 1,011 tasks).

Sanity check: H1a (A, C2-C0, primary) +0.134 [+0.096, +0.177]; H1b (C2-C0i) +0.002 [-0.038, +0.037].

## Definitions

- `query_sql` = `tool_calls_by_tool['query_sql']` (0 when absent); all tool calls = `tool_calls`; tokens = `tokens_in` / `tokens_out` as recorded; USD = `usd`; latency = `latency_s` (wall time of the agent loop); turns = `turns` (model responses that contained a tool call, `run.py`).
- Item 1 task set, per model: group A tasks with at least one run under each of C0, C0i and C2 for that model. Per task the mean over repetitions, then the mean over tasks (task-paired). Ratio = mean(C2)/mean(Cx) over the same tasks. 95% interval: dataset-cluster percentile bootstrap, 4000 resamples, seed 20261119, fresh generator per cell (the method of `scripts/eval_v2_explore/cost_vs_instruction.py`; that script draws all cells from one generator, so its intervals differ in the second decimal).
- Caps (run.py): turn cap 10 (pydantic-ai `request_limit` 11), tool-call cap 40, timeout 300 s. A run hit the turn cap if `error_kind == 'cap'` and the error mentions `request_limit`; tool cap if it mentions `tool_calls_limit`; timeout if `error_kind == 'timeout'`.
- Item 2 classes: the finding must be on the task's `column` (exact name) with `value` numerically equal to the task's `code`. The card lists the first 12 findings other than `unit_in_header`/`absent_in_resource` in manifest order (`_attention.suspect_values`); `visible` = within those, `truncated` = later, checked against the SKILL.md text. `build_failed` C2 runs are FMT (wrong). Accuracy = `success` (CA or CR). `naive_match` (`report._naive_match`) is True only for a wrong answered run whose answer equals the task's `naive` answer, i.e. the statistic computed with the code included as a value; share = True / all runs in the cell.
- Item 3 costs are run-level means (not task-paired) over all analysed runs in the cell.

## Item 1a. Effort on group A, task-paired means and ratios

Filter: group A, analysed tasks with runs under C0, C0i and C2 for the model. Unit: task. n below.

| model | n tasks (clusters) | metric | C0 | C0i | C2 | C2/C0i [95%] | C2/C0 [95%] |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | 283 (55) | query_sql | 1.74 | 2.84 | 1.53 | 0.54 [0.49, 0.59] | 0.88 [0.80, 0.97] |
| gpt-6-luna | 283 (55) | tool_calls | 2.74 | 3.84 | 5.42 | 1.41 [1.34, 1.49] | 1.97 [1.87, 2.08] |
| gpt-6-luna | 283 (55) | tokens_in | 3.6e+03 | 5.9e+03 | 2.58e+04 | 4.38 [3.97, 4.82] | 7.19 [6.59, 7.84] |
| gpt-6-luna | 283 (55) | tokens_out | 324 | 609 | 536 | 0.88 [0.82, 0.94] | 1.65 [1.50, 1.83] |
| gpt-6-luna | 283 (55) | usd | 6.985e-04 | 0.00102 | 0.0027 | 2.66 [2.31, 3.05] | 3.86 [3.36, 4.45] |
| gpt-6-luna | 283 (55) | latency_s | 9.17 | 13.5 | 14.3 | 1.06 [0.96, 1.14] | 1.55 [1.47, 1.64] |
| gpt-6-luna | 283 (55) | turns | 2.68 | 3.47 | 4.29 | 1.24 [1.19, 1.29] | 1.60 [1.53, 1.69] |
| gpt-6.1-sol | 283 (55) | query_sql | 1.49 | 2.39 | 1.08 | 0.45 [0.43, 0.48] | 0.73 [0.69, 0.77] |
| gpt-6.1-sol | 283 (55) | tool_calls | 2.49 | 3.39 | 5.16 | 1.52 [1.46, 1.58] | 2.07 [1.98, 2.17] |
| gpt-6.1-sol | 283 (55) | tokens_in | 3.33e+03 | 6.85e+03 | 2.4e+04 | 3.50 [2.95, 4.11] | 7.19 [6.55, 7.82] |
| gpt-6.1-sol | 283 (55) | tokens_out | 165 | 262 | 300 | 1.14 [1.08, 1.21] | 1.81 [1.72, 1.91] |
| gpt-6.1-sol | 283 (55) | usd | 0.0119 | 0.0189 | 0.0488 | 2.58 [2.15, 3.09] | 4.09 [3.57, 4.69] |
| gpt-6.1-sol | 283 (55) | latency_s | 9.51 | 12.4 | 14.4 | 1.16 [1.12, 1.21] | 1.51 [1.45, 1.58] |
| gpt-6.1-sol | 283 (55) | turns | 2.47 | 3.32 | 4.07 | 1.22 [1.19, 1.26] | 1.64 [1.59, 1.70] |
| claude-haiku-5.5 | 283 (55) | query_sql | 3.47 | 3.65 | 2 | 0.55 [0.51, 0.59] | 0.58 [0.53, 0.63] |
| claude-haiku-5.5 | 283 (55) | tool_calls | 4.47 | 4.65 | 2.14 | 0.46 [0.43, 0.49] | 0.48 [0.45, 0.51] |
| claude-haiku-5.5 | 283 (55) | tokens_in | 1.29e+04 | 1.45e+04 | 1.05e+04 | 0.72 [0.63, 0.83] | 0.81 [0.72, 0.91] |
| claude-haiku-5.5 | 283 (55) | tokens_out | 1.35e+03 | 1.4e+03 | 853 | 0.61 [0.56, 0.66] | 0.63 [0.58, 0.68] |
| claude-haiku-5.5 | 283 (55) | usd | 0.00196 | 0.00215 | 0.00147 | 0.68 [0.61, 0.77] | 0.75 [0.68, 0.83] |
| claude-haiku-5.5 | 283 (55) | latency_s | 8.67 | 8.93 | 5.44 | 0.61 [0.57, 0.65] | 0.63 [0.59, 0.67] |
| claude-haiku-5.5 | 283 (55) | turns | 3.16 | 3.13 | 1.54 | 0.49 [0.46, 0.53] | 0.49 [0.45, 0.52] |
| claude-sonnet-5.5 | 283 (55) | query_sql | 2.69 | 2.66 | 1.63 | 0.61 [0.57, 0.66] | 0.60 [0.55, 0.66] |
| claude-sonnet-5.5 | 283 (55) | tool_calls | 3.69 | 3.66 | 1.77 | 0.48 [0.45, 0.51] | 0.48 [0.45, 0.52] |
| claude-sonnet-5.5 | 283 (55) | tokens_in | 8.99e+03 | 8.9e+03 | 1.02e+04 | 1.15 [1.08, 1.22] | 1.14 [1.04, 1.24] |
| claude-sonnet-5.5 | 283 (55) | tokens_out | 740 | 723 | 581 | 0.80 [0.77, 0.84] | 0.79 [0.73, 0.84] |
| claude-sonnet-5.5 | 283 (55) | usd | 0.0254 | 0.025 | 0.0263 | 1.05 [1.00, 1.10] | 1.04 [0.96, 1.11] |
| claude-sonnet-5.5 | 283 (55) | latency_s | 7.91 | 7.67 | 5.86 | 0.76 [0.73, 0.80] | 0.74 [0.70, 0.78] |
| claude-sonnet-5.5 | 283 (55) | turns | 2.86 | 2.77 | 1.48 | 0.53 [0.50, 0.56] | 0.52 [0.48, 0.55] |
| deepseek-v4.1-flash | 283 (55) | query_sql | 4.64 | 5.46 | 3.27 | 0.60 [0.54, 0.66] | 0.70 [0.63, 0.79] |
| deepseek-v4.1-flash | 283 (55) | tool_calls | 5.64 | 6.46 | 3.96 | 0.61 [0.56, 0.67] | 0.70 [0.63, 0.78] |
| deepseek-v4.1-flash | 283 (55) | tokens_in | 1.25e+04 | 1.48e+04 | 1.58e+04 | 1.07 [0.87, 1.32] | 1.27 [1.06, 1.49] |
| deepseek-v4.1-flash | 283 (55) | tokens_out | 1.66e+03 | 1.78e+03 | 1.35e+03 | 0.76 [0.63, 0.92] | 0.81 [0.65, 1.02] |
| deepseek-v4.1-flash | 283 (55) | usd | 0.00326 | 0.00352 | 0.00345 | 0.98 [0.84, 1.15] | 1.06 [0.90, 1.24] |
| deepseek-v4.1-flash | 283 (55) | latency_s | 11.5 | 13.3 | 9.24 | 0.69 [0.59, 0.84] | 0.80 [0.67, 0.97] |
| deepseek-v4.1-flash | 283 (55) | turns | 4.09 | 4.08 | 2.48 | 0.61 [0.55, 0.66] | 0.61 [0.55, 0.67] |

C2/C0 on every group A task with C0 and C2 runs (a check that the three-condition task set drops nothing; n tasks equals 1a when every task has all three):

| model | n tasks (clusters) | query_sql C0 | C2 | C2/C0 [95%] | tool_calls C2/C0 | usd C2/C0 |
|---|---|---|---|---|---|---|
| gpt-6-luna | 283 (55) | 1.74 | 1.53 | 0.88 [0.80, 0.97] | 1.97 [1.87, 2.08] | 3.86 [3.36, 4.45] |
| gpt-6.1-sol | 283 (55) | 1.49 | 1.08 | 0.73 [0.69, 0.77] | 2.07 [1.98, 2.17] | 4.09 [3.57, 4.69] |
| claude-haiku-5.5 | 283 (55) | 3.47 | 2 | 0.58 [0.53, 0.63] | 0.48 [0.45, 0.51] | 0.75 [0.68, 0.83] |
| claude-sonnet-5.5 | 283 (55) | 2.69 | 1.63 | 0.60 [0.55, 0.66] | 0.48 [0.45, 0.52] | 1.04 [0.96, 1.11] |
| deepseek-v4.1-flash | 283 (55) | 4.64 | 3.27 | 0.70 [0.63, 0.79] | 0.70 [0.63, 0.78] | 1.06 [0.90, 1.24] |

SQL-query ratio range over the five models: C2/C0i 0.45-0.61; C2/C0 0.58-0.88.

## Item 1b. Calls per run by tool

Filter: same task set as 1a. Unit: run. Share = non-`query_sql` calls / all calls.

| model | condition | n runs | search_datasets | describe_dataset | list_tables | query_sql | get_provenance | retrieve | all | share not query_sql |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-6-luna | C0 | 566 | 0.00 | 0.00 | 1.00 | 1.74 | 0.00 | 0.00 | 2.74 | 0.365 |
| gpt-6-luna | C0i | 566 | 0.00 | 0.00 | 1.00 | 2.84 | 0.00 | 0.00 | 3.84 | 0.26 |
| gpt-6-luna | C2 | 566 | 0.96 | 1.00 | 0.00 | 1.53 | 1.92 | 0.00 | 5.42 | 0.717 |
| gpt-6.1-sol | C0 | 283 | 0.00 | 0.00 | 1.00 | 1.49 | 0.00 | 0.00 | 2.49 | 0.402 |
| gpt-6.1-sol | C0i | 283 | 0.00 | 0.00 | 1.00 | 2.39 | 0.00 | 0.00 | 3.39 | 0.295 |
| gpt-6.1-sol | C2 | 283 | 1.00 | 1.00 | 0.00 | 1.08 | 2.07 | 0.00 | 5.16 | 0.79 |
| claude-haiku-5.5 | C0 | 566 | 0.00 | 0.00 | 1.00 | 3.47 | 0.00 | 0.00 | 4.47 | 0.224 |
| claude-haiku-5.5 | C0i | 566 | 0.00 | 0.00 | 1.00 | 3.65 | 0.00 | 0.00 | 4.65 | 0.215 |
| claude-haiku-5.5 | C2 | 566 | 0.00 | 0.06 | 0.00 | 2.00 | 0.08 | 0.00 | 2.14 | 0.0651 |
| claude-sonnet-5.5 | C0 | 283 | 0.00 | 0.00 | 1.00 | 2.69 | 0.00 | 0.00 | 3.69 | 0.271 |
| claude-sonnet-5.5 | C0i | 283 | 0.00 | 0.00 | 1.00 | 2.66 | 0.00 | 0.00 | 3.66 | 0.273 |
| claude-sonnet-5.5 | C2 | 283 | 0.00 | 0.09 | 0.00 | 1.63 | 0.06 | 0.00 | 1.77 | 0.0837 |
| deepseek-v4.1-flash | C0 | 283 | 0.00 | 0.00 | 1.00 | 4.64 | 0.00 | 0.00 | 5.64 | 0.177 |
| deepseek-v4.1-flash | C0i | 283 | 0.00 | 0.00 | 1.00 | 5.46 | 0.00 | 0.00 | 6.46 | 0.155 |
| deepseek-v4.1-flash | C2 | 283 | 0.03 | 0.37 | 0.00 | 3.27 | 0.25 | 0.04 | 3.96 | 0.174 |

## Item 1c. Turns and caps

Filter: same task set as 1a. Unit: run.

| model | condition | n runs | turns mean | turns max | turn cap | tool cap | turn/tool cap (post-loop check) | timeout | share capped |
|---|---|---|---|---|---|---|---|---|---|
| gpt-6-luna | C0 | 566 | 2.68 | 6 | 0 | 0 | 0 | 0 | 0.0000 |
| gpt-6-luna | C0i | 566 | 3.47 | 9 | 0 | 0 | 0 | 1 | 0.0018 |
| gpt-6-luna | C2 | 566 | 4.29 | 10 | 0 | 0 | 0 | 0 | 0.0000 |
| gpt-6.1-sol | C0 | 283 | 2.47 | 5 | 0 | 0 | 0 | 0 | 0.0000 |
| gpt-6.1-sol | C0i | 283 | 3.32 | 7 | 0 | 0 | 0 | 0 | 0.0000 |
| gpt-6.1-sol | C2 | 283 | 4.07 | 6 | 0 | 0 | 0 | 0 | 0.0000 |
| claude-haiku-5.5 | C0 | 566 | 3.16 | 11 | 1 | 0 | 0 | 0 | 0.0018 |
| claude-haiku-5.5 | C0i | 566 | 3.13 | 10 | 0 | 0 | 0 | 0 | 0.0000 |
| claude-haiku-5.5 | C2 | 566 | 1.54 | 8 | 0 | 0 | 0 | 0 | 0.0000 |
| claude-sonnet-5.5 | C0 | 283 | 2.86 | 7 | 0 | 0 | 0 | 0 | 0.0000 |
| claude-sonnet-5.5 | C0i | 283 | 2.77 | 7 | 0 | 0 | 0 | 0 | 0.0000 |
| claude-sonnet-5.5 | C2 | 283 | 1.48 | 5 | 0 | 0 | 0 | 0 | 0.0000 |
| deepseek-v4.1-flash | C0 | 283 | 4.09 | 11 | 6 | 0 | 0 | 0 | 0.0212 |
| deepseek-v4.1-flash | C0i | 283 | 4.08 | 11 | 6 | 0 | 0 | 1 | 0.0247 |
| deepseek-v4.1-flash | C2 | 283 | 2.48 | 11 | 1 | 0 | 0 | 0 | 0.0035 |

## Item 2. B2: what the C2 card showed about the documented code

Filter: B2 analysed tasks (leak audit), n = 25. Accuracy columns: mean `success` over the model's runs (n runs per cell in the JSON, 2 per task and condition).

| task | dataset | code | column | class | detail | luna C0 | C0i | C2 | haiku C0 | C0i | C2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| b2a-10888387-ngc2516-hr-diagram-to-zenodo-surface-modulation-period-err-median | zenodo-10888387 | 9999 | `surface_modulation_period_err` | build_failed | no adp_build_id on the C2 runs | 0.5 | 1 | 0 | 1 | 1 | 0 |
| b2a-10888387-ngc2516-hr-diagram-to-zenodo-surface-modulation-period-median | zenodo-10888387 | 9999 | `surface_modulation_period` | build_failed | no adp_build_id on the C2 runs | 0.5 | 1 | 0 | 1 | 1 | 0 |
| b2a-13376582-original-cats-dtds-pblh-daytim-cbh-count | zenodo-13376582 | -999 | `cbh` | visible | finding #1 of 2 card-eligible findings | 0 | 1 | 0 | 0.5 | 1 | 1 |
| b2a-17611463-tour-dat-lgt-biogeo-docpoc-2-1-cond-mean | zenodo-17611463 | -9999 | `cond` | undetected | 0 findings; none on `cond` with value -9999 | 1 | 1 | 1 | 1 | 1 | 1 |
| b2a-17611463-tour-dat-lgt-biogeo-docpoc-2-1-doc-mean | zenodo-17611463 | -9999 | `doc` | undetected | 0 findings; none on `doc` with value -9999 | 1 | 1 | 1 | 1 | 1 | 1 |
| b2a-19254672-vaisala-data-t4-mean | zenodo-19254672 | -9999 | `T4` | undetected | 1 findings; none on `T4` with value -9999 (same code flagged on ['T5']) | 0 | 1 | 0 | 1 | 1 | 1 |
| b2a-19593830-rpskm-mainsurvey-all-tsipo-07-03-extreme | zenodo-19593830 | -99 | `TSiPo_07_03` | truncated | finding #101 of 224 card-eligible findings | 0 | 0 | 0 | 0 | 1 | 1 |
| b2a-20411973-rpskm-pilot-all-csams-07-mean | zenodo-20411973 | -99 | `CSAMS_07` | truncated | finding #200 of 212 card-eligible findings | 0 | 1 | 0 | 1 | 1 | 1 |
| b2a-20411973-rpskm-pilot-all-tsipo-05-01-extreme | zenodo-20411973 | -99 | `TSiPo_05_01` | truncated | finding #69 of 212 card-eligible findings | 0 | 0 | 0 | 0 | 1 | 0.5 |
| b2a-20714352-data-age-mean | zenodo-20714352 | 9999 | `age` | undetected | 8 findings; none on `age` with value 9999 (same code flagged on ['children_num', 'duration_present_work', 'IWAS3']) | 0 | 1 | 0 | 1 | 1 | 1 |
| b2a-20714352-data-iwas15-count | zenodo-20714352 | 9999 | `IWAS15` | visible | finding #6 of 8 card-eligible findings | 0 | 1 | 0 | 1 | 1 | 1 |
| b2a-22688414-temperature-bl-01-2022-2026-temperature-median | zenodo-22688414 | -999 | `Temperature` | visible | finding #1 of 1 card-eligible findings | 0 | 1 | 0.5 | 1 | 1 | 1 |
| b2a-24108720-tornado-soil-moisture-percenti-rk-50-extreme | zenodo-24108720 | -9999 | `RK_50` | undetected | 0 findings; none on `RK_50` with value -9999 | 0 | 0.5 | 0 | 0.5 | 1 | 1 |
| b2a-6456192-hive-brood-and-fob-june-2019-j-brood-grouped_mean | zenodo-6456192 | -999 | `brood` | undetected | 1 findings; none on `brood` with value -999 (same code flagged on ['FOB']) | 0 | 1 | 0 | 0 | 1 | 1 |
| b2a-7197810-and-b3-21and-mean | zenodo-7197810 | 99 | `B3_21and` | truncated | finding #56 of 56 card-eligible findings | 0 | 1 | 0.5 | 0.5 | 1 | 1 |
| b2a-7198012-cat-b6-6-extreme | zenodo-7198012 | 99 | `B6_6` | truncated | finding #47 of 61 card-eligible findings | 0 | 0 | 0 | 0 | 1 | 1 |
| b2a-7198012-esp-b3-10-extreme | zenodo-7198012 | 99 | `B3_10` | undetected | 53 findings; none on `B3_10` with value 99 (same code flagged on ['B1_4', 'B1_5', 'B1_6']) | 0 | 0 | 0 | 0 | 1 | 1 |
| b2a-8377634-dryad-morphometrics-data-haniw-1-extreme | zenodo-8377634 | 999 | `1` | visible | finding #3 of 3 card-eligible findings | 0 | 0.5 | 0 | 0 | 1 | 1 |
| b2b-I005-extreme | zenodo-15751464 | 999 | `integ_upsec` | visible | finding #3 of 4 card-eligible findings | 0 | 1 | 0 | 0.5 | 1 | 1 |
| b2b-I026-count | zenodo-4671187 | -999 | `M7a` | truncated | finding #25 of 34 card-eligible findings | 0 | 1 | 0 | 1 | 1 | 1 |
| b2b-I028-count | zenodo-15751464 | 999 | `sh_edu_def` | visible | finding #4 of 4 card-eligible findings | 0 | 1 | 0 | 0 | 1 | 1 |
| b2b-I032-count | zenodo-4671187 | -999 | `PMS3` | truncated | finding #29 of 34 card-eligible findings | 0 | 1 | 0 | 1 | 1 | 1 |
| b2b-I044-grouped_mean | zenodo-15751464 | 999 | `integ_lowsec` | visible | finding #2 of 4 card-eligible findings | 0 | 1 | 1 | 0.5 | 1 | 1 |
| b2b-I047-count | zenodo-13710305 | 99 | `max_age_kid` | visible | finding #2 of 2 card-eligible findings | 0 | 0.5 | 0 | 0 | 0 | 0 |
| b2b-I049-grouped_mean | zenodo-8116913 | 0 | `Intensity` | undetected | 0 findings; none on `Intensity` with value 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Aggregate by class. Per model: run-level accuracy (n runs); pooled: task-level mean over the two primary models, then over tasks.

| class | n tasks | condition | luna acc (n) | haiku acc (n) | pooled acc | luna naive share | haiku naive share |
|---|---|---|---|---|---|---|---|
| visible | 8 | C0 | 0 (16) | 0.438 (16) | 0.219 | 1 | 0.562 |
| visible | 8 | C0i | 0.875 (16) | 0.875 (16) | 0.875 | 0.125 | 0.125 |
| visible | 8 | C1 | 0 (16) | 0.312 (16) | 0.156 | 1 | 0.688 |
| visible | 8 | C2 | 0.188 (16) | 0.875 (16) | 0.531 | 0.812 | 0.125 |
| truncated | 7 | C0 | 0 (14) | 0.5 (14) | 0.25 | 1 | 0.5 |
| truncated | 7 | C0i | 0.571 (14) | 1 (14) | 0.786 | 0.429 | 0 |
| truncated | 7 | C1 | 0 (14) | 0.429 (14) | 0.214 | 1 | 0.571 |
| truncated | 7 | C2 | 0.0714 (14) | 0.929 (14) | 0.5 | 0.929 | 0.0714 |
| undetected | 8 | C0 | 0.25 (16) | 0.562 (16) | 0.406 | 0.75 | 0.438 |
| undetected | 8 | C0i | 0.688 (16) | 0.875 (16) | 0.781 | 0.312 | 0.125 |
| undetected | 8 | C1 | 0.25 (16) | 0.75 (16) | 0.5 | 0.75 | 0.25 |
| undetected | 8 | C2 | 0.25 (16) | 0.875 (16) | 0.562 | 0.75 | 0.125 |
| build_failed | 2 | C0 | 0.5 (4) | 1 (4) | 0.75 | 0.5 | 0 |
| build_failed | 2 | C0i | 1 (4) | 1 (4) | 1 | 0 | 0 |
| build_failed | 2 | C1 | 0.75 (4) | 0.75 (4) | 0.75 | 0.25 | 0.25 |
| build_failed | 2 | C2 | 0 (4) | 0 (4) | 0 | 0 | 0 |
| unclear | 0 | - | - | - | - | - | - |

## Item 3a. Absolute cost per model and condition

Filter: B1 arm, conditions C0/C0i/C1/C2; scope A = group A, B1_all = groups A, S, O, U. Unit: run.

| scope | model | condition | n runs | USD/run | tokens_in/run | latency s/run | USD total |
|---|---|---|---|---|---|---|---|
| A | gpt-6-luna | C0 | 566 | 0.00070 | 3596 | 9.17 | 0.395 |
| A | gpt-6-luna | C0i | 566 | 0.00102 | 5903 | 13.46 | 0.575 |
| A | gpt-6-luna | C1 | 566 | 0.00128 | 13434 | 6.72 | 0.723 |
| A | gpt-6-luna | C2 | 566 | 0.00270 | 25846 | 14.26 | 1.527 |
| A | gpt-6.1-sol | C0 | 283 | 0.01192 | 3334 | 9.51 | 3.373 |
| A | gpt-6.1-sol | C0i | 283 | 0.01891 | 6846 | 12.38 | 5.352 |
| A | gpt-6.1-sol | C2 | 283 | 0.04878 | 23976 | 14.37 | 13.806 |
| A | claude-haiku-5.5 | C0 | 566 | 0.00196 | 12890 | 8.67 | 1.111 |
| A | claude-haiku-5.5 | C0i | 566 | 0.00215 | 14497 | 8.93 | 1.218 |
| A | claude-haiku-5.5 | C1 | 566 | 0.00274 | 21593 | 7.32 | 1.553 |
| A | claude-haiku-5.5 | C2 | 566 | 0.00147 | 10468 | 5.44 | 0.834 |
| A | claude-sonnet-5.5 | C0 | 283 | 0.02538 | 8991 | 7.91 | 7.183 |
| A | claude-sonnet-5.5 | C0i | 283 | 0.02503 | 8903 | 7.67 | 7.084 |
| A | claude-sonnet-5.5 | C2 | 283 | 0.02629 | 10241 | 5.86 | 7.441 |
| A | deepseek-v4.1-flash | C0 | 283 | 0.00326 | 12501 | 11.49 | 0.923 |
| A | deepseek-v4.1-flash | C0i | 283 | 0.00352 | 14753 | 13.32 | 0.997 |
| A | deepseek-v4.1-flash | C1 | 283 | 0.00487 | 22976 | 9.63 | 1.379 |
| A | deepseek-v4.1-flash | C2 | 283 | 0.00345 | 15826 | 9.24 | 0.977 |
| B1_all | gpt-6-luna | C0 | 1172 | 0.00062 | 3062 | 8.58 | 0.728 |
| B1_all | gpt-6-luna | C0i | 1172 | 0.00097 | 5324 | 12.89 | 1.135 |
| B1_all | gpt-6-luna | C1 | 1172 | 0.00099 | 10086 | 6.25 | 1.162 |
| B1_all | gpt-6-luna | C2 | 1172 | 0.00267 | 25602 | 14.28 | 3.125 |
| B1_all | gpt-6.1-sol | C0 | 283 | 0.01192 | 3334 | 9.51 | 3.373 |
| B1_all | gpt-6.1-sol | C0i | 283 | 0.01891 | 6846 | 12.38 | 5.352 |
| B1_all | gpt-6.1-sol | C2 | 283 | 0.04878 | 23976 | 14.37 | 13.806 |
| B1_all | claude-haiku-5.5 | C0 | 1172 | 0.00173 | 11203 | 8.06 | 2.025 |
| B1_all | claude-haiku-5.5 | C0i | 1172 | 0.00193 | 12683 | 8.64 | 2.266 |
| B1_all | claude-haiku-5.5 | C1 | 1172 | 0.00221 | 16747 | 6.85 | 2.595 |
| B1_all | claude-haiku-5.5 | C2 | 1172 | 0.00166 | 11782 | 6.13 | 1.950 |
| B1_all | claude-sonnet-5.5 | C0 | 283 | 0.02538 | 8991 | 7.91 | 7.183 |
| B1_all | claude-sonnet-5.5 | C0i | 283 | 0.02503 | 8903 | 7.67 | 7.084 |
| B1_all | claude-sonnet-5.5 | C2 | 283 | 0.02629 | 10241 | 5.86 | 7.441 |
| B1_all | deepseek-v4.1-flash | C0 | 586 | 0.00287 | 10746 | 10.52 | 1.683 |
| B1_all | deepseek-v4.1-flash | C0i | 586 | 0.00344 | 13381 | 14.23 | 2.017 |
| B1_all | deepseek-v4.1-flash | C1 | 586 | 0.00404 | 17594 | 9.48 | 2.366 |
| B1_all | deepseek-v4.1-flash | C2 | 586 | 0.00372 | 16760 | 10.32 | 2.180 |

Total USD from run records vs `data/eval-v2/spend.json` (`runs` entries summed per model; v3-* entries belong to a later experiment). analysed = the 19,362 analysed rows; v2 records = every record in `runs/v2-*.jsonl` including leak-excluded tasks and superseded infra retries; pilot/smoke = the other run files.

| model | n analysed | analysed USD | v2 records USD | pilot/smoke USD | spend.json runs USD (excl. v3) | spend.json n (excl. v3) | spend.json incl. v3 |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | 6860 | 8.59 | 10.06 | 0.42 | 10.48 | 8671 | 10.69 |
| gpt-6.1-sol | 1649 | 47.59 | 47.59 | 3.05 | 50.64 | 1781 | 50.64 |
| claude-haiku-5.5 | 6860 | 13.19 | 15.86 | 0.67 | 16.53 | 8659 | 16.77 |
| claude-sonnet-5.5 | 1649 | 43.99 | 43.99 | 3.91 | 47.9 | 1808 | 47.9 |
| deepseek-v4.1-flash | 2344 | 8.25 | 10.19 | 0.92 | 11.11 | 3084 | 11.11 |
| ALL | 19362 | 121.60 | 127.68 | 8.98 | 136.7 | 24003 | 137.1 |

spend.json provider totals (include all harness spend, e.g. oracle/grading and v3): {'openai': 61.445335, 'openrouter': 76.131088}; notes: ['2026-11-13 oracle generation added by hand: openai ~0.12, openrouter ~0.35 (B1 agent token-based estimate)']

## Item 3b. Build side

Build time was recorded by the build audit (`scripts/eval_v2/build_adps.py`, field `s` = wall seconds of `ensure_adp`) in `data/eval-v2/<arm>/tasks.adp_build.jsonl`, one row per task, including the leak-excluded tasks. Tasks with identical file contents share a workspace, so a later task reuses the build and records ~0 s; the per-build column takes the max over its tasks. `events.jsonl` in the workspaces holds only disclosure and plan events (no build duration). Manifests carry `provenance.plan_origin.created_at` and `provenance.built_at`; their difference is reported as a second, manifest-only measure.

| arm | task rows | built ok | median s/task | total s | max s | distinct builds | median s/build |
|---|---|---|---|---|---|---|---|
| b1 | 710 | 710 | 0.33 | 561.2 | 8.93 | 613 | 0.53 |
| b2 | 45 | 43 | 0.20 | 26.5 | 2.75 | 28 | 0.365 |
| b3 | 400 | 399 | 0.00 | 0.1 | 0.11 | 341 | 0 |

Builds referenced by C2/C3 runs: 872; planners {'generic': 872}; `plan_origin.model` non-null in 0 (no LLM planner). built_at - plan created_at: median 0.0929 s, max 35.5 s (n 872). Workspace events: {'disclose|planner=None|sink=rules': 2777, 'disclose|planner=None|sink=generic': 2777, 'plan_new|planner=generic|sink=None': 2663, 'plan_hit|planner=None|sink=None': 114}.

Census (`data/census-holdout/results.jsonl`, field `seconds`; `summary.json` has no timing field, its keys per unit are units, outcomes, arl, any_suspect, header_units, kinds, errors):

| unit | units | with seconds | median s | total s | max s |
|---|---|---|---|---|---|
| file | 245 | 232 | 0.09 | 4189.01 | 1.57e+03 |
| record | 7 | 7 | 0.11 | 1.17 | 0.36 |

## Item 3c. Per-question USD difference (break-even arithmetic, not a claim)

Filter and unit as item 1a (task-paired means on group A). The build costs $0 in API fees (rule-only, no LLM) and the build seconds above; a positive difference is extra USD per question under C2.

| model | primary | n tasks | USD/question C0i | C2 | C2 - C0i | C2 - C0 | latency C2 - C0i (s) |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | True | 283 | 0.001016 | 0.002698 | +0.001683 | +0.002000 | +0.80 |
| gpt-6.1-sol | False | 283 | 0.018913 | 0.048783 | +0.029870 | +0.036864 | +1.99 |
| claude-haiku-5.5 | True | 283 | 0.002152 | 0.001473 | -0.000678 | -0.000489 | -3.49 |
| claude-sonnet-5.5 | False | 283 | 0.025032 | 0.026295 | +0.001262 | +0.000912 | -1.81 |
| deepseek-v4.1-flash | False | 283 | 0.003523 | 0.003451 | -0.000072 | +0.000190 | -4.08 |
