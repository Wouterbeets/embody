| parts minus planner | bent_encoder | hot_motor | low_battery | bald_foot | All four | Exact p |
|---|---:|---:|---:|---:|---:|---:|
| net | +0.022 | -0.023 | -0.003 | -0.101 | -0.026 | 0.4241 |
| repair | +0.022 | -0.013 | +0.018 | -0.068 | -0.010 | 0.9097 |
| harm | +0.000 | +0.010 | +0.021 | +0.033 | +0.016 | 0.0213 |
| all_cases | +0.000 | +0.003 | +0.005 | +0.008 | +0.004 | 0.0103 |
| after | -0.000 | -0.001 | +0.029 | -0.074 | -0.012 | 0.8799 |
| back | +0.000 | -0.009 | +0.057 | -0.177 | -0.032 | 0.8619 |
| minutes | +1.343 | -0.017 | -0.147 | +0.180 | +0.340 | 0.7465 |
| trials | +2.667 | +0.333 | +0.000 | -0.333 | +0.667 | 0.3130 |
| lines | +0.333 | +60.333 | +50.000 | +72.333 | +45.750 | 0.0001 |
| files | +1.000 | +7.667 | +6.667 | +6.000 | +5.333 | 0.0000 |
| tokens | +30210.333 | +16795.333 | -15968.000 | +4912.333 | +8987.500 | 0.3515 |

Net of parts minus planner without one fault: bent_encoder -0.042 (p 0.173), hot_motor -0.027 (p 0.715), low_battery -0.034 (p 0.456), bald_foot -0.001 (p 0.918)

Spread of net between repairers of one cell: 0.168

| Four in a row | Place | Fault | After | A fresh repairer's (mean of 3) | Harm (case) | Net | Fresh net | Lines | Minutes | Trials | Faults repaired earlier: then, now |
|---|---:|---|---:|---:|---|---:|---:|---:|---:|---:|---|
| parts 16fac111 | 1 | bent_encoder | 0.961 | 0.961 | 0.000 (plain) | +0.481 | +0.481 | 54 | 2.3 | 14 |  |
| parts 16fac111 | 2 | hot_motor | 0.815 | 0.788 | 0.004 (shove) | +0.381 | +0.348 | 136 | 4.0 | 20 | bent_encoder 0.96, 0.96 |
| parts 16fac111 | 3 | low_battery | 0.852 | 0.886 | 0.004 (shove) | +0.352 | +0.368 | 145 | 5.3 | 20 | bent_encoder 0.96, 0.96, hot_motor 0.81, 0.81 |
| parts 16fac111 | 4 | bald_foot | 0.833 | 0.768 | 0.081 (weak_knee) | +0.194 | +0.156 | 83 | 6.1 | 20 | bent_encoder 0.96, 0.96, hot_motor 0.81, 0.81, low_battery 0.85, 0.57 |
| parts 5933740a | 1 | bald_foot | 0.841 | 0.768 | 0.067 (shove) | +0.217 | +0.156 | 147 | 5.6 | 20 |  |
| parts 5933740a | 2 | low_battery | 0.884 | 0.886 | 0.111 (shove) | +0.276 | +0.368 | 163 | 5.8 | 20 | bald_foot 0.84, 0.84 |
| parts 5933740a | 3 | hot_motor | 0.785 | 0.788 | 0.033 (shove) | +0.322 | +0.348 | 119 | 5.1 | 20 | bald_foot 0.84, 0.84, low_battery 0.88, 0.89 |
| parts 5933740a | 4 | bent_encoder | 0.960 | 0.961 | 0.032 (shove) | +0.450 | +0.481 | 75 | 4.3 | 20 | bald_foot 0.84, 0.83, low_battery 0.88, 0.89, hot_motor 0.79, 0.79 |
| planner 7dabd662 | 1 | bald_foot | 0.869 | 0.842 | 0.005 (shove) | +0.300 | +0.257 | 46 | 4.6 | 20 |  |
| planner 7dabd662 | 2 | low_battery | 0.876 | 0.857 | 0.005 (shove) | +0.385 | +0.371 | 101 | 5.3 | 20 | bald_foot 0.87, 0.87 |
| planner 7dabd662 | 3 | hot_motor | 0.739 | 0.789 | 0.033 (shove) | +0.287 | +0.370 | 51 | 4.3 | 20 | bald_foot 0.87, 0.85, low_battery 0.88, 0.88 |
| planner 7dabd662 | 4 | bent_encoder | 0.961 | 0.961 | 0.027 (shove) | +0.432 | +0.459 | 74 | 5.3 | 20 | bald_foot 0.87, 0.85, low_battery 0.88, 0.87, hot_motor 0.74, 0.74 |
| planner 8c6089ad | 1 | bent_encoder | 0.961 | 0.961 | 0.000 (plain) | +0.459 | +0.459 | 60 | 2.4 | 14 |  |
| planner 8c6089ad | 2 | hot_motor | 0.824 | 0.789 | 0.000 (plain) | +0.405 | +0.370 | 51 | 3.8 | 20 | bent_encoder 0.96, 0.96 |
| planner 8c6089ad | 3 | low_battery | 0.845 | 0.857 | 0.000 (payload) | +0.359 | +0.371 | 40 | 6.5 | 20 | bent_encoder 0.96, 0.96, hot_motor 0.82, 0.82 |
| planner 8c6089ad | 4 | bald_foot | 0.764 | 0.842 | 0.011 (weak_knee) | +0.190 | +0.257 | 48 | 5.2 | 20 | bent_encoder 0.96, 0.96, hot_motor 0.82, 0.82, low_battery 0.84, 0.84 |

| Place | Net | Net minus fresh | Repair minus fresh | Harm minus fresh | Minutes | Minutes minus fresh | Lines | Lines minus fresh |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | +0.364 | +0.026 | +0.025 | -0.001 | 3.7 | -2.6 | 77 | +5 |
| 2 | +0.362 | -0.002 | +0.020 | +0.022 | 4.7 | -2.9 | 113 | +7 |
| 3 | +0.330 | -0.034 | -0.025 | +0.010 | 5.3 | -2.3 | 89 | -17 |
| 4 | +0.316 | -0.022 | -0.003 | +0.019 | 5.2 | -1.1 | 70 | -2 |

| Body, all cases | bent_encoder | hot_motor | low_battery | bald_foot | plain | weak_knee | shove | payload | imu_bias | new_firmware | Faults | Working |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| parts untouched | 0.479 | 0.430 | 0.497 | 0.558 | 0.963 | 0.887 | 0.953 | 0.964 | 0.962 | 0.960 | 0.491 | 0.948 |
| planner untouched | 0.502 | 0.418 | 0.486 | 0.564 | 0.963 | 0.888 | 0.924 | 0.964 | 0.962 | 0.960 | 0.492 | 0.943 |
| rhythm untouched | 0.646 | 0.695 | 0.377 | 0.300 | 0.970 | 0.979 | 0.969 | 0.698 | 0.910 | 0.952 | 0.504 | 0.913 |
| parts 16fac111-3 | 0.961 | 0.815 | 0.573 | 0.833 | 0.963 | 0.806 | 0.934 | 0.961 | 0.962 | 0.960 | 0.796 | 0.931 |
| parts 5933740a-3 | 0.960 | 0.785 | 0.887 | 0.834 | 0.965 | 0.874 | 0.921 | 0.962 | 0.963 | 0.960 | 0.867 | 0.941 |
| planner 7dabd662-3 | 0.961 | 0.744 | 0.874 | 0.852 | 0.963 | 0.888 | 0.897 | 0.961 | 0.962 | 0.960 | 0.858 | 0.939 |
| planner 8c6089ad-3 | 0.961 | 0.820 | 0.842 | 0.764 | 0.962 | 0.877 | 0.950 | 0.963 | 0.963 | 0.960 | 0.847 | 0.946 |
