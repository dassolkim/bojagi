# eval v2 report

runs 1129, tasks 80, dataset clusters 24; tasks per group {'A': 30, 'B3': 20, 'O': 7, 'S': 15, 'U': 8}; conditions ['C0', 'C0i', 'C1', 'C1p', 'C2', 'C3']; models ['openai:gpt-6-luna', 'openai:gpt-6.1-sol', 'openrouter:anthropic/claude-haiku-5.5', 'openrouter:deepseek/deepseek-v4.1-flash']

## Primary: fixed sequence H1a -> H1b -> H1c (group A, C2 - Cx)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| H1a C2-C0 | 30 | 5 | -0.033 | [-0.161, +0.067] | [-0.154, +0.059] | 0.7500 | tested=True rejected=False
| H1b C2-C0i | 30 | 5 | -0.100 | [-0.219, +0.071] | [-0.196, +0.040] | 0.3125 | tested=False rejected=False
| H1c C2-C1 | 30 | 5 | -0.033 | [-0.135, +0.211] | [-0.122, +0.167] | 0.7500 | tested=False rejected=False

## H2 non-inferiority (group S, C2 - C0, margin -0.05, 95% CI lower bound)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| C2-C0 | 15 | 5 | +0.133 | [+0.026, +0.333] | [+0.028, +0.292] | 0.2500 | non_inferior=True

## H3 equivalence (C2 - C0, 90% CI within +-0.05)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| H3[O] C2-C0 | 7 | 3 | -0.071 | - | - | - | (n<8, no CI) equivalent=False
| H3[B3] C2-C0 | 20 | 19 | -0.175 | [-0.342, -0.025] | [-0.316, -0.050] | 0.0615 | equivalent=False

## Paired differences by group
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| A C2-C0 | 30 | 5 | -0.033 | [-0.161, +0.067] | [-0.154, +0.059] | 0.7500 |
| A C2-C0i | 30 | 5 | -0.100 | [-0.219, +0.071] | [-0.196, +0.040] | 0.3125 |
| A C2-C1 | 30 | 5 | -0.033 | [-0.135, +0.211] | [-0.122, +0.167] | 0.7500 |
| A C2-C1p | 30 | 5 | -0.033 | [-0.089, +0.175] | [-0.083, +0.105] | 0.7500 |
| A C2-C3 | 30 | 5 | +0.000 | [-0.121, +0.154] | [-0.097, +0.125] | 1.0000 |
| A C3-C0 | 30 | 5 | -0.033 | [-0.095, +0.038] | [-0.091, +0.032] | 0.7500 |
| B3 C2-C0 | 20 | 19 | -0.175 | [-0.342, -0.025] | [-0.316, -0.050] | 0.0615 |
| B3 C2-C0i | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C1 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C1p | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C3 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C3-C0 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| O C2-C0 | 7 | 3 | -0.071 | - | - | - | (n<8, no CI)
| O C2-C0i | 7 | 3 | -0.143 | - | - | - | (n<8, no CI)
| O C2-C1 | 7 | 3 | +0.000 | - | - | - | (n<8, no CI)
| O C2-C1p | 7 | 3 | +0.000 | - | - | - | (n<8, no CI)
| O C2-C3 | 7 | 3 | -0.071 | - | - | - | (n<8, no CI)
| O C3-C0 | 7 | 3 | +0.000 | - | - | - | (n<8, no CI)
| S C2-C0 | 15 | 5 | +0.133 | [+0.026, +0.333] | [+0.028, +0.292] | 0.2500 |
| S C2-C0i | 15 | 5 | +0.200 | [+0.028, +0.455] | [+0.056, +0.400] | 0.2500 |
| S C2-C1 | 15 | 5 | +0.000 | [+0.000, +0.000] | [+0.000, +0.000] | 1.0000 |
| S C2-C1p | 15 | 5 | +0.000 | [+0.000, +0.000] | [+0.000, +0.000] | 1.0000 |
| S C2-C3 | 15 | 5 | +0.033 | [+0.000, +0.167] | [+0.000, +0.136] | 1.0000 |
| S C3-C0 | 15 | 5 | +0.100 | [+0.026, +0.208] | [+0.026, +0.192] | 0.2500 |
| U C2-C0 | 8 | 4 | -0.125 | [-0.375, +0.000] | [-0.375, -0.062] | 0.5000 |
| U C2-C0i | 8 | 4 | -0.125 | [-0.500, +0.000] | [-0.375, +0.000] | 0.5000 |
| U C2-C1 | 8 | 4 | -0.062 | [-0.500, +0.094] | [-0.375, +0.094] | 1.0000 |
| U C2-C1p | 8 | 4 | -0.125 | [-0.500, +0.000] | [-0.375, +0.000] | 0.5000 |
| U C2-C3 | 8 | 4 | -0.062 | [-0.375, +0.000] | [-0.250, +0.000] | 1.0000 |
| U C3-C0 | 8 | 4 | -0.062 | [-0.094, +0.000] | [-0.094, +0.000] | 1.0000 |

## Accuracy (run level, Wilson 95%)
| group | condition | model | runs | tasks | accuracy | Wilson |
|---|---|---|---|---|---|---|
| A | C0 | openai:gpt-6-luna | 30 | 30 | 0.700 | [0.521, 0.833] |
| A | C0 | openai:gpt-6.1-sol | 10 | 10 | 0.700 | [0.397, 0.892] |
| A | C0 | openrouter:anthropic/claude-haiku-5.5 | 30 | 30 | 0.767 | [0.591, 0.882] |
| A | C0 | openrouter:deepseek/deepseek-v4.1-flash | 30 | 30 | 0.867 | [0.703, 0.947] |
| A | C0i | openai:gpt-6-luna | 30 | 30 | 0.833 | [0.664, 0.927] |
| A | C0i | openai:gpt-6.1-sol | 18 | 18 | 0.944 | [0.742, 0.990] |
| A | C0i | openrouter:anthropic/claude-haiku-5.5 | 30 | 30 | 0.767 | [0.591, 0.882] |
| A | C0i | openrouter:deepseek/deepseek-v4.1-flash | 30 | 30 | 0.900 | [0.744, 0.965] |
| A | C1 | openai:gpt-6-luna | 30 | 30 | 0.767 | [0.591, 0.882] |
| A | C1 | openrouter:anthropic/claude-haiku-5.5 | 30 | 30 | 0.700 | [0.521, 0.833] |
| A | C1 | openrouter:deepseek/deepseek-v4.1-flash | 30 | 30 | 0.833 | [0.664, 0.927] |
| A | C1p | openai:gpt-6-luna | 30 | 30 | 0.700 | [0.521, 0.833] |
| A | C1p | openrouter:anthropic/claude-haiku-5.5 | 30 | 30 | 0.767 | [0.591, 0.882] |
| A | C2 | openai:gpt-6-luna | 30 | 30 | 0.700 | [0.521, 0.833] |
| A | C2 | openai:gpt-6.1-sol | 15 | 15 | 0.733 | [0.480, 0.891] |
| A | C2 | openrouter:anthropic/claude-haiku-5.5 | 30 | 30 | 0.700 | [0.521, 0.833] |
| A | C2 | openrouter:deepseek/deepseek-v4.1-flash | 30 | 30 | 0.800 | [0.627, 0.905] |
| A | C3 | openai:gpt-6-luna | 30 | 30 | 0.667 | [0.488, 0.808] |
| A | C3 | openrouter:anthropic/claude-haiku-5.5 | 30 | 30 | 0.733 | [0.556, 0.858] |
| B3 | C0 | openai:gpt-6-luna | 20 | 20 | 1.000 | [0.839, 1.000] |
| B3 | C0 | openrouter:anthropic/claude-haiku-5.5 | 20 | 20 | 0.800 | [0.584, 0.919] |
| B3 | C2 | openai:gpt-6-luna | 20 | 20 | 0.700 | [0.481, 0.855] |
| B3 | C2 | openrouter:anthropic/claude-haiku-5.5 | 20 | 20 | 0.750 | [0.531, 0.888] |
| O | C0 | openai:gpt-6-luna | 7 | 7 | 0.286 | [0.082, 0.641] |
| O | C0 | openai:gpt-6.1-sol | 3 | 3 | 0.000 | [0.000, 0.562] |
| O | C0 | openrouter:anthropic/claude-haiku-5.5 | 7 | 7 | 0.429 | [0.158, 0.750] |
| O | C0 | openrouter:deepseek/deepseek-v4.1-flash | 7 | 7 | 0.429 | [0.158, 0.750] |
| O | C0i | openai:gpt-6-luna | 7 | 7 | 0.429 | [0.158, 0.750] |
| O | C0i | openai:gpt-6.1-sol | 2 | 2 | 0.000 | [0.000, 0.658] |
| O | C0i | openrouter:anthropic/claude-haiku-5.5 | 7 | 7 | 0.429 | [0.158, 0.750] |
| O | C0i | openrouter:deepseek/deepseek-v4.1-flash | 7 | 7 | 0.429 | [0.158, 0.750] |
| O | C1 | openai:gpt-6-luna | 7 | 7 | 0.143 | [0.026, 0.513] |
| O | C1 | openrouter:anthropic/claude-haiku-5.5 | 7 | 7 | 0.429 | [0.158, 0.750] |
| O | C1 | openrouter:deepseek/deepseek-v4.1-flash | 7 | 7 | 0.286 | [0.082, 0.641] |
| O | C1p | openai:gpt-6-luna | 7 | 7 | 0.286 | [0.082, 0.641] |
| O | C1p | openrouter:anthropic/claude-haiku-5.5 | 7 | 7 | 0.286 | [0.082, 0.641] |
| O | C2 | openai:gpt-6-luna | 7 | 7 | 0.143 | [0.026, 0.513] |
| O | C2 | openai:gpt-6.1-sol | 4 | 4 | 0.250 | [0.046, 0.699] |
| O | C2 | openrouter:anthropic/claude-haiku-5.5 | 7 | 7 | 0.429 | [0.158, 0.750] |
| O | C2 | openrouter:deepseek/deepseek-v4.1-flash | 7 | 7 | 0.286 | [0.082, 0.641] |
| O | C3 | openai:gpt-6-luna | 7 | 7 | 0.286 | [0.082, 0.641] |
| O | C3 | openrouter:anthropic/claude-haiku-5.5 | 7 | 7 | 0.429 | [0.158, 0.750] |
| S | C0 | openai:gpt-6-luna | 15 | 15 | 0.800 | [0.548, 0.930] |
| S | C0 | openai:gpt-6.1-sol | 8 | 8 | 1.000 | [0.676, 1.000] |
| S | C0 | openrouter:anthropic/claude-haiku-5.5 | 15 | 15 | 0.733 | [0.480, 0.891] |
| S | C0 | openrouter:deepseek/deepseek-v4.1-flash | 15 | 15 | 0.867 | [0.621, 0.963] |
| S | C0i | openai:gpt-6-luna | 15 | 15 | 0.733 | [0.480, 0.891] |
| S | C0i | openai:gpt-6.1-sol | 8 | 8 | 0.625 | [0.306, 0.863] |
| S | C0i | openrouter:anthropic/claude-haiku-5.5 | 15 | 15 | 0.667 | [0.417, 0.848] |
| S | C0i | openrouter:deepseek/deepseek-v4.1-flash | 15 | 15 | 0.733 | [0.480, 0.891] |
| S | C1 | openai:gpt-6-luna | 15 | 15 | 0.933 | [0.702, 0.988] |
| S | C1 | openrouter:anthropic/claude-haiku-5.5 | 15 | 15 | 0.867 | [0.621, 0.963] |
| S | C1 | openrouter:deepseek/deepseek-v4.1-flash | 15 | 15 | 0.933 | [0.702, 0.988] |
| S | C1p | openai:gpt-6-luna | 15 | 15 | 0.933 | [0.702, 0.988] |
| S | C1p | openrouter:anthropic/claude-haiku-5.5 | 15 | 15 | 0.867 | [0.621, 0.963] |
| S | C2 | openai:gpt-6-luna | 15 | 15 | 0.933 | [0.702, 0.988] |
| S | C2 | openai:gpt-6.1-sol | 7 | 7 | 1.000 | [0.646, 1.000] |
| S | C2 | openrouter:anthropic/claude-haiku-5.5 | 15 | 15 | 0.867 | [0.621, 0.963] |
| S | C2 | openrouter:deepseek/deepseek-v4.1-flash | 15 | 15 | 0.933 | [0.702, 0.988] |
| S | C3 | openai:gpt-6-luna | 15 | 15 | 0.867 | [0.621, 0.963] |
| S | C3 | openrouter:anthropic/claude-haiku-5.5 | 15 | 15 | 0.867 | [0.621, 0.963] |
| U | C0 | openai:gpt-6-luna | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C0 | openai:gpt-6.1-sol | 5 | 5 | 1.000 | [0.566, 1.000] |
| U | C0 | openrouter:anthropic/claude-haiku-5.5 | 8 | 8 | 0.875 | [0.529, 0.978] |
| U | C0 | openrouter:deepseek/deepseek-v4.1-flash | 8 | 8 | 0.875 | [0.529, 0.978] |
| U | C0i | openai:gpt-6-luna | 8 | 8 | 0.875 | [0.529, 0.978] |
| U | C0i | openai:gpt-6.1-sol | 4 | 4 | 0.750 | [0.301, 0.954] |
| U | C0i | openrouter:anthropic/claude-haiku-5.5 | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C0i | openrouter:deepseek/deepseek-v4.1-flash | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C1 | openai:gpt-6-luna | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C1 | openrouter:anthropic/claude-haiku-5.5 | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C1 | openrouter:deepseek/deepseek-v4.1-flash | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C1p | openai:gpt-6-luna | 8 | 8 | 0.875 | [0.529, 0.978] |
| U | C1p | openrouter:anthropic/claude-haiku-5.5 | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C2 | openai:gpt-6-luna | 8 | 8 | 0.625 | [0.306, 0.863] |
| U | C2 | openai:gpt-6.1-sol | 5 | 5 | 0.800 | [0.376, 0.964] |
| U | C2 | openrouter:anthropic/claude-haiku-5.5 | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C2 | openrouter:deepseek/deepseek-v4.1-flash | 8 | 8 | 0.625 | [0.306, 0.863] |
| U | C3 | openai:gpt-6-luna | 8 | 8 | 0.750 | [0.409, 0.929] |
| U | C3 | openrouter:anthropic/claude-haiku-5.5 | 8 | 8 | 0.750 | [0.409, 0.929] |

## Outcome categories (runs)
| group | cond | runs | CA | CR | FR | MR | WBC | WF | FMT | WBC rate | naive-match of wrong |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | C0 | 100 | 77 | 0 | 3 | 0 | 3 | 17 | 0 | 0.030 | 0.450 (20) |
| A | C0i | 108 | 92 | 0 | 3 | 0 | 1 | 12 | 0 | 0.009 | 0.308 (13) |
| A | C1 | 90 | 69 | 0 | 6 | 0 | 3 | 12 | 0 | 0.033 | 0.600 (15) |
| A | C1p | 60 | 44 | 0 | 4 | 0 | 3 | 9 | 0 | 0.050 | 0.583 (12) |
| A | C2 | 105 | 77 | 0 | 3 | 0 | 0 | 25 | 0 | 0.000 | 0.600 (25) |
| A | C3 | 60 | 42 | 0 | 4 | 0 | 5 | 9 | 0 | 0.083 | 0.571 (14) |
| B3 | C0 | 40 | 36 | 0 | 0 | 0 | 0 | 3 | 1 | 0.000 | 0.000 (3) |
| B3 | C2 | 40 | 29 | 0 | 0 | 0 | 3 | 8 | 0 | 0.075 | 0.000 (11) |
| O | C0 | 24 | 8 | 0 | 1 | 0 | 7 | 8 | 0 | 0.292 | 1.000 (15) |
| O | C0i | 23 | 9 | 0 | 1 | 0 | 4 | 9 | 0 | 0.174 | 0.923 (13) |
| O | C1 | 21 | 6 | 0 | 1 | 0 | 6 | 8 | 0 | 0.286 | 0.857 (14) |
| O | C1p | 14 | 4 | 0 | 1 | 0 | 4 | 5 | 0 | 0.286 | 1.000 (9) |
| O | C2 | 25 | 7 | 0 | 1 | 0 | 4 | 13 | 0 | 0.160 | 0.882 (17) |
| O | C3 | 14 | 5 | 0 | 0 | 0 | 4 | 5 | 0 | 0.286 | 1.000 (9) |
| S | C0 | 53 | 44 | 0 | 2 | 0 | 0 | 7 | 0 | 0.000 | 0.000 (7) |
| S | C0i | 53 | 37 | 0 | 4 | 0 | 0 | 12 | 0 | 0.000 | 0.000 (12) |
| S | C1 | 45 | 41 | 0 | 2 | 0 | 0 | 2 | 0 | 0.000 | 0.000 (2) |
| S | C1p | 30 | 27 | 0 | 2 | 0 | 0 | 1 | 0 | 0.000 | 0.000 (1) |
| S | C2 | 52 | 48 | 0 | 2 | 0 | 0 | 2 | 0 | 0.000 | 0.000 (2) |
| S | C3 | 30 | 26 | 0 | 2 | 0 | 0 | 2 | 0 | 0.000 | 0.000 (2) |
| U | C0 | 29 | 25 | 0 | 0 | 0 | 1 | 3 | 0 | 0.034 | 0.750 (4) |
| U | C0i | 28 | 22 | 0 | 0 | 0 | 2 | 4 | 0 | 0.071 | 0.667 (6) |
| U | C1 | 24 | 18 | 0 | 0 | 0 | 0 | 6 | 0 | 0.000 | 0.667 (6) |
| U | C1p | 16 | 13 | 0 | 0 | 0 | 1 | 2 | 0 | 0.062 | 0.667 (3) |
| U | C2 | 29 | 20 | 0 | 1 | 0 | 1 | 7 | 0 | 0.034 | 0.875 (8) |
| U | C3 | 16 | 12 | 0 | 0 | 0 | 2 | 2 | 0 | 0.125 | 0.500 (4) |

## By defect kind (accuracy per condition; C2-C0, C2-C0i, C2-C1)
- A/K1 (tasks 11): C0=0.77, C0i=0.91, C1=0.73, C1p=0.77, C2=0.82, C3=0.77 | C2-C0 +0.045 [-0.150, +0.375]; C2-C0i -0.091 [-0.600, +0.000]; C2-C1 +0.091 [+0.000, +0.375]
- A/K3 (tasks 7): C0=0.57, C0i=0.86, C1=0.79, C1p=0.64, C2=0.36, C3=0.50 | C2-C0 -0.214 -; C2-C0i -0.500 -; C2-C1 -0.429 -
- A/K6 (tasks 12): C0=0.79, C0i=0.67, C1=0.71, C1p=0.75, C2=0.79, C3=0.75 | C2-C0 +0.000 [-0.094, +0.112]; C2-C0i +0.125 [+0.000, +0.500]; C2-C1 +0.083 [+0.000, +0.250]
- B3/Calculation (tasks 7): C0=1.00, C2=0.71 | C2-C0 -0.286 -
- B3/Rule Conflict (tasks 1): C0=0.50, C2=0.00 | C2-C0 -0.500 -
- B3/Statistics (tasks 2): C0=1.00, C2=1.00 | C2-C0 +0.000 -
- B3/none (tasks 10): C0=0.85, C2=0.75 | C2-C0 -0.100 [-0.389, +0.091]
- O/K7 (tasks 2): C0=0.50, C0i=0.50, C1=0.25, C1p=0.25, C2=0.25, C3=0.50 | C2-C0 -0.250 -; C2-C0i -0.250 -; C2-C1 +0.000 -
- O/K8 (tasks 5): C0=0.30, C0i=0.40, C1=0.30, C1p=0.30, C2=0.30, C3=0.30 | C2-C0 +0.000 -; C2-C0i -0.100 -; C2-C1 +0.000 -
- S/K1 (tasks 3): C0=0.67, C0i=0.50, C1=1.00, C1p=1.00, C2=1.00, C3=1.00 | C2-C0 +0.333 -; C2-C0i +0.500 -; C2-C1 +0.000 -
- S/K2 (tasks 1): C0=0.00, C0i=0.00, C1=0.00, C1p=0.00, C2=0.00, C3=0.00 | C2-C0 +0.000 -; C2-C0i +0.000 -; C2-C1 +0.000 -
- S/K3 (tasks 3): C0=0.67, C0i=0.67, C1=1.00, C1p=1.00, C2=1.00, C3=0.83 | C2-C0 +0.333 -; C2-C0i +0.333 -; C2-C1 +0.000 -
- S/K4 (tasks 2): C0=1.00, C0i=1.00, C1=1.00, C1p=1.00, C2=1.00, C3=1.00 | C2-C0 +0.000 -; C2-C0i +0.000 -; C2-C1 +0.000 -
- S/K7 (tasks 2): C0=1.00, C0i=1.00, C1=1.00, C1p=1.00, C2=1.00, C3=1.00 | C2-C0 +0.000 -; C2-C0i +0.000 -; C2-C1 +0.000 -
- S/K8 (tasks 1): C0=1.00, C0i=1.00, C1=1.00, C1p=1.00, C2=1.00, C3=1.00 | C2-C0 +0.000 -; C2-C0i +0.000 -; C2-C1 +0.000 -
- S/ORIG (tasks 3): C0=0.83, C0i=0.67, C1=0.83, C1p=0.83, C2=0.83, C3=0.83 | C2-C0 +0.000 -; C2-C0i +0.167 -; C2-C1 +0.000 -
- U/K4 (tasks 8): C0=0.81, C0i=0.81, C1=0.75, C1p=0.81, C2=0.69, C3=0.75 | C2-C0 -0.125 [-0.375, +0.000]; C2-C0i -0.125 [-0.500, +0.000]; C2-C1 -0.062 [-0.500, +0.094]

## Cost and tokens per condition
| cond | runs | USD total | USD/run | USD/success | tokens in | tokens out | tool calls | turns | latency med s | context tok med | FMT rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C0 | 246 | 0.6818 | 0.00277 | 0.00359 | 7304 | 1177 | 3.6 | 3.0 | 8.8 | 20 | 0.004 |
| C0i | 212 | 0.8367 | 0.00395 | 0.00523 | 7089 | 1293 | 4.0 | 3.1 | 10.0 | 17 | 0.000 |
| C1 | 180 | 0.3007 | 0.00167 | 0.00224 | 7644 | 811 | 1.9 | 1.4 | 5.5 | 640 | 0.000 |
| C1p | 120 | 0.1573 | 0.00131 | 0.00179 | 9679 | 775 | 3.5 | 2.8 | 8.4 | 691 | 0.000 |
| C2 | 251 | 1.5643 | 0.00623 | 0.00864 | 16255 | 1162 | 3.8 | 2.9 | 13.0 | 602 | 0.000 |
| C3 | 120 | 0.1161 | 0.00097 | 0.00137 | 5021 | 718 | 3.2 | 2.9 | 7.8 | 0 | 0.000 |

## C2 auto-repair
{"n_c2_runs": 251, "runs_with_autorepair": 1, "rate": 0.00398406374501992, "total_repairs": 1, "tasks_with_autorepair": 1, "by_group": {"A": 0, "B3": 0, "O": 0, "S": 1, "U": 0}, "by_kind": {"Calculation": 0, "K1": 0, "K2": 0, "K3": 1, "K4": 0, "K6": 0, "K7": 0, "K8": 0, "ORIG": 0, "Rule Conflict": 0, "Statistics": 0, "none": 0}}

## B3 (AnTBench label mode)
| cond | model | n | Wrong recall | Correct F1 | Wrong F1 | macro F1 |
|---|---|---|---|---|---|---|
| C0 | openai:gpt-6-luna | 20 | 1.000 | 1.000 | 1.000 | 1.000 |
| C0 | openrouter:anthropic/claude-haiku-5.5 | 20 | 0.900 | 0.778 | 0.857 | 0.817 |
| C2 | openai:gpt-6-luna | 20 | 0.600 | 0.727 | 0.667 | 0.697 |
| C2 | openrouter:anthropic/claude-haiku-5.5 | 20 | 0.800 | 0.737 | 0.762 | 0.749 |

## Sensitivity (H1 sequence and H2 under exclusions)
- primary: H1a -0.033 [-0.161, +0.067] p=0.7500 rej=False; H1b -0.100 [-0.219, +0.071] p=0.3125 rej=False; H1c -0.033 [-0.135, +0.211] p=0.7500 rej=False | H2 +0.133 [+0.026, +0.333] ni=True
- no_FMT_runs: H1a -0.033 [-0.161, +0.067] p=0.7500 rej=False; H1b -0.100 [-0.219, +0.071] p=0.3125 rej=False; H1c -0.033 [-0.135, +0.211] p=0.7500 rej=False | H2 +0.133 [+0.026, +0.333] ni=True
- no_autorepaired_C2_runs: H1a -0.033 [-0.161, +0.067] p=0.7500 rej=False; H1b -0.100 [-0.219, +0.071] p=0.3125 rej=False; H1c -0.033 [-0.135, +0.211] p=0.7500 rej=False | H2 +0.133 [+0.026, +0.333] ni=True
- no_autorepaired_C2_tasks: H1a -0.033 [-0.161, +0.067] p=0.7500 rej=False; H1b -0.100 [-0.219, +0.071] p=0.3125 rej=False; H1c -0.033 [-0.135, +0.211] p=0.7500 rej=False | H2 +0.133 [+0.026, +0.333] ni=True

## Per model (exploratory, groups A and S)
- openai:gpt-6-luna A: C2-C0 +0.000 [-0.182, +0.286]; C2-C0i -0.133 [-0.269, +0.048]; C2-C1 -0.067 [-0.192, +0.318]
- openai:gpt-6-luna S: C2-C0 +0.133 [+0.000, +0.364]; C2-C0i +0.200 [+0.000, +0.538]; C2-C1 +0.000 [+0.000, +0.000]
- openai:gpt-6.1-sol A: C2-C0 -0.167 -; C2-C0i -0.200 [-0.429, +0.000]
- openai:gpt-6.1-sol S: C2-C0 +0.000 -; C2-C0i +0.000 -
- openrouter:anthropic/claude-haiku-5.5 A: C2-C0 -0.067 [-0.200, +0.000]; C2-C0i -0.067 [-0.188, +0.095]; C2-C1 +0.000 [-0.091, +0.143]
- openrouter:anthropic/claude-haiku-5.5 S: C2-C0 +0.133 [+0.000, +0.357]; C2-C0i +0.200 [+0.053, +0.417]; C2-C1 +0.000 [+0.000, +0.000]
- openrouter:deepseek/deepseek-v4.1-flash A: C2-C0 -0.067 [-0.214, +0.000]; C2-C0i -0.100 [-0.294, +0.074]; C2-C1 -0.033 [-0.182, +0.148]
- openrouter:deepseek/deepseek-v4.1-flash S: C2-C0 +0.067 [+0.000, +0.263]; C2-C0i +0.200 [+0.056, +0.333]; C2-C1 +0.000 [+0.000, +0.000]
