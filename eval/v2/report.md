# eval v2 report

runs 19362, tasks 1011, dataset clusters 215; tasks per group {'A': 283, 'B2': 25, 'B3': 400, 'O': 89, 'S': 126, 'U': 88}; conditions ['C0', 'C0i', 'C1', 'C1p', 'C2', 'C3']; models ['openai:gpt-6-luna', 'openai:gpt-6.1-sol', 'openrouter:anthropic/claude-haiku-5.5', 'openrouter:anthropic/claude-sonnet-5.5', 'openrouter:deepseek/deepseek-v4.1-flash']

## Primary: fixed sequence H1a -> H1b -> H1c (group A, C2 - Cx)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| H1a C2-C0 | 283 | 55 | +0.134 | [+0.096, +0.177] | [+0.101, +0.169] | 0.0001 | tested=True rejected=True
| H1b C2-C0i | 283 | 55 | +0.002 | [-0.038, +0.037] | [-0.032, +0.032] | 0.9639 | tested=True rejected=False
| H1c C2-C1 | 283 | 55 | +0.117 | [+0.077, +0.156] | [+0.084, +0.150] | 0.0001 | tested=False rejected=False

## H2 non-inferiority (group S, C2 - C0, margin -0.05, 95% CI lower bound)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| C2-C0 | 126 | 46 | +0.008 | [-0.019, +0.035] | [-0.015, +0.031] | 0.6774 | non_inferior=True

## H3 equivalence (C2 - C0, 90% CI within +-0.05)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| H3[O] C2-C0 | 89 | 42 | -0.003 | [-0.034, +0.034] | [-0.029, +0.027] | 1.0000 | equivalent=True
| H3[B3] C2-C0 | 400 | 142 | -0.014 | [-0.042, +0.016] | [-0.038, +0.011] | 0.4226 | equivalent=True

## Paired differences by group
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| A C2-C0 | 283 | 55 | +0.134 | [+0.096, +0.177] | [+0.101, +0.169] | 0.0001 |
| A C2-C0i | 283 | 55 | +0.002 | [-0.038, +0.037] | [-0.032, +0.032] | 0.9639 |
| A C2-C1 | 283 | 55 | +0.117 | [+0.077, +0.156] | [+0.084, +0.150] | 0.0001 |
| A C2-C1p | 283 | 55 | +0.110 | [+0.072, +0.149] | [+0.078, +0.144] | 0.0001 |
| A C2-C3 | 283 | 55 | +0.110 | [+0.079, +0.141] | [+0.084, +0.136] | 0.0001 |
| A C3-C0 | 283 | 55 | +0.024 | [-0.002, +0.051] | [+0.002, +0.047] | 0.1011 |
| B2 C2-C0 | 25 | 17 | +0.160 | [-0.062, +0.312] | [-0.028, +0.292] | 0.1629 |
| B2 C2-C0i | 25 | 17 | -0.340 | [-0.510, -0.222] | [-0.479, -0.239] | 0.0002 |
| B2 C2-C1 | 25 | 17 | +0.160 | [-0.073, +0.309] | [-0.030, +0.288] | 0.1664 |
| B2 C2-C1p | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B2 C2-C3 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B2 C3-C0 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C0 | 400 | 142 | -0.014 | [-0.042, +0.016] | [-0.038, +0.011] | 0.4226 |
| B3 C2-C0i | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C1 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C1p | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C2-C3 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| B3 C3-C0 | 0 | 0 | +nan | - | - | - | (n<8, no CI)
| O C2-C0 | 89 | 42 | -0.003 | [-0.034, +0.034] | [-0.029, +0.027] | 1.0000 |
| O C2-C0i | 89 | 42 | -0.059 | [-0.103, -0.022] | [-0.096, -0.027] | 0.0122 |
| O C2-C1 | 89 | 42 | -0.008 | [-0.036, +0.028] | [-0.032, +0.021] | 0.7467 |
| O C2-C1p | 89 | 42 | +0.008 | [-0.022, +0.040] | [-0.017, +0.035] | 0.7655 |
| O C2-C3 | 89 | 42 | -0.014 | [-0.055, +0.022] | [-0.048, +0.016] | 0.5647 |
| O C3-C0 | 89 | 42 | +0.011 | [-0.013, +0.041] | [-0.009, +0.036] | 0.5661 |
| S C2-C0 | 126 | 46 | +0.008 | [-0.019, +0.035] | [-0.015, +0.031] | 0.6774 |
| S C2-C0i | 126 | 46 | +0.020 | [-0.003, +0.057] | [+0.000, +0.050] | 0.2463 |
| S C2-C1 | 126 | 46 | +0.026 | [+0.000, +0.049] | [+0.005, +0.045] | 0.0588 |
| S C2-C1p | 126 | 46 | +0.012 | [-0.018, +0.041] | [-0.013, +0.036] | 0.5060 |
| S C2-C3 | 126 | 46 | +0.008 | [-0.022, +0.035] | [-0.017, +0.030] | 0.6872 |
| S C3-C0 | 126 | 46 | +0.000 | [-0.027, +0.026] | [-0.022, +0.022] | 1.0000 |
| U C2-C0 | 88 | 39 | -0.088 | [-0.143, -0.037] | [-0.133, -0.045] | 0.0058 |
| U C2-C0i | 88 | 39 | -0.185 | [-0.258, -0.120] | [-0.247, -0.130] | 0.0001 |
| U C2-C1 | 88 | 39 | -0.131 | [-0.197, -0.071] | [-0.185, -0.080] | 0.0005 |
| U C2-C1p | 88 | 39 | -0.094 | [-0.143, -0.052] | [-0.134, -0.058] | 0.0009 |
| U C2-C3 | 88 | 39 | -0.082 | [-0.145, -0.033] | [-0.134, -0.040] | 0.0111 |
| U C3-C0 | 88 | 39 | -0.006 | [-0.054, +0.047] | [-0.047, +0.039] | 0.9190 |

## Accuracy (run level, Wilson 95%)
| group | condition | model | runs | tasks | accuracy | Wilson |
|---|---|---|---|---|---|---|
| A | C0 | openai:gpt-6-luna | 566 | 283 | 0.569 | [0.528, 0.609] |
| A | C0 | openai:gpt-6.1-sol | 283 | 283 | 0.551 | [0.493, 0.608] |
| A | C0 | openrouter:anthropic/claude-haiku-5.5 | 566 | 283 | 0.754 | [0.717, 0.788] |
| A | C0 | openrouter:anthropic/claude-sonnet-5.5 | 283 | 283 | 0.866 | [0.821, 0.901] |
| A | C0 | openrouter:deepseek/deepseek-v4.1-flash | 283 | 283 | 0.767 | [0.714, 0.812] |
| A | C0i | openai:gpt-6-luna | 566 | 283 | 0.799 | [0.764, 0.830] |
| A | C0i | openai:gpt-6.1-sol | 283 | 283 | 0.799 | [0.748, 0.841] |
| A | C0i | openrouter:anthropic/claude-haiku-5.5 | 566 | 283 | 0.790 | [0.754, 0.821] |
| A | C0i | openrouter:anthropic/claude-sonnet-5.5 | 283 | 283 | 0.852 | [0.805, 0.888] |
| A | C0i | openrouter:deepseek/deepseek-v4.1-flash | 283 | 283 | 0.795 | [0.744, 0.838] |
| A | C1 | openai:gpt-6-luna | 566 | 283 | 0.595 | [0.554, 0.635] |
| A | C1 | openrouter:anthropic/claude-haiku-5.5 | 566 | 283 | 0.761 | [0.725, 0.795] |
| A | C1 | openrouter:deepseek/deepseek-v4.1-flash | 283 | 283 | 0.721 | [0.666, 0.770] |
| A | C1p | openai:gpt-6-luna | 283 | 283 | 0.615 | [0.557, 0.670] |
| A | C1p | openrouter:anthropic/claude-haiku-5.5 | 283 | 283 | 0.756 | [0.703, 0.803] |
| A | C2 | openai:gpt-6-luna | 566 | 283 | 0.774 | [0.738, 0.806] |
| A | C2 | openai:gpt-6.1-sol | 283 | 283 | 0.756 | [0.703, 0.803] |
| A | C2 | openrouter:anthropic/claude-haiku-5.5 | 566 | 283 | 0.818 | [0.784, 0.848] |
| A | C2 | openrouter:anthropic/claude-sonnet-5.5 | 283 | 283 | 0.866 | [0.821, 0.901] |
| A | C2 | openrouter:deepseek/deepseek-v4.1-flash | 283 | 283 | 0.823 | [0.775, 0.863] |
| A | C3 | openai:gpt-6-luna | 283 | 283 | 0.604 | [0.546, 0.659] |
| A | C3 | openrouter:anthropic/claude-haiku-5.5 | 283 | 283 | 0.767 | [0.714, 0.812] |
| B2 | C0 | openai:gpt-6-luna | 50 | 25 | 0.120 | [0.056, 0.238] |
| B2 | C0 | openrouter:anthropic/claude-haiku-5.5 | 50 | 25 | 0.540 | [0.404, 0.670] |
| B2 | C0i | openai:gpt-6-luna | 50 | 25 | 0.740 | [0.604, 0.841] |
| B2 | C0i | openrouter:anthropic/claude-haiku-5.5 | 50 | 25 | 0.920 | [0.812, 0.968] |
| B2 | C1 | openai:gpt-6-luna | 50 | 25 | 0.140 | [0.070, 0.262] |
| B2 | C1 | openrouter:anthropic/claude-haiku-5.5 | 50 | 25 | 0.520 | [0.385, 0.652] |
| B2 | C2 | openai:gpt-6-luna | 50 | 25 | 0.160 | [0.083, 0.285] |
| B2 | C2 | openrouter:anthropic/claude-haiku-5.5 | 50 | 25 | 0.820 | [0.692, 0.902] |
| B3 | C0 | openai:gpt-6-luna | 400 | 400 | 0.835 | [0.795, 0.868] |
| B3 | C0 | openai:gpt-6.1-sol | 400 | 400 | 0.910 | [0.878, 0.934] |
| B3 | C0 | openrouter:anthropic/claude-haiku-5.5 | 400 | 400 | 0.775 | [0.732, 0.813] |
| B3 | C0 | openrouter:anthropic/claude-sonnet-5.5 | 400 | 400 | 0.907 | [0.875, 0.932] |
| B3 | C2 | openai:gpt-6-luna | 400 | 400 | 0.795 | [0.753, 0.832] |
| B3 | C2 | openai:gpt-6.1-sol | 400 | 400 | 0.907 | [0.875, 0.932] |
| B3 | C2 | openrouter:anthropic/claude-haiku-5.5 | 400 | 400 | 0.787 | [0.745, 0.825] |
| B3 | C2 | openrouter:anthropic/claude-sonnet-5.5 | 400 | 400 | 0.887 | [0.853, 0.915] |
| O | C0 | openai:gpt-6-luna | 178 | 89 | 0.079 | [0.047, 0.128] |
| O | C0 | openrouter:anthropic/claude-haiku-5.5 | 178 | 89 | 0.281 | [0.220, 0.351] |
| O | C0 | openrouter:deepseek/deepseek-v4.1-flash | 89 | 89 | 0.258 | [0.179, 0.358] |
| O | C0i | openai:gpt-6-luna | 178 | 89 | 0.152 | [0.106, 0.212] |
| O | C0i | openrouter:anthropic/claude-haiku-5.5 | 178 | 89 | 0.320 | [0.256, 0.392] |
| O | C0i | openrouter:deepseek/deepseek-v4.1-flash | 89 | 89 | 0.258 | [0.179, 0.358] |
| O | C1 | openai:gpt-6-luna | 178 | 89 | 0.096 | [0.060, 0.148] |
| O | C1 | openrouter:anthropic/claude-haiku-5.5 | 178 | 89 | 0.275 | [0.215, 0.345] |
| O | C1 | openrouter:deepseek/deepseek-v4.1-flash | 89 | 89 | 0.180 | [0.114, 0.272] |
| O | C1p | openai:gpt-6-luna | 89 | 89 | 0.067 | [0.031, 0.139] |
| O | C1p | openrouter:anthropic/claude-haiku-5.5 | 89 | 89 | 0.270 | [0.188, 0.370] |
| O | C2 | openai:gpt-6-luna | 178 | 89 | 0.096 | [0.060, 0.148] |
| O | C2 | openrouter:anthropic/claude-haiku-5.5 | 178 | 89 | 0.258 | [0.200, 0.327] |
| O | C2 | openrouter:deepseek/deepseek-v4.1-flash | 89 | 89 | 0.213 | [0.141, 0.310] |
| O | C3 | openai:gpt-6-luna | 89 | 89 | 0.079 | [0.039, 0.154] |
| O | C3 | openrouter:anthropic/claude-haiku-5.5 | 89 | 89 | 0.303 | [0.218, 0.405] |
| S | C0 | openai:gpt-6-luna | 252 | 126 | 0.921 | [0.881, 0.948] |
| S | C0 | openrouter:anthropic/claude-haiku-5.5 | 252 | 126 | 0.889 | [0.844, 0.922] |
| S | C0 | openrouter:deepseek/deepseek-v4.1-flash | 126 | 126 | 0.881 | [0.813, 0.927] |
| S | C0i | openai:gpt-6-luna | 252 | 126 | 0.897 | [0.853, 0.929] |
| S | C0i | openrouter:anthropic/claude-haiku-5.5 | 252 | 126 | 0.889 | [0.844, 0.922] |
| S | C0i | openrouter:deepseek/deepseek-v4.1-flash | 126 | 126 | 0.921 | [0.860, 0.956] |
| S | C1 | openai:gpt-6-luna | 252 | 126 | 0.897 | [0.853, 0.929] |
| S | C1 | openrouter:anthropic/claude-haiku-5.5 | 252 | 126 | 0.877 | [0.831, 0.912] |
| S | C1 | openrouter:deepseek/deepseek-v4.1-flash | 126 | 126 | 0.921 | [0.860, 0.956] |
| S | C1p | openai:gpt-6-luna | 126 | 126 | 0.905 | [0.841, 0.945] |
| S | C1p | openrouter:anthropic/claude-haiku-5.5 | 126 | 126 | 0.897 | [0.831, 0.939] |
| S | C2 | openai:gpt-6-luna | 252 | 126 | 0.897 | [0.853, 0.929] |
| S | C2 | openrouter:anthropic/claude-haiku-5.5 | 252 | 126 | 0.929 | [0.890, 0.954] |
| S | C2 | openrouter:deepseek/deepseek-v4.1-flash | 126 | 126 | 0.913 | [0.850, 0.951] |
| S | C3 | openai:gpt-6-luna | 126 | 126 | 0.937 | [0.880, 0.967] |
| S | C3 | openrouter:anthropic/claude-haiku-5.5 | 126 | 126 | 0.873 | [0.804, 0.920] |
| U | C0 | openai:gpt-6-luna | 176 | 88 | 0.426 | [0.355, 0.500] |
| U | C0 | openrouter:anthropic/claude-haiku-5.5 | 176 | 88 | 0.574 | [0.500, 0.645] |
| U | C0 | openrouter:deepseek/deepseek-v4.1-flash | 88 | 88 | 0.682 | [0.579, 0.770] |
| U | C0i | openai:gpt-6-luna | 176 | 88 | 0.597 | [0.523, 0.666] |
| U | C0i | openrouter:anthropic/claude-haiku-5.5 | 176 | 88 | 0.597 | [0.523, 0.666] |
| U | C0i | openrouter:deepseek/deepseek-v4.1-flash | 88 | 88 | 0.693 | [0.590, 0.780] |
| U | C1 | openai:gpt-6-luna | 176 | 88 | 0.528 | [0.455, 0.601] |
| U | C1 | openrouter:anthropic/claude-haiku-5.5 | 176 | 88 | 0.557 | [0.483, 0.628] |
| U | C1 | openrouter:deepseek/deepseek-v4.1-flash | 88 | 88 | 0.602 | [0.498, 0.698] |
| U | C1p | openai:gpt-6-luna | 88 | 88 | 0.432 | [0.333, 0.536] |
| U | C1p | openrouter:anthropic/claude-haiku-5.5 | 88 | 88 | 0.580 | [0.475, 0.677] |
| U | C2 | openai:gpt-6-luna | 176 | 88 | 0.426 | [0.355, 0.500] |
| U | C2 | openrouter:anthropic/claude-haiku-5.5 | 176 | 88 | 0.398 | [0.328, 0.471] |
| U | C2 | openrouter:deepseek/deepseek-v4.1-flash | 88 | 88 | 0.455 | [0.355, 0.558] |
| U | C3 | openai:gpt-6-luna | 88 | 88 | 0.432 | [0.333, 0.536] |
| U | C3 | openrouter:anthropic/claude-haiku-5.5 | 88 | 88 | 0.557 | [0.453, 0.656] |

## Outcome categories (runs)
| group | cond | runs | CA | CR | FR | MR | WBC | WF | FMT | WBC rate | naive-match of wrong |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | C0 | 1981 | 1367 | 0 | 101 | 0 | 144 | 360 | 9 | 0.073 | 0.508 (504) |
| A | C0i | 1981 | 1591 | 0 | 62 | 0 | 38 | 282 | 8 | 0.019 | 0.178 (320) |
| A | C1 | 1415 | 972 | 0 | 69 | 0 | 61 | 308 | 5 | 0.043 | 0.501 (369) |
| A | C1p | 566 | 388 | 0 | 25 | 0 | 42 | 111 | 0 | 0.074 | 0.503 (153) |
| A | C2 | 1981 | 1593 | 0 | 38 | 0 | 27 | 321 | 2 | 0.014 | 0.414 (348) |
| A | C3 | 566 | 388 | 0 | 30 | 0 | 47 | 101 | 0 | 0.083 | 0.520 (148) |
| B2 | C0 | 100 | 33 | 0 | 0 | 0 | 39 | 28 | 0 | 0.390 | 1.000 (67) |
| B2 | C0i | 100 | 83 | 0 | 0 | 0 | 3 | 14 | 0 | 0.030 | 1.000 (17) |
| B2 | C1 | 100 | 33 | 0 | 0 | 0 | 35 | 32 | 0 | 0.350 | 1.000 (67) |
| B2 | C2 | 100 | 49 | 0 | 0 | 0 | 9 | 34 | 8 | 0.090 | 1.000 (43) |
| B3 | C0 | 1600 | 1371 | 0 | 21 | 0 | 55 | 140 | 13 | 0.034 | 0.000 (195) |
| B3 | C2 | 1600 | 1351 | 0 | 5 | 0 | 45 | 188 | 11 | 0.028 | 0.000 (233) |
| O | C0 | 445 | 87 | 0 | 8 | 0 | 157 | 191 | 2 | 0.353 | 0.805 (348) |
| O | C0i | 445 | 107 | 0 | 8 | 0 | 117 | 210 | 3 | 0.263 | 0.771 (327) |
| O | C1 | 445 | 82 | 0 | 8 | 0 | 170 | 182 | 3 | 0.382 | 0.787 (352) |
| O | C1p | 178 | 30 | 0 | 3 | 0 | 69 | 75 | 1 | 0.388 | 0.778 (144) |
| O | C2 | 445 | 82 | 0 | 8 | 0 | 65 | 288 | 2 | 0.146 | 0.839 (353) |
| O | C3 | 178 | 34 | 0 | 2 | 0 | 75 | 67 | 0 | 0.421 | 0.803 (142) |
| S | C0 | 630 | 567 | 0 | 24 | 0 | 12 | 26 | 1 | 0.019 | 0.000 (38) |
| S | C0i | 630 | 566 | 0 | 16 | 0 | 12 | 36 | 0 | 0.019 | 0.000 (48) |
| S | C1 | 630 | 563 | 0 | 16 | 0 | 16 | 35 | 0 | 0.025 | 0.000 (51) |
| S | C1p | 252 | 227 | 0 | 8 | 0 | 5 | 12 | 0 | 0.020 | 0.000 (17) |
| S | C2 | 630 | 575 | 0 | 14 | 0 | 4 | 37 | 0 | 0.006 | 0.000 (41) |
| S | C3 | 252 | 228 | 0 | 8 | 0 | 4 | 12 | 0 | 0.016 | 0.000 (16) |
| U | C0 | 440 | 236 | 0 | 18 | 0 | 78 | 106 | 2 | 0.177 | 0.636 (184) |
| U | C0i | 440 | 271 | 0 | 13 | 0 | 19 | 134 | 3 | 0.043 | 0.536 (153) |
| U | C1 | 440 | 244 | 0 | 19 | 0 | 45 | 132 | 0 | 0.102 | 0.616 (177) |
| U | C1p | 176 | 89 | 0 | 7 | 0 | 26 | 54 | 0 | 0.148 | 0.637 (80) |
| U | C2 | 440 | 185 | 0 | 14 | 0 | 10 | 229 | 2 | 0.023 | 0.649 (239) |
| U | C3 | 176 | 87 | 0 | 7 | 0 | 41 | 41 | 0 | 0.233 | 0.634 (82) |

## By defect kind (accuracy per condition; C2-C0, C2-C0i, C2-C1)
- A/K1 (tasks 141): C0=0.50, C0i=0.74, C1=0.48, C1p=0.52, C2=0.73, C3=0.53 | C2-C0 +0.229 [+0.172, +0.286]; C2-C0i -0.014 [-0.068, +0.036]; C2-C1 +0.245 [+0.177, +0.307]
- A/K3 (tasks 9): C0=0.64, C0i=0.92, C1=0.94, C1p=0.56, C2=0.44, C3=0.39 | C2-C0 -0.194 [-0.594, +0.050]; C2-C0i -0.472 [-0.750, -0.139]; C2-C1 -0.500 [-0.722, -0.250]
- A/K6 (tasks 133): C0=0.84, C0i=0.84, C1=0.87, C1p=0.86, C2=0.89, C3=0.87 | C2-C0 +0.056 [+0.029, +0.092]; C2-C0i +0.051 [+0.023, +0.088]; C2-C1 +0.024 [-0.005, +0.059]
- B2/census_placeholder (tasks 6): C0=0.25, C0i=0.88, C1=0.25, C2=0.50 | C2-C0 +0.250 -; C2-C0i -0.375 -; C2-C1 +0.250 -
- B2/census_zero_placeholder (tasks 1): C0=0.00, C0i=0.00, C1=0.00, C2=0.00 | C2-C0 +0.000 -; C2-C0i +0.000 -; C2-C1 +0.000 -
- B2/documented_code (tasks 18): C0=0.38, C0i=0.86, C1=0.38, C2=0.51 | C2-C0 +0.139 [-0.176, +0.312]; C2-C0i -0.347 [-0.569, -0.194]; C2-C1 +0.139 [-0.184, +0.312]
- B3/Calculation (tasks 100): C0=0.78, C2=0.81 | C2-C0 +0.025 [-0.031, +0.083]
- B3/General Knowledge (tasks 20): C0=0.93, C2=0.93 | C2-C0 +0.000 [-0.152, +0.095]
- B3/Row/Col Duplicate (tasks 20): C0=0.72, C2=0.80 | C2-C0 +0.075 [-0.050, +0.250]
- B3/Row/Col Head Name Error (tasks 20): C0=0.72, C2=0.80 | C2-C0 +0.075 [-0.075, +0.214]
- B3/Rule Conflict (tasks 20): C0=0.57, C2=0.70 | C2-C0 +0.125 [+0.028, +0.250]
- B3/Statistics (tasks 20): C0=0.68, C2=0.70 | C2-C0 +0.025 [-0.056, +0.105]
- B3/none (tasks 200): C0=0.86, C2=0.79 | C2-C0 -0.070 [-0.115, -0.025]
- O/K7 (tasks 33): C0=0.42, C0i=0.47, C1=0.45, C1p=0.41, C2=0.44, C3=0.44 | C2-C0 +0.023 [-0.062, +0.105]; C2-C0i -0.030 [-0.112, +0.043]; C2-C1 -0.008 [-0.076, +0.102]
- O/K8 (tasks 56): C0=0.04, C0i=0.10, C1=0.03, C1p=0.03, C2=0.02, C3=0.04 | C2-C0 -0.018 [-0.051, -0.004]; C2-C0i -0.076 [-0.151, -0.032]; C2-C1 -0.009 [-0.048, +0.000]
- S/K1 (tasks 13): C0=0.92, C0i=0.96, C1=0.94, C1p=0.92, C2=0.96, C3=0.92 | C2-C0 +0.038 [-0.083, +0.182]; C2-C0i +0.000 [-0.136, +0.071]; C2-C1 +0.019 [-0.100, +0.135]
- S/K2 (tasks 7): C0=0.86, C0i=0.86, C1=0.82, C1p=0.93, C2=0.86, C3=0.86 | C2-C0 +0.000 -; C2-C0i +0.000 -; C2-C1 +0.036 -
- S/K3 (tasks 8): C0=0.84, C0i=0.97, C1=0.75, C1p=0.88, C2=0.81, C3=0.81 | C2-C0 -0.031 [-0.125, +0.000]; C2-C0i -0.156 [-0.406, +0.000]; C2-C1 +0.062 [+0.000, +0.312]
- S/K4 (tasks 8): C0=0.97, C0i=0.94, C1=1.00, C1p=1.00, C2=1.00, C3=0.94 | C2-C0 +0.031 [+0.000, +0.143]; C2-C0i +0.062 [+0.000, +0.286]; C2-C1 +0.000 [+0.000, +0.000]
- S/K6 (tasks 8): C0=0.88, C0i=0.88, C1=0.88, C1p=0.88, C2=0.91, C3=1.00 | C2-C0 +0.031 [+0.000, +0.154]; C2-C0i +0.031 [+0.000, +0.154]; C2-C1 +0.031 [+0.000, +0.154]
- S/K7 (tasks 8): C0=0.94, C0i=0.94, C1=0.94, C1p=0.94, C2=0.94, C3=0.94 | C2-C0 +0.000 [+0.000, +0.000]; C2-C0i +0.000 [+0.000, +0.000]; C2-C1 +0.000 [+0.000, +0.000]
- S/K8 (tasks 9): C0=0.83, C0i=0.89, C1=0.81, C1p=0.89, C2=0.86, C3=0.83 | C2-C0 +0.028 [-0.056, +0.222]; C2-C0i -0.028 [-0.111, +0.056]; C2-C1 +0.056 [-0.056, +0.222]
- S/ORIG (tasks 65): C0=0.92, C0i=0.87, C1=0.89, C1p=0.88, C2=0.92, C3=0.91 | C2-C0 +0.000 [-0.027, +0.045]; C2-C0i +0.050 [+0.018, +0.105]; C2-C1 +0.023 [+0.000, +0.068]
- U/K3 (tasks 27): C0=0.56, C0i=0.68, C1=0.69, C1p=0.50, C2=0.29, C3=0.46 | C2-C0 -0.269 [-0.365, -0.164]; C2-C0i -0.389 [-0.536, -0.257]; C2-C1 -0.398 [-0.529, -0.290]
- U/K4 (tasks 61): C0=0.48, C0i=0.56, C1=0.48, C1p=0.51, C2=0.47, C3=0.51 | C2-C0 -0.008 [-0.066, +0.036]; C2-C0i -0.094 [-0.173, -0.038]; C2-C1 -0.012 [-0.071, +0.036]

## Cost and tokens per condition
| cond | runs | USD total | USD/run | USD/success | tokens in | tokens out | tool calls | turns | latency med s | context tok med | FMT rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C0 | 5196 | 33.4986 | 0.00645 | 0.00915 | 7262 | 855 | 3.2 | 2.7 | 7.8 | 33 | 0.005 |
| C0i | 3596 | 17.9973 | 0.00500 | 0.00687 | 9549 | 1023 | 4.3 | 3.3 | 9.3 | 24 | 0.004 |
| C1 | 3030 | 6.2538 | 0.00206 | 0.00330 | 14204 | 784 | 2.0 | 1.5 | 5.4 | 1875 | 0.003 |
| C1p | 1172 | 1.8306 | 0.00156 | 0.00249 | 12966 | 790 | 3.6 | 2.8 | 7.5 | 946 | 0.001 |
| C2 | 5196 | 60.8462 | 0.01171 | 0.01587 | 18391 | 913 | 3.5 | 2.8 | 10.0 | 771 | 0.005 |
| C3 | 1172 | 1.1703 | 0.00100 | 0.00159 | 5653 | 688 | 3.1 | 2.7 | 6.8 | 0 | 0.000 |

## C2 auto-repair
{"n_c2_runs": 5184, "runs_with_autorepair": 2, "rate": 0.00038580246913580245, "total_repairs": 2, "tasks_with_autorepair": 2, "by_group": {"A": 0, "B2": 0, "B3": 1, "O": 0, "S": 1, "U": 0}, "by_kind": {"Calculation": 0, "General Knowledge": 0, "K1": 1, "K2": 0, "K3": 0, "K4": 0, "K6": 0, "K7": 0, "K8": 0, "ORIG": 0, "Row/Col Duplicate": 0, "Row/Col Head Name Error": 1, "Rule Conflict": 0, "Statistics": 0, "census_placeholder": 0, "census_zero_placeholder": 0, "documented_code": 0, "none": 0}}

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
- primary: H1a +0.134 [+0.096, +0.177] p=0.0001 rej=True; H1b +0.002 [-0.038, +0.037] p=0.9639 rej=False; H1c +0.117 [+0.077, +0.156] p=0.0001 rej=False | H2 +0.008 [-0.019, +0.035] ni=True
- no_FMT_runs: H1a +0.135 [+0.096, +0.177] p=0.0001 rej=True; H1b +0.002 [-0.038, +0.038] p=0.9673 rej=False; H1c +0.118 [+0.078, +0.157] p=0.0001 rej=False | H2 +0.008 [-0.019, +0.035] ni=True
- no_autorepaired_C2_runs: H1a +0.134 [+0.096, +0.177] p=0.0001 rej=True; H1b +0.002 [-0.038, +0.037] p=0.9639 rej=False; H1c +0.117 [+0.077, +0.156] p=0.0001 rej=False | H2 +0.008 [-0.019, +0.035] ni=True
- no_autorepaired_C2_tasks: H1a +0.134 [+0.096, +0.177] p=0.0001 rej=True; H1b +0.002 [-0.038, +0.037] p=0.9639 rej=False; H1c +0.117 [+0.077, +0.156] p=0.0001 rej=False | H2 +0.008 [-0.019, +0.035] ni=True

## Strong tier (exploratory: sol + Sonnet pooled)
- A: C2-C0 +0.102 [+0.058, +0.140] (n 283); C2-C0i -0.014 [-0.055, +0.020] (n 283)
- B3: C2-C0 -0.011 [-0.028, +0.008] (n 400)

## Per model (exploratory)
- openai:gpt-6-luna A: C2-C0 +0.205 [+0.144, +0.274]; C2-C0i -0.025 [-0.073, +0.019]; C2-C1 +0.178 [+0.121, +0.238]
- openai:gpt-6-luna S: C2-C0 -0.024 [-0.079, +0.012]; C2-C0i +0.000 [-0.032, +0.027]; C2-C1 +0.000 [-0.047, +0.031]
- openai:gpt-6-luna O: C2-C0 +0.017 [-0.006, +0.056]; C2-C0i -0.056 [-0.123, -0.005]; C2-C1 +0.000 [-0.033, +0.033]
- openai:gpt-6-luna B3: C2-C0 -0.040 [-0.079, +0.000]
- openai:gpt-6.1-sol A: C2-C0 +0.205 [+0.136, +0.276]; C2-C0i -0.042 [-0.099, +0.007]
- openai:gpt-6.1-sol S: 
- openai:gpt-6.1-sol O: 
- openai:gpt-6.1-sol B3: C2-C0 -0.003 [-0.022, +0.018]
- openrouter:anthropic/claude-haiku-5.5 A: C2-C0 +0.064 [+0.025, +0.108]; C2-C0i +0.028 [-0.019, +0.078]; C2-C1 +0.057 [+0.014, +0.100]
- openrouter:anthropic/claude-haiku-5.5 S: C2-C0 +0.040 [+0.004, +0.081]; C2-C0i +0.040 [+0.009, +0.093]; C2-C1 +0.052 [+0.014, +0.098]
- openrouter:anthropic/claude-haiku-5.5 O: C2-C0 -0.022 [-0.078, +0.044]; C2-C0i -0.062 [-0.119, -0.011]; C2-C1 -0.017 [-0.071, +0.022]
- openrouter:anthropic/claude-haiku-5.5 B3: C2-C0 +0.013 [-0.028, +0.054]
- openrouter:anthropic/claude-sonnet-5.5 A: C2-C0 +0.000 [-0.043, +0.036]; C2-C0i +0.014 [-0.032, +0.060]
- openrouter:anthropic/claude-sonnet-5.5 S: 
- openrouter:anthropic/claude-sonnet-5.5 O: 
- openrouter:anthropic/claude-sonnet-5.5 B3: C2-C0 -0.020 [-0.043, +0.003]
- openrouter:deepseek/deepseek-v4.1-flash A: C2-C0 +0.057 [+0.007, +0.110]; C2-C0i +0.028 [-0.011, +0.077]; C2-C1 +0.102 [+0.052, +0.164]
- openrouter:deepseek/deepseek-v4.1-flash S: C2-C0 +0.032 [-0.008, +0.089]; C2-C0i -0.008 [-0.051, +0.031]; C2-C1 -0.008 [-0.038, +0.017]
- openrouter:deepseek/deepseek-v4.1-flash O: C2-C0 -0.045 [-0.100, +0.013]; C2-C0i -0.045 [-0.102, +0.000]; C2-C1 +0.034 [-0.032, +0.119]
- openrouter:deepseek/deepseek-v4.1-flash B3: 
