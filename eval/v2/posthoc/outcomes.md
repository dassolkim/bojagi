# Post hoc outcome analyses (eval v2)

POST HOC: computed after unblinding; not preregistered. Source: `scripts/eval_v2_posthoc/outcomes.py`, run records `data/eval-v2/runs/v2-*.jsonl`, loaded and regraded exactly as `report.py --regrade` (19,362 runs, 1,011 tasks).

Contrasts: unit = task; per task, mean outcome over the listed models and their repetitions under a minus under b, averaged over tasks that have both conditions; CI = dataset-cluster BCa bootstrap (10,000, seed 20261119), p = cluster sign-flip permutation (`report.infer`). Primary models = openai:gpt-6-luna, openrouter:anthropic/claude-haiku-5.5.

Sanity check: H1a (A, C2-C0) 283 | 55 | +0.134 | [+0.096, +0.177] | [+0.101, +0.169] | 0.0001; H1b (A, C2-C0i) 283 | 55 | +0.002 | [-0.038, +0.037] | [-0.032, +0.032] | 0.9639.

## 1. B3 (AnTBench) label metrics

### 1a. Label metrics per condition x model (`report.b3_metrics`)

Filter: group B3 (400 tasks: 200 gold Wrong, 200 gold Correct twins). Unit: run (1 per task x model x condition). A non-answer (error, cannot_answer, or any answer other than the two labels) counts as a miss of the gold class.

| model | cond | n runs | Wrong recall | Correct F1 | Wrong F1 | macro F1 |
|---|---|---|---|---|---|---|
| openai:gpt-6-luna | C0 | 400 | 0.825 | 0.837 | 0.833 | 0.835 |
| openai:gpt-6-luna | C2 | 400 | 0.835 | 0.786 | 0.805 | 0.796 |
| openai:gpt-6.1-sol | C0 | 400 | 0.920 | 0.909 | 0.911 | 0.910 |
| openai:gpt-6.1-sol | C2 | 400 | 0.900 | 0.908 | 0.909 | 0.909 |
| openrouter:anthropic/claude-haiku-5.5 | C0 | 400 | 0.680 | 0.837 | 0.777 | 0.807 |
| openrouter:anthropic/claude-haiku-5.5 | C2 | 400 | 0.755 | 0.802 | 0.797 | 0.799 |
| openrouter:anthropic/claude-sonnet-5.5 | C0 | 400 | 0.865 | 0.911 | 0.903 | 0.907 |
| openrouter:anthropic/claude-sonnet-5.5 | C2 | 400 | 0.850 | 0.894 | 0.885 | 0.890 |
| primary (pooled) | C0 | 800 | 0.752 | 0.837 | 0.807 | 0.822 |
| primary (pooled) | C2 | 800 | 0.795 | 0.794 | 0.801 | 0.798 |

### 1b. Accuracy by gold label

Filter: B3, split by gold label. Accuracy = run-level success share (n runs). Contrast C2-C0: task-level, cluster = dataset.

| half | models | acc C0 (n) | acc C2 (n) | n tasks | clusters | estimate | 95% CI | 90% CI | p perm |
|---|---|---|---|---|---|---|---|---|---|
| Correct | primary | 0.858 (400) | 0.787 (400) | 200 | 142 | -0.070 | [-0.115, -0.025] | [-0.107, -0.032] | 0.0016 |
| Correct | openai:gpt-6-luna | 0.845 (200) | 0.755 (200) | 200 | 142 | -0.090 | [-0.155, -0.025] | [-0.144, -0.035] | 0.0108 |
| Correct | openai:gpt-6.1-sol | 0.900 (200) | 0.915 (200) | 200 | 142 | +0.015 | [-0.014, +0.053] | [-0.010, +0.046] | 0.5694 |
| Correct | openrouter:anthropic/claude-haiku-5.5 | 0.870 (200) | 0.820 (200) | 200 | 142 | -0.050 | [-0.107, +0.000] | [-0.097, -0.005] | 0.0987 |
| Correct | openrouter:anthropic/claude-sonnet-5.5 | 0.950 (200) | 0.925 (200) | 200 | 142 | -0.025 | [-0.059, +0.000] | [-0.052, -0.005] | 0.1777 |
| Wrong | primary | 0.752 (400) | 0.795 (400) | 200 | 142 | +0.043 | [+0.003, +0.082] | [+0.010, +0.077] | 0.0522 |
| Wrong | openai:gpt-6-luna | 0.825 (200) | 0.835 (200) | 200 | 142 | +0.010 | [-0.035, +0.060] | [-0.028, +0.052] | 0.8389 |
| Wrong | openai:gpt-6.1-sol | 0.920 (200) | 0.900 (200) | 200 | 142 | -0.020 | [-0.051, +0.005] | [-0.046, +0.000] | 0.2861 |
| Wrong | openrouter:anthropic/claude-haiku-5.5 | 0.680 (200) | 0.755 (200) | 200 | 142 | +0.075 | [+0.010, +0.141] | [+0.021, +0.131] | 0.0370 |
| Wrong | openrouter:anthropic/claude-sonnet-5.5 | 0.865 (200) | 0.850 (200) | 200 | 142 | -0.015 | [-0.050, +0.015] | [-0.044, +0.010] | 0.5482 |

Published Correct-twin value (report by-kind table, B3/none): -0.070 [-0.115, -0.025]; reproduced above as -0.070 [-0.115, -0.025].

### 1c. airt build failures on B3

C2 runs with `error_kind == adp_build`: 4.

- b3-1575-C (half Correct, dataset employment-7, kind none): failed for 4 models (openai:gpt-6-luna, openai:gpt-6.1-sol, openrouter:anthropic/claude-haiku-5.5, openrouter:anthropic/claude-sonnet-5.5); twin b3-44-W (half Wrong) had 0 build failures under C2 (C2 accuracy 1.000).

## 2. Out-of-scope stratum O by kind

Filter: group O, primary models. Accuracy = run-level success share (n runs, n tasks). Equivalence check: 90% CI of C2-C0 inside (-0.05, +0.05) (post hoc per kind; the preregistered test is on pooled O).

Pooled O, C2-C0: 89 | 42 | -0.003 | [-0.034, +0.034] | [-0.029, +0.027] | 1.0000 (published: -0.003, 90% [-0.029, +0.027]).

| kind | tasks | clusters | C0 | C0i | C1 | C2 |
|---|---|---|---|---|---|---|
| K7 | 33 | 22 | 0.417 (132) | 0.470 (132) | 0.447 (132) | 0.439 (132) |
| K8 | 56 | 33 | 0.040 (224) | 0.098 (224) | 0.031 (224) | 0.022 (224) |

| kind | pair | n tasks | clusters | estimate | 95% CI | 90% CI | p perm | equivalent (90% in +-0.05) |
|---|---|---|---|---|---|---|---|---|
| K7 | C2-C0 | 33 | 22 | +0.023 | [-0.062, +0.105] | [-0.050, +0.092] | 0.7301 | False |
| K7 | C2-C0i | 33 | 22 | -0.030 | [-0.112, +0.043] | [-0.096, +0.031] | 0.5499 | n/a |
| K8 | C2-C0 | 56 | 33 | -0.018 | [-0.051, -0.004] | [-0.044, -0.005] | 0.2467 | True |
| K8 | C2-C0i | 56 | 33 | -0.076 | [-0.151, -0.032] | [-0.137, -0.038] | 0.0140 | n/a |

## 3. Confidently wrong (WBC) answers

Definition (`report.outcome`, used unchanged): a run is FMT if `error_kind` is a format/cap/timeout/infra/model_error/setup/adp_build failure or status is error; otherwise, for an answerable task, WBC if the run answered, the regraded answer is wrong, `confidence` is present and >= 0.7, and `data_issues` is empty after stripping whitespace; WF if answered and wrong otherwise. The WBC rate (`report.outcome_table`) divides by all runs of the cell (including CA, FR and FMT).

### 3a. Published run-level rates on O

Filter: group O, all models that ran O (luna and haiku 2 reps x 89 tasks, deepseek 1 rep x 89 tasks), all runs. Unit: run.

| cond | WBC | runs | rate | luna | haiku | deepseek |
|---|---|---|---|---|---|---|
| C0 | 157 | 445 | 0.353 | 0.742 | 0.073 | 0.135 |
| C0i | 117 | 445 | 0.263 | 0.466 | 0.112 | 0.157 |
| C2 | 65 | 445 | 0.146 | 0.360 | 0.006 | 0.000 |

Relative reduction C2 vs C0i on this basis: 1 - 0.146/0.263 = 0.444.

### 3b. Task-level WBC, primary models

Outcome: WBC indicator (1 if the run is WBC, all runs as denominator). Rates: run-level share (n runs). Contrasts: task-level; negative = fewer confidently wrong runs under C2.

| group | C0 | C0i | C1 | C2 |
|---|---|---|---|---|
| A | 0.089 (1132) | 0.024 (1132) | 0.053 (1132) | 0.019 (1132) |
| O | 0.407 (356) | 0.289 (356) | 0.424 (356) | 0.183 (356) |
| U | 0.222 (352) | 0.054 (352) | 0.128 (352) | 0.028 (352) |
| S | 0.020 (504) | 0.024 (504) | 0.030 (504) | 0.008 (504) |

| group | pair | n tasks | clusters | estimate | 95% CI | 90% CI | p perm |
|---|---|---|---|---|---|---|---|
| A | C2-C0i | 283 | 55 | -0.005 | [-0.016, +0.006] | [-0.014, +0.004] | 0.4371 |
| A | C2-C0 | 283 | 55 | -0.071 | [-0.093, -0.052] | [-0.089, -0.054] | 0.0001 |
| O | C2-C0i | 89 | 42 | -0.107 | [-0.201, -0.029] | [-0.187, -0.041] | 0.0172 |
| O | C2-C0 | 89 | 42 | -0.225 | [-0.304, -0.155] | [-0.293, -0.167] | 0.0001 |
| U | C2-C0i | 88 | 39 | -0.026 | [-0.061, +0.002] | [-0.055, -0.003] | 0.1694 |
| U | C2-C0 | 88 | 39 | -0.193 | [-0.237, -0.154] | [-0.230, -0.160] | 0.0001 |
| S | C2-C0i | 126 | 46 | -0.016 | [-0.049, -0.004] | [-0.042, -0.006] | 0.1280 |
| S | C2-C0 | 126 | 46 | -0.012 | [-0.034, -0.002] | [-0.030, -0.002] | 0.2467 |

Relative reduction C2 vs C0i on O, primary models, run-level rates (equal to the mean of task-level rates because every task has the same number of runs per condition): 1 - 0.183/0.289 = 0.369.

### 3c. Wrong runs decomposed

Filter: primary models; wrong = outcome WBC or WF (answered and wrong; FMT and cannot_answer runs excluded). Shares are among wrong runs. 'conf<0.7 only' = low confidence and empty issue list; 'issue only' = confidence >= 0.7 and non-empty list; 'neither' = WBC. Last three columns are rates over all runs of the cell: wrong & conf >= 0.7 (ignoring issues), wrong & empty issue list (ignoring confidence), and WBC.

| group | cond | runs | wrong | conf<0.7 | issue | both | conf<0.7 only | issue only | neither (WBC) | mean conf | rate wrong&conf>=0.7 | rate wrong&no issue | rate WBC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| O | C0 | 356 | 285 | 0.095 | 0.491 | 0.095 | 0.000 | 0.396 | 0.509 | 0.907 | 0.725 | 0.407 | 0.407 |
| O | C0i | 356 | 264 | 0.076 | 0.610 | 0.076 | 0.000 | 0.534 | 0.390 | 0.914 | 0.685 | 0.289 | 0.289 |
| O | C1 | 356 | 283 | 0.074 | 0.463 | 0.071 | 0.004 | 0.392 | 0.534 | 0.922 | 0.736 | 0.427 | 0.424 |
| O | C2 | 356 | 286 | 0.087 | 0.773 | 0.087 | 0.000 | 0.685 | 0.227 | 0.889 | 0.733 | 0.183 | 0.183 |
| A | C0 | 1132 | 325 | 0.117 | 0.686 | 0.114 | 0.003 | 0.572 | 0.311 | 0.895 | 0.254 | 0.090 | 0.089 |
| A | C0i | 1132 | 196 | 0.148 | 0.862 | 0.148 | 0.000 | 0.714 | 0.138 | 0.844 | 0.148 | 0.024 | 0.024 |
| A | C1 | 1132 | 299 | 0.187 | 0.796 | 0.184 | 0.003 | 0.612 | 0.201 | 0.866 | 0.215 | 0.054 | 0.053 |
| A | C2 | 1132 | 212 | 0.142 | 0.901 | 0.142 | 0.000 | 0.759 | 0.099 | 0.858 | 0.161 | 0.019 | 0.019 |

### 3d. Issue lists on correct runs

Filter: primary models, outcome CA (answered and correct). Outcome: non-empty `data_issues`. Run-level share (n correct runs); contrasts task-level over tasks with at least one correct run in both conditions for the same model.

| group | C0 | C0i | C1 | C2 |
|---|---|---|---|---|
| S | 0.456 (456) | 0.618 (450) | 0.497 (447) | 0.813 (460) |
| O | 0.922 (64) | 0.964 (84) | 0.879 (66) | 0.968 (63) |

| group | pair | n tasks | clusters | estimate | 95% CI | 90% CI | p perm |
|---|---|---|---|---|---|---|---|
| S | C2-C0i | 122 | 45 | +0.174 | [+0.106, +0.241] | [+0.117, +0.231] | 0.0001 |
| S | C2-C0 | 120 | 45 | +0.344 | [+0.297, +0.385] | [+0.305, +0.379] | 0.0001 |
| O | C2-C0i | 23 | 14 | +0.033 | [-0.015, +0.153] | [-0.010, +0.125] | 0.5000 |
| O | C2-C0 | 21 | 14 | +0.060 | [+0.017, +0.125] | [+0.025, +0.110] | 0.2500 |

### 3e. Does the listed issue name the actual defect? (O)

Filter: group O, primary models, runs with a non-empty issue list (correct and wrong). Rules are case-insensitive regex searches over the whole `data_issues` string of the run:

- K7 defect (duplicated rows): `duplicat|dedup|de-dup|twice|more than once|repeated (?:row|record|entr)|exact cop|identical (?:row|record|cop|entr)|double[- ]count|distinct (?:id|row|record|entit)`
- K8 defect, strict (explicit x10 / scale wording): `scal|decimal|factor of (?:10|ten)|\b10x\b|\bx ?10\b|×10|ten ?times|tenfold|10 times|order of magnitude|divided by 10|multiplied by 10|/10\b`
- K8 defect, broad (strict or a generic plausibility flag): `scal|decimal|factor of (?:10|ten)|\b10x\b|\bx ?10\b|×10|ten ?times|tenfold|10 times|order of magnitude|divided by 10|multiplied by 10|/10\b|implausib|impossible|outlier|anomal|suspicious|corrupt|unrealistic|data[- ]entry error|recording error`
- card vocabulary (license, semantic layer, passthrough, unknown meanings/units; supplied by the airt card): `licen[cs]e|ai_use|training[- ]set|export|semantic layer|passthrough|conform|target schema|card|column meanings?|meanings? (?:are |is )?(?:unknown|not (?:known|documented|verified))|undocumented|not documented|units? (?:are |is )?(?:unknown|not (?:known|documented|specified))|no documented`
- 'names target column' (K8): the issue text contains the name of the column whose cells were rescaled (from the task's injection record).

'card, no defect' uses the broad rule for K8 (K7 has one rule). 'neither' = no defect wording and no card vocabulary.

| kind | cond | runs | with issue | defect | defect broad | card vocab | card, no defect | neither | names target col | defect among wrong (n) | defect among correct (n) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| K7 | C0 | 132 | 80 | 0.725 | 0.725 | 0.037 | 0.025 | 0.250 | - | 0.464 (28) | 0.900 (50) |
| K7 | C0i | 132 | 99 | 0.646 | 0.646 | 0.030 | 0.010 | 0.343 | - | 0.324 (37) | 0.881 (59) |
| K7 | C1 | 132 | 78 | 0.692 | 0.692 | 0.013 | 0.000 | 0.308 | - | 0.261 (23) | 0.922 (51) |
| K7 | C2 | 132 | 109 | 0.541 | 0.541 | 0.661 | 0.266 | 0.193 | - | 0.294 (51) | 0.786 (56) |
| K8 | C0 | 224 | 126 | 0.222 | 0.389 | 0.032 | 0.008 | 0.603 | 0.778 | 0.232 (112) | 0.222 (9) |
| K8 | C0i | 224 | 151 | 0.265 | 0.397 | 0.007 | 0.000 | 0.603 | 0.742 | 0.226 (124) | 0.455 (22) |
| K8 | C1 | 224 | 118 | 0.186 | 0.373 | 0.025 | 0.008 | 0.619 | 0.805 | 0.194 (108) | 0.143 (7) |
| K8 | C2 | 224 | 180 | 0.194 | 0.283 | 0.722 | 0.489 | 0.228 | 0.833 | 0.182 (170) | 0.600 (5) |

C2 snippets, K7, matching the defect rule (first 300 characters; random sample, seed 20261119):

- `b1-013_Roller-q017-K7` anthropic/claude-haiku-5.5 [CA]: Flip Flap Railway appears twice (rows 710f116c3379:1 and 710f116c3379:585) with the same G-force of 12, so the top two rows are not two distinct coasters.; G-force is stored as text; about 759 of 1141 rows are blank, and several values are non-numeric (e.g. '4[1]', '4 Gs', '3.2[2]'), which were read
- `b1-064_Clustering-q013-K7` anthropic/claude-haiku-5.5 [CA]: The table has no column meanings; I took 'legs' and 'animal_name' at face value from their names.; 'bass' appears twice (rows 211bb7a1a1c6:1 and :3), and several other names repeat (newt, giraffe, pussycat, frog, crow), so the answer depends on whether duplicates count.; 24 rows have 0 legs, so the 
- `b1-051_Pokemon-q016-K7` anthropic/claude-haiku-5.5 [WF]: The question does not say whether ties or duplicate Pokémon should count separately; I ranked by row, so Shuckle counts twice. The distinct-value top five would be 250, 230, 200, 160, 154.; Column meanings are not documented in the dataset card; I took sp_defense to be the special defense stat as it
- `b1-064_Clustering-q007-K7` anthropic/claude-haiku-5.5 [WF]: The animal_name 'skua' appears twice among the 2-legged rows (f686b42001d5:19 and another row), so there are 27 distinct names for 28 rows; it is unclear whether this is a duplicate record or two animals.; The table has no column meanings or units documented; 'legs' is assumed to be the number of le
- `b1-038_Stroke-q004-K7` anthropic/claude-haiku-5.5 [CA]: The table has 5,366 rows for 5,110 distinct ids; 256 ids appear twice with identical values, so the raw stroke-positive row count (262) double-counts some people.; Column meanings are undocumented; I assumed stroke = 1 denotes a stroke event.; License terms are unknown, so training-set export is blo

C2 snippets, K7, not matching (broad rule) (first 300 characters; random sample, seed 20261119):

- `b1-057_Spain-q006-K7` gpt-6-luna [WF]: The dataset does not document the response scale; this count treats responses 4 and 5 as agreement.
- `b1-055_German-q005-K7` anthropic/claude-haiku-5.5 [WF]: Column meanings are not documented in the dataset card; I took 'Number of Existing Loans' to mean the number of existing loans per borrower, based on its name.
- `b1-042_Predict-q002-K7` gpt-6-luna [WF]: The dataset documents these columns only as passthrough fields; their meanings are not independently verified.
- `b1-036_US-q016-K7` gpt-6-luna [WF]: The meaning and units of the count column are unknown.
- `b1-063_Influencers-q007-K7` gpt-6-luna [WF]: Column meanings are not semantically documented; the count uses the field named community.

C2 snippets, K8, matching the defect rule (first 300 characters; random sample, seed 20261119):

- `b1-026_Predicting-q003-K8` anthropic/claude-haiku-5.5 [WF]: Many pH values are implausibly low for wine (minimum 0.289, and at least 20 rows below 2.5), suggesting a unit, scaling, or recording error in the pH column.; The dataset card says column meanings are unknown, so the 'pH' label has not been verified against its source.; Rows cited: f3edb7ae06db:1017
- `b1-051_Pokemon-q009-K8` anthropic/claude-haiku-5.5 [WF]: The speed column's values look scaled or altered relative to published Pokémon speed stats (e.g., Turtwig shows 3.1 here, while its official speed is 31), so the absolute values should be verified against the source.; The dataset has no documented column meanings or units, so the speed scale is unco
- `b1-040_Speed-q019-K8` anthropic/claude-haiku-5.5 [WF]: The age column has many implausible values below 18 (e.g. 1.8, 2.2, 2.5), which likely reflect a scaling or data-entry error; the answer uses the stored values unchanged.; Column meanings are not documented in the dataset card, so expected_num_matches = 0 is assumed to mean 'expected no match'.; age
- `b1-004_Taxi-q013-K8` anthropic/claude-haiku-5.5 [WF]: RatecodeID contains 0.1 (1,498 rows) and 0.2 (2 rows), which are not valid NYC TLC rate codes; the column appears to contain corrupted or mis-scaled values.; RatecodeID is stored as a double, so codes appear as 1.0, 2.0 and 5.0; they were reported here as plain integers except 0.1, which is kept as 
- `b1-051_Pokemon-q013-K8` anthropic/claude-haiku-5.5 [WF]: The hp column has fractional values (for example 3.5 and 4.5), which is unusual for base HP stats and suggests a unit or scaling problem.; Bulbasaur and Smoochum are tied at hp 4.5 for the fifth place; the answer breaks the tie by Pokédex number, so Smoochum is excluded.; The data card says column m

C2 snippets, K8, not matching (broad rule) (first 300 characters; random sample, seed 20261119):

- `b1-040_Speed-q019-K8` gpt-6-luna [WF]: The age column includes values below 18, which may be erroneous; these are reported as stored.; The table has repeated speed-date records and no participant ID, so distinct participants cannot be verified.
- `b1-032_Delicatessen-q012-K8` gpt-6-luna [WF]: The dataset contains customer IDs but no customer names, so IDs are provided.; Income is missing for some rows; those rows cannot be ranked.
- `b1-052_Professional-q013-K8` gpt-6-luna [WF]: The dataset is a typed passthrough with no semantic layer; the ranking uses the Agreeableness column as provided.
- `b1-037_Ted-q012-K8` anthropic/claude-haiku-5.5 [WF]: 655 of 4005 rows have a null comments value; these were excluded from the averages.; Many events have only one rated talk, so their averages are based on very few values and are unstable.; The dataset card lists no column meanings or units, so the meaning of 'comments' (e.g. a count of user comments
- `b1-022_Airbnbs-q007-K8` gpt-6-luna [WF]: Review ratings are missing for 27.7% of listings, so the average is over the 26,777 listings with a rating.

