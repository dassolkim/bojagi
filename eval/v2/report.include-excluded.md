# eval v2 report

runs 22658, tasks 1155, dataset clusters 222; tasks per group {'A': 360, 'B2': 45, 'B3': 400, 'O': 100, 'S': 150, 'U': 100}; conditions ['C0', 'C0i', 'C1', 'C1p', 'C2', 'C3']; models ['openai:gpt-6-luna', 'openai:gpt-6.1-sol', 'openrouter:anthropic/claude-haiku-5.5', 'openrouter:anthropic/claude-sonnet-5.5', 'openrouter:deepseek/deepseek-v4.1-flash']

## Primary: fixed sequence H1a -> H1b -> H1c (group A, C2 - Cx)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| H1a C2-C0 | 360 | 55 | +0.129 | [+0.094, +0.166] | [+0.099, +0.159] | 0.0001 | tested=True rejected=True
| H1b C2-C0i | 360 | 55 | +0.002 | [-0.032, +0.033] | [-0.027, +0.028] | 0.9375 | tested=True rejected=False
| H1c C2-C1 | 360 | 55 | +0.108 | [+0.073, +0.140] | [+0.079, +0.136] | 0.0001 | tested=False rejected=False

## H2 non-inferiority (group S, C2 - C0, margin -0.05, 95% CI lower bound)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| C2-C0 | 150 | 49 | +0.008 | [-0.015, +0.033] | [-0.011, +0.028] | 0.5813 | non_inferior=True

## H3 equivalence (C2 - C0, 90% CI within +-0.05)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| H3[O] C2-C0 | 100 | 44 | +0.000 | [-0.032, +0.036] | [-0.027, +0.030] | 1.0000 | equivalent=True
| H3[B3] C2-C0 | 400 | 142 | -0.014 | [-0.042, +0.016] | [-0.038, +0.011] | 0.4226 | equivalent=True

## Paired differences by group
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| A C2-C0 | 360 | 55 | +0.129 | [+0.094, +0.166] | [+0.099, +0.159] | 0.0001 |
| A C2-C0i | 360 | 55 | +0.002 | [-0.032, +0.033] | [-0.027, +0.028] | 0.9375 |
| A C2-C1 | 360 | 55 | +0.108 | [+0.073, +0.140] | [+0.079, +0.136] | 0.0001 |
| A C2-C1p | 360 | 55 | +0.103 | [+0.069, +0.138] | [+0.074, +0.132] | 0.0001 |
| A C2-C3 | 360 | 55 | +0.106 | [+0.079, +0.134] | [+0.084, +0.130] | 0.0001 |
| A C3-C0 | 360 | 55 | +0.023 | [+0.001, +0.044] | [+0.004, +0.041] | 0.0542 |
| B2 C2-C0 | 45 | 24 | +0.161 | [+0.024, +0.256] | [+0.048, +0.244] | 0.0198 |
| B2 C2-C0i | 45 | 24 | -0.244 | [-0.361, -0.131] | [-0.341, -0.150] | 0.0010 |
| B2 C2-C1 | 45 | 24 | +0.167 | [+0.029, +0.261] | [+0.054, +0.250] | 0.0168 |
| B2 C2-C1p | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B2 C2-C3 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B2 C3-C0 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C0 | 400 | 142 | -0.014 | [-0.042, +0.016] | [-0.038, +0.011] | 0.4226 |
| B3 C2-C0i | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C1 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C1p | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C3 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C3-C0 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| O C2-C0 | 100 | 44 | +0.000 | [-0.032, +0.036] | [-0.027, +0.030] | 1.0000 |
| O C2-C0i | 100 | 44 | -0.055 | [-0.092, -0.021] | [-0.086, -0.026] | 0.0084 |
| O C2-C1 | 100 | 44 | -0.005 | [-0.032, +0.032] | [-0.028, +0.025] | 0.8842 |
| O C2-C1p | 100 | 44 | +0.010 | [-0.022, +0.048] | [-0.017, +0.042] | 0.6730 |
| O C2-C3 | 100 | 44 | -0.010 | [-0.049, +0.022] | [-0.042, +0.017] | 0.6825 |
| O C3-C0 | 100 | 44 | +0.010 | [-0.013, +0.040] | [-0.010, +0.035] | 0.5898 |
| S C2-C0 | 150 | 49 | +0.008 | [-0.015, +0.033] | [-0.011, +0.028] | 0.5813 |
| S C2-C0i | 150 | 49 | +0.015 | [-0.007, +0.046] | [-0.005, +0.040] | 0.3310 |
| S C2-C1 | 150 | 49 | +0.022 | [+0.002, +0.043] | [+0.005, +0.040] | 0.0675 |
| S C2-C1p | 150 | 49 | +0.012 | [-0.014, +0.041] | [-0.010, +0.036] | 0.4841 |
| S C2-C3 | 150 | 49 | +0.008 | [-0.017, +0.033] | [-0.013, +0.029] | 0.5956 |
| S C3-C0 | 150 | 49 | +0.000 | [-0.023, +0.023] | [-0.020, +0.019] | 1.0000 |
| U C2-C0 | 100 | 43 | -0.113 | [-0.168, -0.062] | [-0.158, -0.070] | 0.0004 |
| U C2-C0i | 100 | 43 | -0.205 | [-0.280, -0.140] | [-0.268, -0.150] | 0.0001 |
| U C2-C1 | 100 | 43 | -0.145 | [-0.217, -0.089] | [-0.205, -0.098] | 0.0001 |
| U C2-C1p | 100 | 43 | -0.115 | [-0.173, -0.071] | [-0.163, -0.078] | 0.0002 |
| U C2-C3 | 100 | 43 | -0.085 | [-0.143, -0.038] | [-0.134, -0.045] | 0.0037 |
| U C3-C0 | 100 | 43 | -0.028 | [-0.078, +0.025] | [-0.069, +0.017] | 0.3429 |

## Accuracy (run level, Wilson 95%)
| group | condition | model | runs | tasks | accuracy | Wilson |
|---|---|---|---|---|---|---|
| A | C0 | openai:gpt-6-luna | 720 | 360 | 0.610 | [0.574, 0.645] |
| A | C0 | openai:gpt-6.1-sol | 283 | 283 | 0.551 | [0.493, 0.608] |
| A | C0 | openrouter:anthropic/claude-haiku-5.5 | 720 | 360 | 0.781 | [0.749, 0.809] |
| A | C0 | openrouter:anthropic/claude-sonnet-5.5 | 283 | 283 | 0.866 | [0.821, 0.901] |
| A | C0 | openrouter:deepseek/deepseek-v4.1-flash | 360 | 360 | 0.786 | [0.741, 0.825] |
| A | C0i | openai:gpt-6-luna | 720 | 360 | 0.832 | [0.803, 0.857] |
| A | C0i | openai:gpt-6.1-sol | 283 | 283 | 0.799 | [0.748, 0.841] |
| A | C0i | openrouter:anthropic/claude-haiku-5.5 | 720 | 360 | 0.812 | [0.782, 0.839] |
| A | C0i | openrouter:anthropic/claude-sonnet-5.5 | 283 | 283 | 0.852 | [0.805, 0.888] |
| A | C0i | openrouter:deepseek/deepseek-v4.1-flash | 360 | 360 | 0.825 | [0.782, 0.861] |
| A | C1 | openai:gpt-6-luna | 720 | 360 | 0.640 | [0.605, 0.675] |
| A | C1 | openrouter:anthropic/claude-haiku-5.5 | 720 | 360 | 0.792 | [0.760, 0.820] |
| A | C1 | openrouter:deepseek/deepseek-v4.1-flash | 360 | 360 | 0.750 | [0.703, 0.792] |
| A | C1p | openai:gpt-6-luna | 360 | 360 | 0.656 | [0.605, 0.703] |
| A | C1p | openrouter:anthropic/claude-haiku-5.5 | 360 | 360 | 0.786 | [0.741, 0.825] |
| A | C2 | openai:gpt-6-luna | 720 | 360 | 0.806 | [0.775, 0.833] |
| A | C2 | openai:gpt-6.1-sol | 283 | 283 | 0.756 | [0.703, 0.803] |
| A | C2 | openrouter:anthropic/claude-haiku-5.5 | 720 | 360 | 0.843 | [0.815, 0.868] |
| A | C2 | openrouter:anthropic/claude-sonnet-5.5 | 283 | 283 | 0.866 | [0.821, 0.901] |
| A | C2 | openrouter:deepseek/deepseek-v4.1-flash | 360 | 360 | 0.842 | [0.800, 0.876] |
| A | C3 | openai:gpt-6-luna | 360 | 360 | 0.644 | [0.594, 0.692] |
| A | C3 | openrouter:anthropic/claude-haiku-5.5 | 360 | 360 | 0.792 | [0.747, 0.830] |
| B2 | C0 | openai:gpt-6-luna | 90 | 45 | 0.233 | [0.158, 0.331] |
| B2 | C0 | openrouter:anthropic/claude-haiku-5.5 | 90 | 45 | 0.644 | [0.541, 0.736] |
| B2 | C0i | openai:gpt-6-luna | 90 | 45 | 0.778 | [0.682, 0.851] |
| B2 | C0i | openrouter:anthropic/claude-haiku-5.5 | 90 | 45 | 0.911 | [0.834, 0.954] |
| B2 | C1 | openai:gpt-6-luna | 90 | 45 | 0.222 | [0.149, 0.318] |
| B2 | C1 | openrouter:anthropic/claude-haiku-5.5 | 90 | 45 | 0.644 | [0.541, 0.736] |
| B2 | C2 | openai:gpt-6-luna | 90 | 45 | 0.367 | [0.274, 0.470] |
| B2 | C2 | openrouter:anthropic/claude-haiku-5.5 | 90 | 45 | 0.833 | [0.743, 0.896] |
| B3 | C0 | openai:gpt-6-luna | 400 | 400 | 0.835 | [0.795, 0.868] |
| B3 | C0 | openai:gpt-6.1-sol | 400 | 400 | 0.910 | [0.878, 0.934] |
| B3 | C0 | openrouter:anthropic/claude-haiku-5.5 | 400 | 400 | 0.775 | [0.732, 0.813] |
| B3 | C0 | openrouter:anthropic/claude-sonnet-5.5 | 400 | 400 | 0.907 | [0.875, 0.932] |
| B3 | C2 | openai:gpt-6-luna | 400 | 400 | 0.795 | [0.753, 0.832] |
| B3 | C2 | openai:gpt-6.1-sol | 400 | 400 | 0.907 | [0.875, 0.932] |
| B3 | C2 | openrouter:anthropic/claude-haiku-5.5 | 400 | 400 | 0.787 | [0.745, 0.825] |
| B3 | C2 | openrouter:anthropic/claude-sonnet-5.5 | 400 | 400 | 0.887 | [0.853, 0.915] |
| O | C0 | openai:gpt-6-luna | 200 | 100 | 0.080 | [0.050, 0.126] |
| O | C0 | openrouter:anthropic/claude-haiku-5.5 | 200 | 100 | 0.290 | [0.232, 0.356] |
| O | C0 | openrouter:deepseek/deepseek-v4.1-flash | 100 | 100 | 0.250 | [0.175, 0.343] |
| O | C0i | openai:gpt-6-luna | 200 | 100 | 0.165 | [0.120, 0.223] |
| O | C0i | openrouter:anthropic/claude-haiku-5.5 | 200 | 100 | 0.315 | [0.255, 0.382] |
| O | C0i | openrouter:deepseek/deepseek-v4.1-flash | 100 | 100 | 0.270 | [0.193, 0.364] |
| O | C1 | openai:gpt-6-luna | 200 | 100 | 0.105 | [0.070, 0.155] |
| O | C1 | openrouter:anthropic/claude-haiku-5.5 | 200 | 100 | 0.275 | [0.218, 0.341] |
| O | C1 | openrouter:deepseek/deepseek-v4.1-flash | 100 | 100 | 0.170 | [0.109, 0.255] |
| O | C1p | openai:gpt-6-luna | 100 | 100 | 0.070 | [0.034, 0.137] |
| O | C1p | openrouter:anthropic/claude-haiku-5.5 | 100 | 100 | 0.280 | [0.201, 0.375] |
| O | C2 | openai:gpt-6-luna | 200 | 100 | 0.110 | [0.074, 0.161] |
| O | C2 | openrouter:anthropic/claude-haiku-5.5 | 200 | 100 | 0.260 | [0.204, 0.325] |
| O | C2 | openrouter:deepseek/deepseek-v4.1-flash | 100 | 100 | 0.210 | [0.142, 0.300] |
| O | C3 | openai:gpt-6-luna | 100 | 100 | 0.090 | [0.048, 0.162] |
| O | C3 | openrouter:anthropic/claude-haiku-5.5 | 100 | 100 | 0.300 | [0.219, 0.396] |
| S | C0 | openai:gpt-6-luna | 300 | 150 | 0.903 | [0.865, 0.932] |
| S | C0 | openrouter:anthropic/claude-haiku-5.5 | 300 | 150 | 0.877 | [0.835, 0.909] |
| S | C0 | openrouter:deepseek/deepseek-v4.1-flash | 150 | 150 | 0.887 | [0.826, 0.928] |
| S | C0i | openai:gpt-6-luna | 300 | 150 | 0.893 | [0.853, 0.923] |
| S | C0i | openrouter:anthropic/claude-haiku-5.5 | 300 | 150 | 0.873 | [0.831, 0.906] |
| S | C0i | openrouter:deepseek/deepseek-v4.1-flash | 150 | 150 | 0.907 | [0.849, 0.944] |
| S | C1 | openai:gpt-6-luna | 300 | 150 | 0.893 | [0.853, 0.923] |
| S | C1 | openrouter:anthropic/claude-haiku-5.5 | 300 | 150 | 0.860 | [0.816, 0.895] |
| S | C1 | openrouter:deepseek/deepseek-v4.1-flash | 150 | 150 | 0.913 | [0.857, 0.949] |
| S | C1p | openai:gpt-6-luna | 150 | 150 | 0.893 | [0.834, 0.933] |
| S | C1p | openrouter:anthropic/claude-haiku-5.5 | 150 | 150 | 0.880 | [0.818, 0.923] |
| S | C2 | openai:gpt-6-luna | 300 | 150 | 0.883 | [0.842, 0.915] |
| S | C2 | openrouter:anthropic/claude-haiku-5.5 | 300 | 150 | 0.913 | [0.876, 0.940] |
| S | C2 | openrouter:deepseek/deepseek-v4.1-flash | 150 | 150 | 0.907 | [0.849, 0.944] |
| S | C3 | openai:gpt-6-luna | 150 | 150 | 0.920 | [0.865, 0.954] |
| S | C3 | openrouter:anthropic/claude-haiku-5.5 | 150 | 150 | 0.860 | [0.795, 0.907] |
| U | C0 | openai:gpt-6-luna | 200 | 100 | 0.445 | [0.378, 0.514] |
| U | C0 | openrouter:anthropic/claude-haiku-5.5 | 200 | 100 | 0.590 | [0.521, 0.656] |
| U | C0 | openrouter:deepseek/deepseek-v4.1-flash | 100 | 100 | 0.690 | [0.594, 0.772] |
| U | C0i | openai:gpt-6-luna | 200 | 100 | 0.605 | [0.536, 0.670] |
| U | C0i | openrouter:anthropic/claude-haiku-5.5 | 200 | 100 | 0.615 | [0.546, 0.680] |
| U | C0i | openrouter:deepseek/deepseek-v4.1-flash | 100 | 100 | 0.710 | [0.615, 0.790] |
| U | C1 | openai:gpt-6-luna | 200 | 100 | 0.530 | [0.461, 0.598] |
| U | C1 | openrouter:anthropic/claude-haiku-5.5 | 200 | 100 | 0.570 | [0.501, 0.637] |
| U | C1 | openrouter:deepseek/deepseek-v4.1-flash | 100 | 100 | 0.610 | [0.512, 0.700] |
| U | C1p | openai:gpt-6-luna | 100 | 100 | 0.450 | [0.356, 0.548] |
| U | C1p | openrouter:anthropic/claude-haiku-5.5 | 100 | 100 | 0.590 | [0.492, 0.681] |
| U | C2 | openai:gpt-6-luna | 200 | 100 | 0.415 | [0.349, 0.484] |
| U | C2 | openrouter:anthropic/claude-haiku-5.5 | 200 | 100 | 0.395 | [0.330, 0.464] |
| U | C2 | openrouter:deepseek/deepseek-v4.1-flash | 100 | 100 | 0.440 | [0.347, 0.538] |
| U | C3 | openai:gpt-6-luna | 100 | 100 | 0.430 | [0.337, 0.528] |
| U | C3 | openrouter:anthropic/claude-haiku-5.5 | 100 | 100 | 0.550 | [0.452, 0.644] |

## Outcome categories (runs)
| group | cond | runs | CA | CR | FR | MR | WBC | WF | FMT | WBC rate | naive-match of wrong |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | C0 | 2366 | 1685 | 0 | 104 | 0 | 166 | 399 | 12 | 0.070 | 0.519 (565) |
| A | C0i | 2366 | 1948 | 0 | 62 | 0 | 39 | 309 | 8 | 0.016 | 0.172 (348) |
| A | C1 | 1800 | 1301 | 0 | 69 | 0 | 76 | 349 | 5 | 0.042 | 0.515 (425) |
| A | C1p | 720 | 519 | 0 | 25 | 0 | 50 | 126 | 0 | 0.069 | 0.506 (176) |
| A | C2 | 2366 | 1949 | 0 | 38 | 0 | 28 | 348 | 3 | 0.012 | 0.420 (376) |
| A | C3 | 720 | 517 | 0 | 31 | 0 | 58 | 114 | 0 | 0.081 | 0.535 (172) |
| B2 | C0 | 180 | 79 | 0 | 0 | 0 | 59 | 42 | 0 | 0.328 | 0.990 (101) |
| B2 | C0i | 180 | 152 | 0 | 0 | 0 | 3 | 25 | 0 | 0.017 | 0.857 (28) |
| B2 | C1 | 180 | 78 | 0 | 0 | 0 | 49 | 53 | 0 | 0.272 | 1.000 (102) |
| B2 | C2 | 180 | 108 | 0 | 0 | 0 | 15 | 49 | 8 | 0.083 | 1.000 (64) |
| B3 | C0 | 1600 | 1371 | 0 | 21 | 0 | 55 | 140 | 13 | 0.034 | 0.000 (195) |
| B3 | C2 | 1600 | 1351 | 0 | 5 | 0 | 45 | 188 | 11 | 0.028 | 0.000 (233) |
| O | C0 | 500 | 99 | 0 | 9 | 0 | 178 | 211 | 3 | 0.356 | 0.817 (389) |
| O | C0i | 500 | 123 | 0 | 10 | 0 | 127 | 235 | 5 | 0.254 | 0.773 (362) |
| O | C1 | 500 | 93 | 0 | 8 | 0 | 190 | 205 | 4 | 0.380 | 0.803 (395) |
| O | C1p | 200 | 35 | 0 | 4 | 0 | 78 | 82 | 1 | 0.390 | 0.794 (160) |
| O | C2 | 500 | 95 | 0 | 9 | 0 | 71 | 321 | 4 | 0.142 | 0.849 (392) |
| O | C3 | 200 | 39 | 0 | 3 | 0 | 82 | 76 | 0 | 0.410 | 0.823 (158) |
| S | C0 | 750 | 667 | 0 | 28 | 0 | 17 | 37 | 1 | 0.023 | 0.000 (54) |
| S | C0i | 750 | 666 | 0 | 20 | 0 | 12 | 51 | 1 | 0.016 | 0.000 (63) |
| S | C1 | 750 | 663 | 0 | 21 | 0 | 18 | 48 | 0 | 0.024 | 0.000 (66) |
| S | C1p | 300 | 266 | 0 | 10 | 0 | 7 | 17 | 0 | 0.023 | 0.000 (24) |
| S | C2 | 750 | 675 | 0 | 18 | 0 | 5 | 52 | 0 | 0.007 | 0.000 (57) |
| S | C3 | 300 | 267 | 0 | 10 | 0 | 5 | 18 | 0 | 0.017 | 0.000 (23) |
| U | C0 | 500 | 276 | 0 | 18 | 0 | 88 | 115 | 3 | 0.176 | 0.640 (203) |
| U | C0i | 500 | 315 | 0 | 13 | 0 | 26 | 143 | 3 | 0.052 | 0.538 (169) |
| U | C1 | 500 | 281 | 0 | 19 | 0 | 54 | 146 | 0 | 0.108 | 0.605 (200) |
| U | C1p | 200 | 104 | 0 | 7 | 0 | 30 | 59 | 0 | 0.150 | 0.640 (89) |
| U | C2 | 500 | 206 | 0 | 14 | 0 | 11 | 267 | 2 | 0.022 | 0.669 (278) |
| U | C3 | 200 | 98 | 0 | 7 | 0 | 48 | 47 | 0 | 0.240 | 0.653 (95) |

## By defect kind (accuracy per condition; C2-C0, C2-C0i, C2-C1)
- A/K1 (tasks 172): C0=0.53, C0i=0.77, C1=0.53, C1p=0.56, C2=0.76, C3=0.57 | C2-C0 +0.230 [+0.175, +0.286]; C2-C0i -0.009 [-0.058, +0.035]; C2-C1 +0.234 [+0.177, +0.293]
- A/K3 (tasks 11): C0=0.64, C0i=0.93, C1=0.95, C1p=0.59, C2=0.45, C3=0.32 | C2-C0 -0.182 [-0.550, +0.021]; C2-C0i -0.477 [-0.725, -0.146]; C2-C1 -0.500 [-0.700, -0.312]
- A/K6 (tasks 177): C0=0.86, C0i=0.87, C1=0.88, C1p=0.88, C2=0.91, C3=0.88 | C2-C0 +0.051 [+0.027, +0.081]; C2-C0i +0.042 [+0.020, +0.071]; C2-C1 +0.024 [+0.001, +0.049]
- B2/census_placeholder (tasks 7): C0=0.29, C0i=0.89, C1=0.29, C2=0.57 | C2-C0 +0.286 -; C2-C0i -0.321 -; C2-C1 +0.286 -
- B2/census_zero_placeholder (tasks 2): C0=0.00, C0i=0.00, C1=0.00, C2=0.00 | C2-C0 +0.000 -; C2-C0i +0.000 -; C2-C1 +0.000 -
- B2/documented_code (tasks 36): C0=0.49, C0i=0.88, C1=0.49, C2=0.64 | C2-C0 +0.146 [-0.021, +0.250]; C2-C0i -0.243 [-0.388, -0.100]; C2-C1 +0.153 [-0.014, +0.257]
- B3/Calculation (tasks 100): C0=0.78, C2=0.81 | C2-C0 +0.025 [-0.031, +0.083]
- B3/General Knowledge (tasks 20): C0=0.93, C2=0.93 | C2-C0 +0.000 [-0.152, +0.095]
- B3/Row/Col Duplicate (tasks 20): C0=0.72, C2=0.80 | C2-C0 +0.075 [-0.050, +0.250]
- B3/Row/Col Head Name Error (tasks 20): C0=0.72, C2=0.80 | C2-C0 +0.075 [-0.075, +0.214]
- B3/Rule Conflict (tasks 20): C0=0.57, C2=0.70 | C2-C0 +0.125 [+0.028, +0.250]
- B3/Statistics (tasks 20): C0=0.68, C2=0.70 | C2-C0 +0.025 [-0.056, +0.105]
- B3/none (tasks 200): C0=0.86, C2=0.79 | C2-C0 -0.070 [-0.115, -0.025]
- O/K7 (tasks 37): C0=0.41, C0i=0.47, C1=0.44, C1p=0.41, C2=0.44, C3=0.43 | C2-C0 +0.027 [-0.061, +0.109]; C2-C0i -0.034 [-0.106, +0.032]; C2-C1 +0.000 [-0.068, +0.097]
- O/K8 (tasks 63): C0=0.05, C0i=0.10, C1=0.04, C1p=0.04, C2=0.04, C3=0.06 | C2-C0 -0.016 [-0.047, -0.004]; C2-C0i -0.067 [-0.136, -0.028]; C2-C1 -0.008 [-0.044, +0.000]
- S/K1 (tasks 15): C0=0.93, C0i=0.97, C1=0.93, C1p=0.93, C2=0.95, C3=0.93 | C2-C0 +0.017 [-0.096, +0.146]; C2-C0i -0.017 [-0.135, +0.054]; C2-C1 +0.017 [-0.083, +0.115]
- S/K2 (tasks 10): C0=0.80, C0i=0.80, C1=0.78, C1p=0.85, C2=0.80, C3=0.80 | C2-C0 +0.000 [-0.075, +0.075]; C2-C0i +0.000 [+0.000, +0.000]; C2-C1 +0.025 [+0.000, +0.125]
- S/K3 (tasks 10): C0=0.78, C0i=0.88, C1=0.70, C1p=0.80, C2=0.75, C3=0.75 | C2-C0 -0.025 [-0.125, +0.000]; C2-C0i -0.125 [-0.350, +0.000]; C2-C1 +0.050 [+0.000, +0.250]
- S/K4 (tasks 10): C0=0.93, C0i=0.95, C1=1.00, C1p=0.95, C2=0.95, C3=0.90 | C2-C0 +0.025 [+0.000, +0.125]; C2-C0i +0.000 [-0.125, +0.150]; C2-C1 -0.050 [-0.182, +0.000]
- S/K6 (tasks 10): C0=0.90, C0i=0.90, C1=0.90, C1p=0.90, C2=0.93, C3=1.00 | C2-C0 +0.025 [+0.000, +0.077]; C2-C0i +0.025 [+0.000, +0.077]; C2-C1 +0.025 [+0.000, +0.077]
- S/K7 (tasks 10): C0=0.95, C0i=0.95, C1=0.95, C1p=0.95, C2=0.95, C3=0.95 | C2-C0 +0.000 [+0.000, +0.000]; C2-C0i +0.000 [+0.000, +0.000]; C2-C1 +0.000 [+0.000, +0.000]
- S/K8 (tasks 10): C0=0.85, C0i=0.90, C1=0.82, C1p=0.90, C2=0.88, C3=0.85 | C2-C0 +0.025 [-0.050, +0.200]; C2-C0i -0.025 [-0.100, +0.050]; C2-C1 +0.050 [-0.050, +0.200]
- S/ORIG (tasks 75): C0=0.90, C0i=0.86, C1=0.88, C1p=0.87, C2=0.91, C3=0.89 | C2-C0 +0.007 [-0.019, +0.044]; C2-C0i +0.050 [+0.020, +0.099]; C2-C1 +0.027 [+0.002, +0.067]
- U/K3 (tasks 33): C0=0.59, C0i=0.72, C1=0.72, C1p=0.55, C2=0.27, C3=0.44 | C2-C0 -0.318 [-0.408, -0.218]; C2-C0i -0.447 [-0.595, -0.300]; C2-C1 -0.447 [-0.583, -0.325]
- U/K4 (tasks 67): C0=0.48, C0i=0.56, C1=0.47, C1p=0.51, C2=0.47, C3=0.51 | C2-C0 -0.011 [-0.067, +0.031]; C2-C0i -0.086 [-0.163, -0.037]; C2-C1 +0.004 [-0.054, +0.062]

## Cost and tokens per condition
| cond | runs | USD total | USD/run | USD/success | tokens in | tokens out | tool calls | turns | latency med s | context tok med | FMT rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C0 | 5896 | 34.6208 | 0.00587 | 0.00829 | 7442 | 866 | 3.3 | 2.7 | 7.7 | 27 | 0.005 |
| C0i | 4296 | 19.3495 | 0.00450 | 0.00604 | 9784 | 1041 | 4.3 | 3.3 | 9.3 | 24 | 0.004 |
| C1 | 3730 | 7.5758 | 0.00203 | 0.00314 | 14025 | 765 | 2.0 | 1.5 | 5.3 | 1901 | 0.002 |
| C1p | 1420 | 2.2097 | 0.00156 | 0.00239 | 12943 | 784 | 3.6 | 2.8 | 7.5 | 946 | 0.001 |
| C2 | 5896 | 62.4939 | 0.01060 | 0.01426 | 18296 | 922 | 3.5 | 2.8 | 9.7 | 782 | 0.005 |
| C3 | 1420 | 1.4323 | 0.00101 | 0.00156 | 5720 | 695 | 3.1 | 2.8 | 6.8 | 0 | 0.000 |

## C2 auto-repair
{"n_c2_runs": 5884, "runs_with_autorepair": 2, "rate": 0.0003399048266485384, "total_repairs": 2, "tasks_with_autorepair": 2, "by_group": {"A": 0, "B2": 0, "B3": 1, "O": 0, "S": 1, "U": 0}, "by_kind": {"Calculation": 0, "General Knowledge": 0, "K1": 1, "K2": 0, "K3": 0, "K4": 0, "K6": 0, "K7": 0, "K8": 0, "ORIG": 0, "Row/Col Duplicate": 0, "Row/Col Head Name Error": 1, "Rule Conflict": 0, "Statistics": 0, "census_placeholder": 0, "census_zero_placeholder": 0, "documented_code": 0, "none": 0}}

## B3 (AnTBench label mode)
| cond | model | n | Wrong recall | Correct F1 | Wrong F1 | macro F1 |
|---|---|---|---|---|---|---|
| C0 | openai:gpt-6-luna | 400 | 0.825 | 0.837 | 0.833 | 0.835 |
| C0 | openai:gpt-6.1-sol | 400 | 0.920 | 0.909 | 0.911 | 0.910 |
| C0 | openrouter:anthropic/claude-haiku-5.5 | 400 | 0.680 | 0.837 | 0.777 | 0.807 |
| C0 | openrouter:anthropic/claude-sonnet-5.5 | 400 | 0.865 | 0.911 | 0.903 | 0.907 |
| C2 | openai:gpt-6-luna | 400 | 0.835 | 0.786 | 0.805 | 0.796 |
| C2 | openai:gpt-6.1-sol | 400 | 0.900 | 0.908 | 0.909 | 0.909 |
| C2 | openrouter:anthropic/claude-haiku-5.5 | 400 | 0.755 | 0.802 | 0.797 | 0.799 |
| C2 | openrouter:anthropic/claude-sonnet-5.5 | 400 | 0.850 | 0.894 | 0.885 | 0.890 |

## Sensitivity (H1 sequence and H2 under exclusions)
- primary: H1a +0.129 [+0.094, +0.166] p=0.0001 rej=True; H1b +0.002 [-0.032, +0.033] p=0.9375 rej=False; H1c +0.108 [+0.073, +0.140] p=0.0001 rej=False | H2 +0.008 [-0.015, +0.033] ni=True
- no_FMT_runs: H1a +0.130 [+0.095, +0.166] p=0.0001 rej=True; H1b +0.002 [-0.032, +0.034] p=0.9357 rej=False; H1c +0.109 [+0.074, +0.141] p=0.0001 rej=False | H2 +0.008 [-0.015, +0.033] ni=True
- no_autorepaired_C2_runs: H1a +0.129 [+0.094, +0.166] p=0.0001 rej=True; H1b +0.002 [-0.032, +0.033] p=0.9375 rej=False; H1c +0.108 [+0.073, +0.140] p=0.0001 rej=False | H2 +0.008 [-0.015, +0.033] ni=True
- no_autorepaired_C2_tasks: H1a +0.129 [+0.094, +0.166] p=0.0001 rej=True; H1b +0.002 [-0.032, +0.033] p=0.9375 rej=False; H1c +0.108 [+0.073, +0.140] p=0.0001 rej=False | H2 +0.008 [-0.015, +0.033] ni=True

## Strong tier (exploratory: sol + Sonnet pooled)
- A: C2-C0 +0.102 [+0.058, +0.140] (n 283); C2-C0i -0.014 [-0.055, +0.020] (n 283)
- B3: C2-C0 -0.011 [-0.028, +0.008] (n 400)

## Per model (exploratory)
- openai:gpt-6-luna A: C2-C0 +0.196 [+0.142, +0.255]; C2-C0i -0.026 [-0.066, +0.011]; C2-C1 +0.165 [+0.117, +0.216]
- openai:gpt-6-luna S: C2-C0 -0.020 [-0.065, +0.010]; C2-C0i -0.010 [-0.041, +0.016]; C2-C1 -0.010 [-0.051, +0.020]
- openai:gpt-6-luna O: C2-C0 +0.030 [+0.005, +0.076]; C2-C0i -0.055 [-0.114, -0.005]; C2-C1 +0.005 [-0.027, +0.047]
- openai:gpt-6-luna B3: C2-C0 -0.040 [-0.079, +0.000]
- openai:gpt-6.1-sol A: C2-C0 +0.205 [+0.136, +0.276]; C2-C0i -0.042 [-0.099, +0.007]
- openai:gpt-6.1-sol S: 
- openai:gpt-6.1-sol O: 
- openai:gpt-6.1-sol B3: C2-C0 -0.003 [-0.022, +0.018]
- openrouter:anthropic/claude-haiku-5.5 A: C2-C0 +0.062 [+0.029, +0.101]; C2-C0i +0.031 [-0.010, +0.074]; C2-C1 +0.051 [+0.016, +0.088]
- openrouter:anthropic/claude-haiku-5.5 S: C2-C0 +0.037 [+0.006, +0.071]; C2-C0i +0.040 [+0.013, +0.088]; C2-C1 +0.053 [+0.020, +0.094]
- openrouter:anthropic/claude-haiku-5.5 O: C2-C0 -0.030 [-0.082, +0.032]; C2-C0i -0.055 [-0.105, -0.011]; C2-C1 -0.015 [-0.064, +0.020]
- openrouter:anthropic/claude-haiku-5.5 B3: C2-C0 +0.013 [-0.028, +0.054]
- openrouter:anthropic/claude-sonnet-5.5 A: C2-C0 +0.000 [-0.043, +0.036]; C2-C0i +0.014 [-0.032, +0.060]
- openrouter:anthropic/claude-sonnet-5.5 S: 
- openrouter:anthropic/claude-sonnet-5.5 O: 
- openrouter:anthropic/claude-sonnet-5.5 B3: C2-C0 -0.020 [-0.043, +0.003]
- openrouter:deepseek/deepseek-v4.1-flash A: C2-C0 +0.056 [+0.013, +0.102]; C2-C0i +0.017 [-0.018, +0.056]; C2-C1 +0.092 [+0.044, +0.145]
- openrouter:deepseek/deepseek-v4.1-flash S: C2-C0 +0.020 [-0.018, +0.069]; C2-C0i +0.000 [-0.044, +0.039]; C2-C1 -0.007 [-0.037, +0.022]
- openrouter:deepseek/deepseek-v4.1-flash O: C2-C0 -0.040 [-0.089, +0.011]; C2-C0i -0.060 [-0.126, -0.010]; C2-C1 +0.040 [-0.019, +0.119]
- openrouter:deepseek/deepseek-v4.1-flash B3: 
