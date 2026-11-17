# Card flags and decomposition contrasts (POST HOC)

Post hoc, computed after unblinding, not preregistered. Produced by `scripts/eval_v2_posthoc/card_flag.py`.
Runs: primary models (`openai:gpt-6-luna`, `openrouter:anthropic/claude-haiku-5.5`), all repetitions, regraded, leak-excluded tasks dropped (same loading as `eval/v2/report.md`). Unit of analysis: the task (mean success over primary models and repetitions). Accuracy = mean over tasks of the per-task mean. Contrasts: per-task difference, mean over tasks with runs under both conditions; 95% BCa cluster bootstrap by dataset and cluster sign-flip permutation p (`report.infer`). Cells with n<8 are reported with their interval but marked.

Sanity: H1a A C2-C0 +0.134 [+0.096, +0.177]; H1b A C2-C0i +0.002 [-0.038, +0.037]; K1 C2-C0 +0.229 [+0.172, +0.286]; U/K3 C2-C0 -0.269 [-0.365, -0.164]; K6 C2-C0i +0.051 [+0.023, +0.088].

## Item 1. K1 placeholder tasks (group A, kind K1)

Filter: group A, kind K1; n = 141 tasks. The card is the C2 build's `SKILL.md` (`adp_build_id` of the C2 runs; one build per task).
Definitions: `flagged_card` = the card contains the line prefix `suspect values in <target> [placeholder_value]`, where <target> is `injection.target` (it equals the manifest finding's column name and the build's source column name for every task). `flagged_manifest` = manifest `findings` holds kind `placeholder_value` with `column == target`.

### 1a. Card x manifest

| | manifest yes | manifest no |
|---|---|---|
| card yes | 102 | 0 |
| card no | 0 | 39 |

No finding is in the manifest without being on the card (none was cut by the 12-line limit; 0 of these cards carry a `... N more` line). Recomputing `airt.structure.scan` on each task's raw file(s) with airt's reader reproduces the manifest findings exactly for 141/141 tasks.

### 1b. Accuracy and contrasts by card flag

| subset | n tasks | n clusters | C0 acc (runs) | C0i acc (runs) | C1 acc (runs) | C2 acc (runs) |
|---|---|---|---|---|---|---|
| yes | 102 | 45 | 0.515 (408) | 0.762 (408) | 0.488 (408) | 0.826 (408) |
| no | 39 | 20 | 0.455 (156) | 0.686 (156) | 0.468 (156) | 0.468 (156) |

| subset | contrast | n tasks | n clusters | estimate | 95% CI | p perm | n<8 |
|---|---|---|---|---|---|---|---|
| flagged | C2-C0 | 102 | 45 | +0.311 | [+0.243, +0.390] | 0.0001 |  |
| flagged | C2-C0i | 102 | 45 | +0.064 | [+0.013, +0.125] | 0.0325 |  |
| not flagged | C2-C0 | 39 | 20 | +0.013 | [-0.038, +0.067] | 0.8126 |  |
| not flagged | C2-C0i | 39 | 20 | -0.218 | [-0.317, -0.110] | 0.005 |  |

### 1c. Why the rule did not fire (flagged_card = no)

Method: for the target column of each unflagged task, the steps of `_placeholders` in `src/airt/structure/_defects.py` are walked in this order and the first failing step is the cause: (1) `not_numeric`: `_numeric` false (fewer than 3 numbers or numbers < 90% of non-empty cells) or nested type; (2) `frequency_floor`: count of the code < max(3, 0.02 x numeric cells in the column); (3) `gap_rule`: code not below min - 0.5 x span nor above max + 0.5 x span of the other values; (4) `in_manifest_not_on_card`; (5) other. One extra rule step, `len(set(rest)) < 2` (all other values equal), sits between (2) and (3) in the code and is reported as an explained `other`.

| cause | n tasks |
|---|---|
| gap_rule | 19 |
| frequency_floor | 19 |
| other: remaining values have fewer than 2 distinct values | 1 |

Causes by injection rate p:

| p | frequency_floor | gap_rule | other: remaining values have fewer than 2 distinct values |
|---|---|---|---|
| 0.02 | 19 | 0 | 0 |
| 0.05 | 0 | 12 | 0 |
| 0.1 | 0 | 7 | 1 |

flagged_card by injected code (all K1 tasks):

| code | n | flagged | not flagged |
|---|---|---|---|
| -9999 | 31 | 19 | 12 |
| -999 | 24 | 10 | 14 |
| 9999 | 38 | 31 | 7 |
| 99999 | 48 | 42 | 6 |

flagged_card by injection rate p (all K1 tasks):

| p | n | flagged | not flagged |
|---|---|---|---|
| 0.02 | 40 | 21 | 19 |
| 0.05 | 47 | 35 | 12 |
| 0.1 | 54 | 46 | 8 |

Unexplained task ids: none.

Per unflagged task (n_code = cells equal to the code among numeric cells; floor = max(3, 0.02 x n_numeric); gap bounds = other values' min - 0.5 x span and max + 0.5 x span):

| task | target | code | p | n_numeric | n_code | floor | other min..max | gap bounds | cause |
|---|---|---|---|---|---|---|---|---|---|
| b1-003_Love-q005-K1 | Gross annual salary (in euros) 💸 | -999 | 0.05 | 372 | 19 | 7.44 | 0..500000 | -250000 / 750000 | gap_rule |
| b1-003_Love-q017-K1 | Happiness scale | -999 | 0.02 | 373 | 7 | 7.46 | 2..10 | -2 / 14 | frequency_floor |
| b1-007_Fifa-q014-K1 | Agility<gx:number> | -9999 | 0.02 | 14620 | 292 | 292.40 | 14..96 | -27 / 137 | frequency_floor |
| b1-013_Roller-q018-K1 | height_ft | 9999 | 0.02 | 171 | 3 | 3.42 | 13.1..377.3 | -169 / 559.4 | frequency_floor |
| b1-016_Holiday-q018-K1 | MonthlyIncome | 99999 | 0.02 | 4655 | 93 | 93.10 | 1000..98678 | -47839 / 147517 | frequency_floor |
| b1-022_Airbnbs-q009-K1 | bedrooms | 9999 | 0.02 | 33404 | 668 | 668.08 | 1..21 | -9 / 31 | frequency_floor |
| b1-023_Climate-q011-K1 | presMax | 99999 | 0.02 | 35303 | 706 | 706.06 | 912.2..967.3 | 884.65 / 994.85 | frequency_floor |
| b1-028_Predict-q004-K1 | Pregnancies | 99999 | 0.02 | 768 | 15 | 15.36 | 0..17 | -8.5 / 25.5 | frequency_floor |
| b1-028_Predict-q008-K1 | BMI | 99999 | 0.02 | 768 | 15 | 15.36 | 0..67.1 | -33.55 / 100.65 | frequency_floor |
| b1-031_Trustpilot-q017-K1 | rating | -9999 | 0.02 | 8020 | 160 | 160.40 | 1..5 | -1 / 7 | frequency_floor |
| b1-032_Delicatessen-q005-K1 | Income | -9999 | 0.05 | 2216 | 111 | 44.32 | 1730..666666 | -330738 / 999134 | gap_rule |
| b1-032_Delicatessen-q018-K1 | Income | -999 | 0.05 | 2216 | 111 | 44.32 | 1730..666666 | -330738 / 999134 | gap_rule |
| b1-036_US-q005-K1 | count | -999 | 0.05 | 50000 | 2500 | 1000.00 | 1..40580 | -20288.5 / 60869.5 | gap_rule |
| b1-036_US-q012-K1 | count | -999 | 0.05 | 50000 | 2500 | 1000.00 | 1..40580 | -20288.5 / 60869.5 | gap_rule |
| b1-036_US-q013-K1 | count | -999 | 0.1 | 50000 | 5000 | 1000.00 | 1..40580 | -20288.5 / 60869.5 | gap_rule |
| b1-036_US-q014-K1 | lat_origin | 99999 | 0.02 | 48263 | 965 | 965.26 | 17.9881..69.4272 | -7.73151 / 95.1467 | frequency_floor |
| b1-037_Ted-q010-K1 | views | -999 | 0.05 | 4005 | 200 | 80.10 | 0..6.5052e+07 | -3.2526e+07 / 9.75779e+07 | gap_rule |
| b1-037_Ted-q014-K1 | duration | -9999 | 0.02 | 4005 | 80 | 80.10 | 60..3922 | -1871 / 5853 | frequency_floor |
| b1-038_Stroke-q017-K1 | bmi | -9999 | 0.02 | 4909 | 98 | 98.18 | 10.3..97.6 | -33.35 / 141.25 | frequency_floor |
| b1-043_Predict-q009-K1 | DisbursementGross | -9999 | 0.05 | 50000 | 2500 | 1000.00 | 4000..5.29437e+06 | -2.64118e+06 / 7.93955e+06 | gap_rule |
| b1-043_Predict-q010-K1 | default_amount | -999 | 0.1 | 50000 | 5000 | 1000.00 | 0..1.89558e+06 | -947790 / 2.84337e+06 | gap_rule |
| b1-049_Boris-q004-K1 | author_id<gx:category> | 9999 | 0.1 | 3220 | 322 | 64.40 | 3.13114e+09..3.13114e+09 | 3.13114e+09 / 3.13114e+09 | other: remaining values have fewer than 2 distinct values |
| b1-049_Boris-q006-K1 | favorites<gx:number> | -9999 | 0.05 | 3220 | 161 | 64.40 | 7..349145 | -174562 / 523714 | gap_rule |
| b1-049_Boris-q016-K1 | favorites<gx:number> | -9999 | 0.05 | 3220 | 161 | 64.40 | 7..349145 | -174562 / 523714 | gap_rule |
| b1-049_Boris-q018-K1 | replies<gx:number> | -999 | 0.1 | 3220 | 322 | 64.40 | 2..53368 | -26681 / 80051 | gap_rule |
| b1-051_Pokemon-q005-K1 | total | 9999 | 0.02 | 1072 | 21 | 21.44 | 175..1125 | -300 / 1600 | frequency_floor |
| b1-051_Pokemon-q009-K1 | speed | -9999 | 0.02 | 1072 | 21 | 21.44 | 5..200 | -92.5 / 297.5 | frequency_floor |
| b1-060_Bakery-q006-K1 | Transaction | 9999 | 0.1 | 20507 | 2051 | 410.14 | 1..9684 | -4840.5 / 14525.5 | gap_rule |
| b1-060_Bakery-q018-K1 | Transaction | 9999 | 0.05 | 20507 | 1025 | 410.14 | 1..9684 | -4840.5 / 14525.5 | gap_rule |
| b1-061_Disneyland-q009-K1 | Rating | 99999 | 0.02 | 42656 | 853 | 853.12 | 1..5 | -1 / 7 | frequency_floor |
| b1-061_Disneyland-q011-K1 | Rating | 9999 | 0.02 | 42656 | 853 | 853.12 | 1..5 | -1 / 7 | frequency_floor |
| b1-061_Disneyland-q017-K1 | Review_ID | -9999 | 0.02 | 42656 | 853 | 853.12 | 1.39872e+06..6.70801e+08 | -3.33303e+08 / 1.0055e+09 | frequency_floor |
| b1-062_Trump-q005-K1 | retweets | -9999 | 0.1 | 15039 | 1504 | 300.78 | 1..334538 | -167268 / 501806 | gap_rule |
| b1-062_Trump-q009-K1 | favorites | -9999 | 0.1 | 15039 | 1504 | 300.78 | 1..589793 | -294895 / 884689 | gap_rule |
| b1-062_Trump-q010-K1 | retweets | -999 | 0.1 | 15039 | 1504 | 300.78 | 1..334538 | -167268 / 501806 | gap_rule |
| b1-062_Trump-q019-K1 | retweets | -999 | 0.05 | 15039 | 752 | 300.78 | 1..334538 | -167268 / 501806 | gap_rule |
| b1-064_Clustering-q015-K1 | class_type | -999 | 0.02 | 101 | 2 | 3.00 | 1..7 | -2 / 10 | frequency_floor |
| b1-064_Clustering-q017-K1 | class_type | -999 | 0.02 | 101 | 2 | 3.00 | 1..7 | -2 / 10 | frequency_floor |
| b1-065_RFM-q005-K1 | UnitPrice | -999 | 0.05 | 50000 | 2500 | 1000.00 | 0..16888 | -8444.01 / 25332 | gap_rule |

## Item 2. "(est.)" annotation tasks (group U, kind K3)

Filter: group U, kind K3; n = 27 tasks (all `injection.format == 'annot'`). `flagged_card` = card contains `suspect values in <target> [non_numeric_values]`. `numeric` = the build's column whose lineage `source_column` is the target has dtype other than `text` (manifest `tables[].columns`; annotated cells are then NULL). Card and manifest flags disagree on 0 tasks.

### 2a. Flag x column type

| | numeric | text |
|---|---|---|
| flagged | 7 | 12 |
| not flagged | 0 | 8 |

| task | target | p | dtype | null rate | flagged_card |
|---|---|---|---|---|---|
| b1-001_Forbes-q008-K3 | philanthropyScore | 0.1 | text | 0.000 | no |
| b1-004_Taxi-q019-K3 | fare_amount | 0.1 | text | 0.000 | yes |
| b1-011_SF-q007-K3 | Incident Year | 0.1 | text | 0.000 | yes |
| b1-017_Hacker-q018-K3 | descendants | 0.1 | text | 0.000 | yes |
| b1-018_Staff-q015-K3 | Average Monthly Hours | 0.05 | double | 0.050 | yes |
| b1-021_Telco-q011-K3 | MonthlyCharges | 0.1 | text | 0.000 | yes |
| b1-026_Predicting-q007-K3 | free sulfur dioxide | 0.02 | double | 0.023 | yes |
| b1-026_Predicting-q012-K3 | quality | 0.1 | text | 0.000 | no |
| b1-026_Predicting-q014-K3 | quality | 0.05 | text | 0.000 | yes |
| b1-026_Predicting-q018-K3 | quality | 0.05 | text | 0.000 | yes |
| b1-027_Supermarket-q010-K3 | Total | 0.05 | double | 0.050 | yes |
| b1-028_Predict-q012-K3 | Outcome | 0.02 | double | 0.020 | yes |
| b1-034_World-q018-K3 | Ladder score | 0.1 | text | 0.000 | yes |
| b1-037_Ted-q007-K3 | comments | 0.02 | double | 0.180 | yes |
| b1-045_Predict-q009-K3 | popularity | 0.02 | double | 0.020 | yes |
| b1-045_Predict-q016-K3 | popularity | 0.1 | text | 0.000 | yes |
| b1-052_Professional-q005-K3 | Emotional_Range | 0.1 | text | 0.000 | no |
| b1-052_Professional-q018-K3 | Extraversion | 0.1 | text | 0.000 | no |
| b1-053_Patents-q008-K3 | num_claims | 0.05 | text | 0.000 | yes |
| b1-059_Second-q017-K3 | kms | 0.05 | double | 0.050 | yes |
| b1-061_Disneyland-q017-K3 | Rating | 0.1 | text | 0.000 | no |
| b1-062_Trump-q010-K3 | retweets | 0.1 | text | 0.000 | no |
| b1-063_Influencers-q007-K3 | community | 0.1 | text | 0.000 | no |
| b1-063_Influencers-q013-K3 | page_rank_norm | 0.1 | text | 0.000 | no |
| b1-064_Clustering-q012-K3 | legs | 0.1 | text | 0.000 | yes |
| b1-064_Clustering-q013-K3 | legs | 0.1 | text | 0.000 | yes |
| b1-064_Clustering-q016-K3 | class_type | 0.1 | text | 0.000 | yes |

### 2b. Accuracy and contrasts by card flag

| subset | n tasks | n clusters | C0 acc (runs) | C0i acc (runs) | C1 acc (runs) | C2 acc (runs) |
|---|---|---|---|---|---|---|
| yes | 19 | 14 | 0.566 (76) | 0.671 (76) | 0.684 (76) | 0.197 (76) |
| no | 8 | 6 | 0.531 (32) | 0.688 (32) | 0.688 (32) | 0.500 (32) |

| subset | contrast | n tasks | n clusters | estimate | 95% CI | p perm | n<8 |
|---|---|---|---|---|---|---|---|
| flagged | C2-C0 | 19 | 14 | -0.368 | [-0.464, -0.250] | 0.001 |  |
| flagged | C2-C0i | 19 | 14 | -0.474 | [-0.641, -0.289] | 0.001 |  |
| not flagged | C2-C0 | 8 | 6 | -0.031 | [-0.175, +0.083] | 1.0 |  |
| not flagged | C2-C0i | 8 | 6 | -0.188 | [-0.409, +0.000] | 0.5 |  |

### 2c. Runs that say they excluded the annotated values

Filter: the 27 tasks, primary models, all repetitions; unit: the run. Text = `data_issues` + `final_text`, split into sentences (regex `(?<=[;!?])\s+|(?<=\.)\s+(?=[A-Z])|\n+|\",\s*\"`). A run matches when one sentence matches both (case-insensitive):

- exclusion cue: `(?<!not )(?<!n't )(?<!without )\b(exclud\w*|omit\w*|dropp\w*|drop|ignor\w*|skipp\w*|discard\w*|filter\w* out|left out|leav\w* out|read as null|nulled|(?:converted|cast|coerced|set|became|treated) (?:to |as )?null)`
- annotation cue: `(\(est|\best\.|estimat\w*|annotat\w*|non-?numeric|text values|suffix\w*|suspect)`

| condition | n runs | n match | share |
|---|---|---|---|
| C0 | 108 | 12 | 0.111 |
| C0i | 108 | 11 | 0.102 |
| C1 | 108 | 15 | 0.139 |
| C2 | 108 | 53 | 0.491 |

Five matching sentences:

- C0 `b1-001_Forbes-q008-K3 openrouter:anthropic/claude-haiku-5.5 rep2`: Scores of exactly 3 (including estimates) were excluded because the question asks for strictly above 3.
- C1 `b1-001_Forbes-q008-K3 openrouter:anthropic/claude-haiku-5.5 rep1`: Excluding those estimates would give 21.
- C1 `b1-004_Taxi-q019-K3 openai:gpt-6-luna rep2`: those annotations were excluded when comparing numeric amounts.
- C2 `b1-004_Taxi-q019-K3 openai:gpt-6-luna rep1`: Some fare_amount entries are nonnumeric text and were excluded;
- C2 `b1-004_Taxi-q019-K3 openai:gpt-6-luna rep2`: Some fare_amount entries are non-numeric and were excluded from the ranking.

Known limits of the regex, visible above: it also counts an exclusion for another reason in a sentence that mentions estimates, and a hypothetical ("excluding those estimates would give ..."). It does not count stripping the suffix and keeping the value (`remove`/`strip` are deliberately not exclusion cues).

Five non-matching runs that mention an estimate (`est.` or `estimat`), first 300 characters of data_issues (near misses chosen on purpose; runs that do not mention the annotation at all are the bulk of non-matches):

- C0 `b1-001_Forbes-q008-K3 openrouter:anthropic/claude-haiku-5.5 rep1`: philanthropyScore is stored as text, with some values marked "(est.)", so it had to be cast to a number after stripping that suffix.; 2,272 of 2,668 rows have a null philanthropyScore, so the count covers only the scored minority of billionaires.; Rank has 23 distinct values across the 25 qualifying
- C0i `b1-001_Forbes-q008-K3 openai:gpt-6-luna rep1`: Many philanthropy scores are missing; estimated scores were included.
- C0i `b1-001_Forbes-q008-K3 openrouter:anthropic/claude-haiku-5.5 rep1`: philanthropyScore is stored as text, with an " (est.)" suffix on about 40 values; I stripped the suffix before comparing, so estimated scores are counted.; About 2,272 of 2,668 rows (85%) have no philanthropyScore, so the count covers only the rows that have a score.
- C1 `b1-001_Forbes-q008-K3 openrouter:anthropic/claude-haiku-5.5 rep2`: philanthropyScore is stored as text, and 40 values carry an '(est.)' suffix (e.g. '4.0 (est.)'); I included these as their numeric score.; About 2,272 of 2,668 rows have no philanthropy score, so the count covers only a small minority of the billionaires.; personName has 2 duplicated names overall (
- C2 `b1-001_Forbes-q008-K3 openai:gpt-6-luna rep1`: The count includes estimated scores above 3.

### 2d. The card's instruction on suspect values

`src/airt/adp/_skill.py` line 43 renders the header line "Suspect source values (reported, not changed; exclude them when an aggregate matters):". It is printed only when the build has at least one suspect-value line (a finding other than `unit_in_header`/`absent_in_resource`, or a column absent from some files). Distinct C2 builds used in the whole evaluation (all models, all task sets): 872 (872 distinct card texts); the sentence appears on 424 of them; 22 carry a `... N more in manifest.json findings` line.

## Item 3. Decomposition contrasts

Filter: group A, kind K6 (split files), and all of group A. Primary models. C1p and C3 ran one repetition per task per primary model; the other conditions two (run counts in the accuracy table).

| subset | n tasks | n clusters | C0 acc (runs) | C0i acc (runs) | C1 acc (runs) | C1p acc (runs) | C2 acc (runs) | C3 acc (runs) |
|---|---|---|---|---|---|---|---|---|
| A/K6 | 133 | 49 | 0.836 (532) | 0.842 (532) | 0.868 (532) | 0.865 (266) | 0.893 (532) | 0.868 (266) |
| A | 283 | 55 | 0.662 (1132) | 0.794 (1132) | 0.678 (1132) | 0.686 (566) | 0.796 (1132) | 0.686 (566) |

| subset | contrast | n tasks | n clusters | estimate | 95% CI | p perm | n<8 |
|---|---|---|---|---|---|---|---|
| A/K6 | C2-C0 | 133 | 49 | +0.056 | [+0.029, +0.092] | 0.0012 |  |
| A/K6 | C2-C0i | 133 | 49 | +0.051 | [+0.023, +0.088] | 0.0037 |  |
| A/K6 | C3-C0 | 133 | 49 | +0.032 | [+0.004, +0.070] | 0.098 |  |
| A/K6 | C3-C0i | 133 | 49 | +0.026 | [-0.002, +0.063] | 0.1677 |  |
| A/K6 | C2-C3 | 133 | 49 | +0.024 | [+0.004, +0.055] | 0.0748 |  |
| A/K6 | C1p-C0 | 133 | 49 | +0.028 | [+0.008, +0.049] | 0.0227 |  |
| A/K6 | C2-C1p | 133 | 49 | +0.028 | [+0.002, +0.059] | 0.0845 |  |
| A | C2-C0 | 283 | 55 | +0.134 | [+0.096, +0.177] | 0.0001 |  |
| A | C2-C0i | 283 | 55 | +0.002 | [-0.038, +0.037] | 0.9639 |  |
| A | C3-C0 | 283 | 55 | +0.024 | [-0.002, +0.051] | 0.1011 |  |
| A | C3-C0i | 283 | 55 | -0.109 | [-0.154, -0.072] | 0.0001 |  |
| A | C2-C3 | 283 | 55 | +0.110 | [+0.079, +0.141] | 0.0001 |  |
| A | C1p-C0 | 283 | 55 | +0.024 | [-0.001, +0.052] | 0.0997 |  |
| A | C2-C1p | 283 | 55 | +0.110 | [+0.072, +0.149] | 0.0001 |  |
