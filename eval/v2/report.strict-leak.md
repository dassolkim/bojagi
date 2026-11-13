# eval v2 report

runs 17280, tasks 934, dataset clusters 215; tasks per group {'A': 244, 'B2': 25, 'B3': 400, 'O': 85, 'S': 103, 'U': 77}; conditions ['C0', 'C0i', 'C1', 'C1p', 'C2', 'C3']; models ['openai:gpt-6-luna', 'openai:gpt-6.1-sol', 'openrouter:anthropic/claude-haiku-5.5', 'openrouter:anthropic/claude-sonnet-5.5', 'openrouter:deepseek/deepseek-v4.1-flash']

## Primary: fixed sequence H1a -> H1b -> H1c (group A, C2 - Cx)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| H1a C2-C0 | 244 | 54 | +0.144 | [+0.101, +0.189] | [+0.108, +0.182] | 0.0001 | tested=True rejected=True
| H1b C2-C0i | 244 | 54 | +0.001 | [-0.044, +0.039] | [-0.036, +0.033] | 1.0000 | tested=True rejected=False
| H1c C2-C1 | 244 | 54 | +0.127 | [+0.081, +0.169] | [+0.088, +0.162] | 0.0001 | tested=False rejected=False

## H2 non-inferiority (group S, C2 - C0, margin -0.05, 95% CI lower bound)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| C2-C0 | 103 | 43 | +0.002 | [-0.029, +0.035] | [-0.024, +0.029] | 1.0000 | non_inferior=True

## H3 equivalence (C2 - C0, 90% CI within +-0.05)
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| H3[O] C2-C0 | 85 | 42 | -0.009 | [-0.040, +0.031] | [-0.035, +0.024] | 0.7506 | equivalent=True
| H3[B3] C2-C0 | 400 | 142 | -0.014 | [-0.042, +0.016] | [-0.038, +0.011] | 0.4226 | equivalent=True

## Paired differences by group
| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |
|---|---|---|---|---|---|---|
| A C2-C0 | 244 | 54 | +0.144 | [+0.101, +0.189] | [+0.108, +0.182] | 0.0001 |
| A C2-C0i | 244 | 54 | +0.001 | [-0.044, +0.039] | [-0.036, +0.033] | 1.0000 |
| A C2-C1 | 244 | 54 | +0.127 | [+0.081, +0.169] | [+0.088, +0.162] | 0.0001 |
| A C2-C1p | 244 | 54 | +0.115 | [+0.074, +0.156] | [+0.081, +0.150] | 0.0001 |
| A C2-C3 | 244 | 54 | +0.117 | [+0.082, +0.150] | [+0.088, +0.145] | 0.0001 |
| A C3-C0 | 244 | 54 | +0.028 | [-0.003, +0.058] | [+0.002, +0.053] | 0.1010 |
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
| O C2-C0 | 85 | 42 | -0.009 | [-0.040, +0.031] | [-0.035, +0.024] | 0.7506 |
| O C2-C0i | 85 | 42 | -0.050 | [-0.089, -0.014] | [-0.083, -0.020] | 0.0203 |
| O C2-C1 | 85 | 42 | -0.015 | [-0.041, +0.026] | [-0.037, +0.018] | 0.5252 |
| O C2-C1p | 85 | 42 | +0.003 | [-0.026, +0.032] | [-0.021, +0.028] | 1.0000 |
| O C2-C3 | 85 | 42 | -0.021 | [-0.063, +0.010] | [-0.056, +0.006] | 0.3577 |
| O C3-C0 | 85 | 42 | +0.012 | [-0.014, +0.042] | [-0.010, +0.037] | 0.5661 |
| S C2-C0 | 103 | 43 | +0.002 | [-0.029, +0.035] | [-0.024, +0.029] | 1.0000 |
| S C2-C0i | 103 | 43 | +0.022 | [-0.007, +0.067] | [-0.002, +0.059] | 0.3069 |
| S C2-C1 | 103 | 43 | +0.022 | [-0.005, +0.050] | [+0.000, +0.045] | 0.1888 |
| S C2-C1p | 103 | 43 | +0.017 | [-0.019, +0.053] | [-0.013, +0.048] | 0.4339 |
| S C2-C3 | 103 | 43 | +0.007 | [-0.027, +0.038] | [-0.022, +0.033] | 0.7754 |
| S C3-C0 | 103 | 43 | -0.005 | [-0.035, +0.026] | [-0.030, +0.021] | 0.8844 |
| U C2-C0 | 77 | 38 | -0.097 | [-0.160, -0.038] | [-0.149, -0.049] | 0.0053 |
| U C2-C0i | 77 | 38 | -0.205 | [-0.286, -0.135] | [-0.273, -0.145] | 0.0001 |
| U C2-C1 | 77 | 38 | -0.140 | [-0.216, -0.076] | [-0.202, -0.085] | 0.0006 |
| U C2-C1p | 77 | 38 | -0.101 | [-0.158, -0.055] | [-0.148, -0.062] | 0.0006 |
| U C2-C3 | 77 | 38 | -0.081 | [-0.140, -0.031] | [-0.130, -0.039] | 0.0127 |
| U C3-C0 | 77 | 38 | -0.016 | [-0.071, +0.031] | [-0.062, +0.024] | 0.6241 |

## Accuracy (run level, Wilson 95%)
| group | condition | model | runs | tasks | accuracy | Wilson |
|---|---|---|---|---|---|---|
| A | C0 | openai:gpt-6-luna | 488 | 244 | 0.549 | [0.505, 0.593] |
| A | C0 | openai:gpt-6.1-sol | 244 | 244 | 0.541 | [0.478, 0.602] |
| A | C0 | openrouter:anthropic/claude-haiku-5.5 | 488 | 244 | 0.740 | [0.699, 0.777] |
| A | C0 | openrouter:anthropic/claude-sonnet-5.5 | 244 | 244 | 0.865 | [0.816, 0.902] |
| A | C0 | openrouter:deepseek/deepseek-v4.1-flash | 244 | 244 | 0.758 | [0.701, 0.808] |
| A | C0i | openai:gpt-6-luna | 488 | 244 | 0.799 | [0.761, 0.832] |
| A | C0i | openai:gpt-6.1-sol | 244 | 244 | 0.791 | [0.736, 0.837] |
| A | C0i | openrouter:anthropic/claude-haiku-5.5 | 488 | 244 | 0.777 | [0.738, 0.811] |
| A | C0i | openrouter:anthropic/claude-sonnet-5.5 | 244 | 244 | 0.848 | [0.798, 0.888] |
| A | C0i | openrouter:deepseek/deepseek-v4.1-flash | 244 | 244 | 0.787 | [0.731, 0.834] |
| A | C1 | openai:gpt-6-luna | 488 | 244 | 0.580 | [0.536, 0.623] |
| A | C1 | openrouter:anthropic/claude-haiku-5.5 | 488 | 244 | 0.744 | [0.703, 0.781] |
| A | C1 | openrouter:deepseek/deepseek-v4.1-flash | 244 | 244 | 0.709 | [0.649, 0.762] |
| A | C1p | openai:gpt-6-luna | 244 | 244 | 0.607 | [0.544, 0.666] |
| A | C1p | openrouter:anthropic/claude-haiku-5.5 | 244 | 244 | 0.742 | [0.683, 0.793] |
| A | C2 | openai:gpt-6-luna | 488 | 244 | 0.766 | [0.727, 0.802] |
| A | C2 | openai:gpt-6.1-sol | 244 | 244 | 0.746 | [0.688, 0.796] |
| A | C2 | openrouter:anthropic/claude-haiku-5.5 | 488 | 244 | 0.811 | [0.774, 0.844] |
| A | C2 | openrouter:anthropic/claude-sonnet-5.5 | 244 | 244 | 0.865 | [0.816, 0.902] |
| A | C2 | openrouter:deepseek/deepseek-v4.1-flash | 244 | 244 | 0.820 | [0.767, 0.863] |
| A | C3 | openai:gpt-6-luna | 244 | 244 | 0.586 | [0.523, 0.646] |
| A | C3 | openrouter:anthropic/claude-haiku-5.5 | 244 | 244 | 0.758 | [0.701, 0.808] |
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
| O | C0 | openai:gpt-6-luna | 170 | 85 | 0.082 | [0.050, 0.133] |
| O | C0 | openrouter:anthropic/claude-haiku-5.5 | 170 | 85 | 0.282 | [0.220, 0.354] |
| O | C0 | openrouter:deepseek/deepseek-v4.1-flash | 85 | 85 | 0.235 | [0.158, 0.336] |
| O | C0i | openai:gpt-6-luna | 170 | 85 | 0.129 | [0.087, 0.188] |
| O | C0i | openrouter:anthropic/claude-haiku-5.5 | 170 | 85 | 0.318 | [0.252, 0.391] |
| O | C0i | openrouter:deepseek/deepseek-v4.1-flash | 85 | 85 | 0.247 | [0.168, 0.348] |
| O | C1 | openai:gpt-6-luna | 170 | 85 | 0.100 | [0.063, 0.154] |
| O | C1 | openrouter:anthropic/claude-haiku-5.5 | 170 | 85 | 0.276 | [0.215, 0.348] |
| O | C1 | openrouter:deepseek/deepseek-v4.1-flash | 85 | 85 | 0.188 | [0.119, 0.284] |
| O | C1p | openai:gpt-6-luna | 85 | 85 | 0.071 | [0.033, 0.146] |
| O | C1p | openrouter:anthropic/claude-haiku-5.5 | 85 | 85 | 0.271 | [0.188, 0.373] |
| O | C2 | openai:gpt-6-luna | 170 | 85 | 0.100 | [0.063, 0.154] |
| O | C2 | openrouter:anthropic/claude-haiku-5.5 | 170 | 85 | 0.247 | [0.188, 0.317] |
| O | C2 | openrouter:deepseek/deepseek-v4.1-flash | 85 | 85 | 0.212 | [0.138, 0.310] |
| O | C3 | openai:gpt-6-luna | 85 | 85 | 0.082 | [0.040, 0.160] |
| O | C3 | openrouter:anthropic/claude-haiku-5.5 | 85 | 85 | 0.306 | [0.218, 0.410] |
| S | C0 | openai:gpt-6-luna | 206 | 103 | 0.932 | [0.889, 0.959] |
| S | C0 | openrouter:anthropic/claude-haiku-5.5 | 206 | 103 | 0.893 | [0.844, 0.928] |
| S | C0 | openrouter:deepseek/deepseek-v4.1-flash | 103 | 103 | 0.883 | [0.807, 0.932] |
| S | C0i | openai:gpt-6-luna | 206 | 103 | 0.903 | [0.855, 0.936] |
| S | C0i | openrouter:anthropic/claude-haiku-5.5 | 206 | 103 | 0.883 | [0.833, 0.920] |
| S | C0i | openrouter:deepseek/deepseek-v4.1-flash | 103 | 103 | 0.913 | [0.842, 0.953] |
| S | C1 | openai:gpt-6-luna | 206 | 103 | 0.908 | [0.860, 0.940] |
| S | C1 | openrouter:anthropic/claude-haiku-5.5 | 206 | 103 | 0.879 | [0.827, 0.916] |
| S | C1 | openrouter:deepseek/deepseek-v4.1-flash | 103 | 103 | 0.922 | [0.854, 0.960] |
| S | C1p | openai:gpt-6-luna | 103 | 103 | 0.913 | [0.842, 0.953] |
| S | C1p | openrouter:anthropic/claude-haiku-5.5 | 103 | 103 | 0.883 | [0.807, 0.932] |
| S | C2 | openai:gpt-6-luna | 206 | 103 | 0.903 | [0.855, 0.936] |
| S | C2 | openrouter:anthropic/claude-haiku-5.5 | 206 | 103 | 0.927 | [0.883, 0.955] |
| S | C2 | openrouter:deepseek/deepseek-v4.1-flash | 103 | 103 | 0.922 | [0.854, 0.960] |
| S | C3 | openai:gpt-6-luna | 103 | 103 | 0.951 | [0.891, 0.979] |
| S | C3 | openrouter:anthropic/claude-haiku-5.5 | 103 | 103 | 0.864 | [0.785, 0.917] |
| U | C0 | openai:gpt-6-luna | 154 | 77 | 0.383 | [0.310, 0.462] |
| U | C0 | openrouter:anthropic/claude-haiku-5.5 | 154 | 77 | 0.558 | [0.480, 0.635] |
| U | C0 | openrouter:deepseek/deepseek-v4.1-flash | 77 | 77 | 0.636 | [0.525, 0.735] |
| U | C0i | openai:gpt-6-luna | 154 | 77 | 0.578 | [0.499, 0.653] |
| U | C0i | openrouter:anthropic/claude-haiku-5.5 | 154 | 77 | 0.578 | [0.499, 0.653] |
| U | C0i | openrouter:deepseek/deepseek-v4.1-flash | 77 | 77 | 0.649 | [0.538, 0.747] |
| U | C1 | openai:gpt-6-luna | 154 | 77 | 0.500 | [0.422, 0.578] |
| U | C1 | openrouter:anthropic/claude-haiku-5.5 | 154 | 77 | 0.526 | [0.447, 0.603] |
| U | C1 | openrouter:deepseek/deepseek-v4.1-flash | 77 | 77 | 0.571 | [0.460, 0.676] |
| U | C1p | openai:gpt-6-luna | 77 | 77 | 0.390 | [0.288, 0.501] |
| U | C1p | openrouter:anthropic/claude-haiku-5.5 | 77 | 77 | 0.558 | [0.447, 0.664] |
| U | C2 | openai:gpt-6-luna | 154 | 77 | 0.390 | [0.316, 0.468] |
| U | C2 | openrouter:anthropic/claude-haiku-5.5 | 154 | 77 | 0.357 | [0.286, 0.435] |
| U | C2 | openrouter:deepseek/deepseek-v4.1-flash | 77 | 77 | 0.403 | [0.300, 0.514] |
| U | C3 | openai:gpt-6-luna | 77 | 77 | 0.390 | [0.288, 0.501] |
| U | C3 | openrouter:anthropic/claude-haiku-5.5 | 77 | 77 | 0.519 | [0.410, 0.627] |

## Outcome categories (runs)
| group | cond | runs | CA | CR | FR | MR | WBC | WF | FMT | WBC rate | naive-match of wrong |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | C0 | 1708 | 1157 | 0 | 83 | 0 | 130 | 329 | 9 | 0.076 | 0.510 (459) |
| A | C0i | 1708 | 1361 | 0 | 51 | 0 | 33 | 255 | 8 | 0.019 | 0.191 (288) |
| A | C1 | 1220 | 819 | 0 | 53 | 0 | 59 | 284 | 5 | 0.048 | 0.496 (343) |
| A | C1p | 488 | 329 | 0 | 18 | 0 | 37 | 104 | 0 | 0.076 | 0.511 (141) |
| A | C2 | 1708 | 1363 | 0 | 29 | 0 | 23 | 291 | 2 | 0.013 | 0.424 (314) |
| A | C3 | 488 | 328 | 0 | 22 | 0 | 44 | 94 | 0 | 0.090 | 0.522 (138) |
| B2 | C0 | 100 | 33 | 0 | 0 | 0 | 39 | 28 | 0 | 0.390 | 1.000 (67) |
| B2 | C0i | 100 | 83 | 0 | 0 | 0 | 3 | 14 | 0 | 0.030 | 1.000 (17) |
| B2 | C1 | 100 | 33 | 0 | 0 | 0 | 35 | 32 | 0 | 0.350 | 1.000 (67) |
| B2 | C2 | 100 | 49 | 0 | 0 | 0 | 9 | 34 | 8 | 0.090 | 1.000 (43) |
| B3 | C0 | 1600 | 1371 | 0 | 21 | 0 | 55 | 140 | 13 | 0.034 | 0.000 (195) |
| B3 | C2 | 1600 | 1351 | 0 | 5 | 0 | 45 | 188 | 11 | 0.028 | 0.000 (233) |
| O | C0 | 425 | 82 | 0 | 6 | 0 | 149 | 186 | 2 | 0.351 | 0.812 (335) |
| O | C0i | 425 | 97 | 0 | 8 | 0 | 114 | 203 | 3 | 0.268 | 0.779 (317) |
| O | C1 | 425 | 80 | 0 | 5 | 0 | 163 | 175 | 2 | 0.384 | 0.793 (338) |
| O | C1p | 170 | 29 | 0 | 2 | 0 | 65 | 73 | 1 | 0.382 | 0.783 (138) |
| O | C2 | 425 | 77 | 0 | 6 | 0 | 63 | 278 | 1 | 0.148 | 0.848 (341) |
| O | C3 | 170 | 33 | 0 | 1 | 0 | 73 | 63 | 0 | 0.429 | 0.809 (136) |
| S | C0 | 515 | 467 | 0 | 14 | 0 | 10 | 23 | 1 | 0.019 | 0.000 (33) |
| S | C0i | 515 | 462 | 0 | 10 | 0 | 10 | 33 | 0 | 0.019 | 0.000 (43) |
| S | C1 | 515 | 463 | 0 | 6 | 0 | 14 | 32 | 0 | 0.027 | 0.000 (46) |
| S | C1p | 206 | 185 | 0 | 6 | 0 | 4 | 11 | 0 | 0.019 | 0.000 (15) |
| S | C2 | 515 | 472 | 0 | 7 | 0 | 3 | 33 | 0 | 0.006 | 0.000 (36) |
| S | C3 | 206 | 187 | 0 | 5 | 0 | 3 | 11 | 0 | 0.015 | 0.000 (14) |
| U | C0 | 385 | 194 | 0 | 12 | 0 | 76 | 101 | 2 | 0.197 | 0.621 (177) |
| U | C0i | 385 | 228 | 0 | 9 | 0 | 18 | 127 | 3 | 0.047 | 0.517 (145) |
| U | C1 | 385 | 202 | 0 | 15 | 0 | 44 | 124 | 0 | 0.114 | 0.607 (168) |
| U | C1p | 154 | 73 | 0 | 5 | 0 | 25 | 51 | 0 | 0.162 | 0.618 (76) |
| U | C2 | 385 | 146 | 0 | 8 | 0 | 10 | 219 | 2 | 0.026 | 0.646 (229) |
| U | C3 | 154 | 70 | 0 | 5 | 0 | 39 | 40 | 0 | 0.253 | 0.620 (79) |

## By defect kind (accuracy per condition; C2-C0, C2-C0i, C2-C1)
- A/K1 (tasks 125): C0=0.47, C0i=0.73, C1=0.46, C1p=0.51, C2=0.71, C3=0.51 | C2-C0 +0.234 [+0.174, +0.294]; C2-C0i -0.026 [-0.086, +0.028]; C2-C1 +0.246 [+0.177, +0.310]
- A/K3 (tasks 8): C0=0.69, C0i=0.91, C1=0.94, C1p=0.62, C2=0.50, C3=0.44 | C2-C0 -0.188 [-0.594, +0.125]; C2-C0i -0.406 [-0.781, -0.094]; C2-C1 -0.438 [-0.719, -0.219]
- A/K6 (tasks 111): C0=0.83, C0i=0.84, C1=0.87, C1p=0.86, C2=0.90, C3=0.87 | C2-C0 +0.068 [+0.038, +0.106]; C2-C0i +0.061 [+0.032, +0.100]; C2-C1 +0.034 [+0.000, +0.074]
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
- O/K8 (tasks 52): C0=0.03, C0i=0.07, C1=0.02, C1p=0.02, C2=0.00, C3=0.04 | C2-C0 -0.029 [-0.083, -0.005]; C2-C0i -0.062 [-0.133, -0.025]; C2-C1 -0.019 [-0.060, +0.000]
- S/K1 (tasks 9): C0=0.89, C0i=0.94, C1=0.94, C1p=0.89, C2=0.94, C3=0.89 | C2-C0 +0.056 [-0.111, +0.222]; C2-C0i +0.000 [-0.167, +0.083]; C2-C1 +0.000 [-0.167, +0.167]
- S/K2 (tasks 5): C0=1.00, C0i=0.95, C1=0.95, C1p=1.00, C2=0.95, C3=0.90 | C2-C0 -0.050 -; C2-C0i +0.000 -; C2-C1 +0.000 -
- S/K3 (tasks 8): C0=0.84, C0i=0.97, C1=0.75, C1p=0.88, C2=0.81, C3=0.81 | C2-C0 -0.031 [-0.125, +0.000]; C2-C0i -0.156 [-0.406, +0.000]; C2-C1 +0.062 [+0.000, +0.312]
- S/K4 (tasks 6): C0=0.96, C0i=0.92, C1=1.00, C1p=1.00, C2=1.00, C3=0.92 | C2-C0 +0.042 -; C2-C0i +0.083 -; C2-C1 +0.000 -
- S/K6 (tasks 5): C0=0.80, C0i=0.80, C1=0.80, C1p=0.80, C2=0.85, C3=1.00 | C2-C0 +0.050 -; C2-C0i +0.050 -; C2-C1 +0.050 -
- S/K7 (tasks 6): C0=0.92, C0i=0.92, C1=0.92, C1p=0.92, C2=0.92, C3=0.92 | C2-C0 +0.000 -; C2-C0i +0.000 -; C2-C1 +0.000 -
- S/K8 (tasks 6): C0=0.92, C0i=0.96, C1=0.88, C1p=0.92, C2=0.88, C3=0.92 | C2-C0 -0.042 -; C2-C0i -0.083 -; C2-C1 +0.000 -
- S/ORIG (tasks 58): C0=0.92, C0i=0.87, C1=0.90, C1p=0.89, C2=0.92, C3=0.91 | C2-C0 +0.000 [-0.031, +0.049]; C2-C0i +0.056 [+0.020, +0.120]; C2-C1 +0.026 [-0.004, +0.077]
- U/K3 (tasks 24): C0=0.50, C0i=0.64, C1=0.65, C1p=0.44, C2=0.20, C3=0.40 | C2-C0 -0.302 [-0.405, -0.183]; C2-C0i -0.438 [-0.590, -0.302]; C2-C1 -0.448 [-0.587, -0.338]
- U/K4 (tasks 53): C0=0.46, C0i=0.55, C1=0.45, C1p=0.49, C2=0.45, C3=0.48 | C2-C0 -0.005 [-0.073, +0.042]; C2-C0i -0.099 [-0.189, -0.042]; C2-C1 +0.000 [-0.059, +0.047]

## Cost and tokens per condition
| cond | runs | USD total | USD/run | USD/success | tokens in | tokens out | tool calls | turns | latency med s | context tok med | FMT rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C0 | 4733 | 31.3325 | 0.00662 | 0.00948 | 7139 | 846 | 3.2 | 2.7 | 7.8 | 33 | 0.006 |
| C0i | 3133 | 15.6355 | 0.00499 | 0.00701 | 9517 | 1020 | 4.2 | 3.3 | 9.2 | 24 | 0.004 |
| C1 | 2645 | 5.4383 | 0.00206 | 0.00341 | 14123 | 776 | 1.9 | 1.5 | 5.3 | 1806 | 0.003 |
| C1p | 1018 | 1.5782 | 0.00155 | 0.00256 | 12862 | 782 | 3.6 | 2.8 | 7.5 | 888 | 0.001 |
| C2 | 4733 | 57.1390 | 0.01207 | 0.01652 | 18410 | 923 | 3.5 | 2.8 | 10.1 | 766 | 0.005 |
| C3 | 1018 | 1.0115 | 0.00099 | 0.00164 | 5624 | 684 | 3.1 | 2.7 | 6.7 | 0 | 0.000 |

## C2 auto-repair
{"n_c2_runs": 4721, "runs_with_autorepair": 2, "rate": 0.00042363905952128787, "total_repairs": 2, "tasks_with_autorepair": 2, "by_group": {"A": 0, "B2": 0, "B3": 1, "O": 0, "S": 1, "U": 0}, "by_kind": {"Calculation": 0, "General Knowledge": 0, "K1": 1, "K2": 0, "K3": 0, "K4": 0, "K6": 0, "K7": 0, "K8": 0, "ORIG": 0, "Row/Col Duplicate": 0, "Row/Col Head Name Error": 1, "Rule Conflict": 0, "Statistics": 0, "census_placeholder": 0, "census_zero_placeholder": 0, "documented_code": 0, "none": 0}}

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
- primary: H1a +0.144 [+0.101, +0.189] p=0.0001 rej=True; H1b +0.001 [-0.044, +0.039] p=1.0000 rej=False; H1c +0.127 [+0.081, +0.169] p=0.0001 rej=False | H2 +0.002 [-0.029, +0.035] ni=True
- no_FMT_runs: H1a +0.145 [+0.102, +0.190] p=0.0001 rej=True; H1b +0.001 [-0.044, +0.040] p=1.0000 rej=False; H1c +0.128 [+0.082, +0.171] p=0.0001 rej=False | H2 +0.002 [-0.029, +0.035] ni=True
- no_autorepaired_C2_runs: H1a +0.144 [+0.101, +0.189] p=0.0001 rej=True; H1b +0.001 [-0.044, +0.039] p=1.0000 rej=False; H1c +0.127 [+0.081, +0.169] p=0.0001 rej=False | H2 +0.002 [-0.029, +0.035] ni=True
- no_autorepaired_C2_tasks: H1a +0.144 [+0.101, +0.189] p=0.0001 rej=True; H1b +0.001 [-0.044, +0.039] p=1.0000 rej=False; H1c +0.127 [+0.081, +0.169] p=0.0001 rej=False | H2 +0.002 [-0.029, +0.035] ni=True

## Strong tier (exploratory: sol + Sonnet pooled)
- A: C2-C0 +0.102 [+0.055, +0.144] (n 244); C2-C0i -0.014 [-0.060, +0.022] (n 244)
- B3: C2-C0 -0.011 [-0.028, +0.008] (n 400)

## Per model (exploratory)
- openai:gpt-6-luna A: C2-C0 +0.217 [+0.152, +0.286]; C2-C0i -0.033 [-0.087, +0.013]; C2-C1 +0.186 [+0.123, +0.252]
- openai:gpt-6-luna S: C2-C0 -0.029 [-0.095, +0.014]; C2-C0i +0.000 [-0.038, +0.033]; C2-C1 -0.005 [-0.061, +0.032]
- openai:gpt-6-luna O: C2-C0 +0.018 [-0.006, +0.059]; C2-C0i -0.029 [-0.078, +0.014]; C2-C1 +0.000 [-0.034, +0.035]
- openai:gpt-6-luna B3: C2-C0 -0.040 [-0.079, +0.000]
- openai:gpt-6.1-sol A: C2-C0 +0.205 [+0.135, +0.277]; C2-C0i -0.045 [-0.100, +0.008]
- openai:gpt-6.1-sol S: 
- openai:gpt-6.1-sol O: 
- openai:gpt-6.1-sol B3: C2-C0 -0.003 [-0.022, +0.018]
- openrouter:anthropic/claude-haiku-5.5 A: C2-C0 +0.072 [+0.029, +0.118]; C2-C0i +0.035 [-0.017, +0.089]; C2-C1 +0.068 [+0.019, +0.117]
- openrouter:anthropic/claude-haiku-5.5 S: C2-C0 +0.034 [-0.005, +0.080]; C2-C0i +0.044 [+0.006, +0.111]; C2-C1 +0.049 [+0.005, +0.105]
- openrouter:anthropic/claude-haiku-5.5 O: C2-C0 -0.035 [-0.093, +0.040]; C2-C0i -0.071 [-0.129, -0.017]; C2-C1 -0.029 [-0.083, +0.013]
- openrouter:anthropic/claude-haiku-5.5 B3: C2-C0 +0.013 [-0.028, +0.054]
- openrouter:anthropic/claude-sonnet-5.5 A: C2-C0 +0.000 [-0.048, +0.040]; C2-C0i +0.016 [-0.036, +0.067]
- openrouter:anthropic/claude-sonnet-5.5 S: 
- openrouter:anthropic/claude-sonnet-5.5 O: 
- openrouter:anthropic/claude-sonnet-5.5 B3: C2-C0 -0.020 [-0.043, +0.003]
- openrouter:deepseek/deepseek-v4.1-flash A: C2-C0 +0.061 [+0.016, +0.117]; C2-C0i +0.033 [-0.009, +0.089]; C2-C1 +0.111 [+0.053, +0.174]
- openrouter:deepseek/deepseek-v4.1-flash S: C2-C0 +0.039 [-0.010, +0.108]; C2-C0i +0.010 [-0.032, +0.053]; C2-C1 +0.000 [-0.027, +0.030]
- openrouter:deepseek/deepseek-v4.1-flash O: C2-C0 -0.024 [-0.079, +0.034]; C2-C0i -0.035 [-0.097, +0.024]; C2-C1 +0.024 [-0.039, +0.111]
- openrouter:deepseek/deepseek-v4.1-flash B3: 
