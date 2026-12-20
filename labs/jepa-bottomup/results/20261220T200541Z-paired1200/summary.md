| arm | n | eval feet-only s /20 (deployed) | longest s | first break s | trials ≥10 s / full 20 s | eval falls | nonfoot ticks | mpc feet-only s | ep len first20 → last20 s | competence | action_gain | promotions/rollbacks | nonfinite |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 8 | 1.990 ± 0.000 | 0.121 | 0.060 | 0/0 of 80 | 19.4 | 0.8 | - | 0.520 → 0.547 | 0.744 | 0.468 | 0.0/0.0 | 0 |
| B | 8 | 9.781 ± 2.035 | 0.888 | 0.293 | 0/0 of 80 | 12.5 | 0.0 | 9.260 ± 2.260 | 0.700 → 1.036 | 0.588 | 0.525 | 0.0/0.0 | 0 |
| C | 8 | 13.107 ± 2.249 | 2.079 | 1.186 | 0/0 of 80 | 8.3 | 0.0 | 10.162 ± 2.808 | 0.874 → 1.707 | 0.730 | 0.726 | 4.6/11.4 | 0 |
| D | 8 | 19.403 ± 0.651 | 16.717 | 13.292 | 67/45 of 80 | 0.8 | 0.0 | 14.897 ± 1.571 | 0.874 → 2.606 | 0.722 | 0.791 | 8.1/7.9 | 0 |

| reference (not an arm) | feet-only s /20 | longest s | first break s | trials ≥10 s / full 20 s | falls | nonfoot ticks |
|---|---|---|---|---|---|---|
| zero_torque | 4.770 | 0.294 | 0.261 | 0/0 of 10 | 16.0 | 0.0 |
| scripted_stand_core_100hz | 12.647 | 1.269 | 0.263 | 0/0 of 10 | 9.8 | 0.0 |
| handwritten_pd_hold_init_100hz | 19.694 | 18.635 | 14.747 | 10/8 of 10 | 0.3 | 0.0 |

| pair | metric | mean diff ± sd | wins/losses/ties | sign p |
|---|---|---|---|---|
| B-A | eval_deployed_feet_only_s | +7.791 ± 2.035 | 8/0/0 | 0.008 |
| B-A | eval_deployed_longest_s | +0.767 ± 0.236 | 8/0/0 | 0.008 |
| B-A | ep_last20_s | +0.489 ± 0.152 | 8/0/0 | 0.008 |
| B-A | train_feet_only_frac | +0.317 ± 0.069 | 8/0/0 | 0.008 |
| C-A | eval_deployed_feet_only_s | +11.117 ± 2.249 | 8/0/0 | 0.008 |
| C-A | eval_deployed_longest_s | +1.958 ± 0.750 | 8/0/0 | 0.008 |
| C-A | ep_last20_s | +1.159 ± 0.361 | 8/0/0 | 0.008 |
| C-A | train_feet_only_frac | +0.456 ± 0.098 | 8/0/0 | 0.008 |
| D-A | eval_deployed_feet_only_s | +17.413 ± 0.651 | 8/0/0 | 0.008 |
| D-A | eval_deployed_longest_s | +16.595 ± 3.604 | 8/0/0 | 0.008 |
| D-A | ep_last20_s | +2.059 ± 0.519 | 8/0/0 | 0.008 |
| D-A | train_feet_only_frac | +0.502 ± 0.063 | 8/0/0 | 0.008 |
| C-B | eval_deployed_feet_only_s | +3.326 ± 3.368 | 7/1/0 | 0.070 |
| C-B | eval_deployed_longest_s | +1.192 ± 0.753 | 7/1/0 | 0.070 |
| C-B | ep_last20_s | +0.671 ± 0.330 | 8/0/0 | 0.008 |
| C-B | train_feet_only_frac | +0.140 ± 0.109 | 7/1/0 | 0.070 |
| D-C | eval_deployed_feet_only_s | +6.296 ± 2.271 | 8/0/0 | 0.008 |
| D-C | eval_deployed_longest_s | +14.637 ± 3.285 | 8/0/0 | 0.008 |
| D-C | ep_last20_s | +0.899 ± 0.712 | 8/0/0 | 0.008 |
| D-C | train_feet_only_frac | +0.045 ± 0.083 | 5/3/0 | 0.727 |
| D-B | eval_deployed_feet_only_s | +9.622 ± 1.873 | 8/0/0 | 0.008 |
| D-B | eval_deployed_longest_s | +15.829 ± 3.533 | 8/0/0 | 0.008 |
| D-B | ep_last20_s | +1.570 ± 0.627 | 8/0/0 | 0.008 |
| D-B | train_feet_only_frac | +0.185 ± 0.075 | 8/0/0 | 0.008 |
