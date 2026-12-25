# The numbers of this walker

Written by `tools/ranges.py`. One number moves at a time, to 2, 5 and 10 search steps either side; the others stay. A value "still works" when the mean over the same trials loses no more than 0.02 and adds no more than 0.1 falls per 18 s trial, and so does every tried value between it and the walker's own.

A range that ends in `+` or `-` was still working at the last value tried. Only 10 trials stand behind each value, so one unlucky trial can cut a range short: a wide range is good evidence, a narrow one is a reason to test before changing that number. Where both ends equal the value, 2 steps either way already failed.

## Gait

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| VMAX | fastest walk asked for | m/s | 3.204 | 3 | 3.4 |
| T0 | time of one step | s | 0.2605 | 0.26 | 0.26 |
| WID | distance between the footprints' lines | m | 0.1539 | 0.0339- | 0.214 |
| ZREF | height of the centre of mass | m | 0.8141 | 0.814 | 0.814 |
| CX | how far before the ankle the body balances | m | 0.04452 | 0.0325 | 0.0565 |
| LEAN | forward lean of the trunk | rad | -0.02031 | -0.0503 | 0.00969 |
| VWEAK | fastest walk on a weak knee | m/s | 2.439 | 1.94 | 2.44 |

## Balance

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| COP_K | how hard the pressure under the sole chases a drift | none | 2.22 | 1.22 | 4.22+ |
| COP_BACK | furthest back the pressure may go | m | 0.07927 | 0.0693 | 0.0793 |
| COP_FRONT | furthest forward | m | 0.095 | 0.07 | 0.095 |
| COP_SIDE | furthest sideways | m | 0.03766 | 0.00766- | 0.0677+ |
| TR_KP | trunk upright, stiffness | 1/s2 | 192.3 | 160 | 272 |
| TR_KD | trunk upright, damping | 1/s | 13.92 | 9.12 | 13.9 |
| YAW_KP | heading, stiffness | 1/s2 | 72.38 | 72.4 | 172+ |
| YAW_KD | heading, damping | 1/s | 15.58 | 5.58- | 25.6 |
| Z_KP | height, stiffness | 1/s2 | 182.7 | 108 | 213 |
| Z_KD | height, damping | 1/s | 22.61 | 11.6 | 44.6+ |

## Swing foot

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| SW_KP | path over the ground, stiffness | 1/s2 | 418.1 | 318 | 518 |
| SW_KD | path over the ground, damping | 1/s | 43.46 | 35.5 | 63.5 |
| SWZ_KP | height, stiffness | 1/s2 | 799.6 | 800 | 1.4e+03+ |
| SWZ_KD | height, damping | 1/s | 57.76 | 57.8 | 80.3 |
| LIFT | how high it lifts | m | 0.1167 | 0.103 | 0.152 |
| BOW | how far it swings outwards | m | 0.02445 | 0.0244 | 0.0744+ |
| BOW_TURN | more of that in a turn | m s/rad | 0.127 | 0.052- | 0.277+ |
| DROP | how far below the ground it aims | m | 0.02783 | 0.0278 | 0.0338 |
| FT_KP | sole level, stiffness | 1/s2 | 716.8 | 577 | 717 |
| FT_KD | sole level, damping | 1/s | 33.04 | 24 | 78+ |
| FYAW_KP | foot heading, stiffness | 1/s2 | 308.6 | 309 | 409 |
| FYAW_KD | foot heading, damping | 1/s | 43.47 | 23.5 | 63.5 |

## What matters most to the solver

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| W_TRUNK | trunk upright | none | 19.48 | 19.5 | 34.5 |
| W_TRUNK_EM | less of that in an emergency | none | 8.443 | 3.44- | 13.4 |
| W_Z | height | none | 88.98 | 59 | 89 |
| W_SW | swing foot over the ground | none | 2.341 | 2.04 | 3.84+ |
| W_SW_EM | more of that in an emergency | none | 1.723 | 0.723- | 3.72+ |
| W_COP | pressure where balance wants it | none | 43.67 | 33.7 | 93.7+ |
| W_SWROT | sole level | none | 0.1827 | 0.103- | 0.583+ |
| W_SWZ0 | swing height, early | none | 9.994 | 4.99- | 15 |
| W_SWZ1 | swing height, late | none | 24.75 | 19.8 | 49.8+ |
| W_FOOT | stance foot stays put | none | 272.2 | 172 | 272 |
| FOOT_KD | stance foot, damping | 1/s | 11.33 | 11.3 | 17.3 |
| W_YAW | heading | none | 3.174 | 2.17 | 8.17+ |
| REG_Q | small accelerations | none | 2.765e-05 | 1.56e-05- | 8.76e-05+ |
| REG_F | small forces | none | 0.001951 | 0.000751- | 0.00795+ |

## The sole it believes in

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| TOE | ankle to toe | m | 0.1337 | 0.134 | 0.174+ |
| HEEL | ankle to heel | m | 0.07493 | 0.0549 | 0.115+ |
| HALF | half the width | m | 0.0476 | 0.0376 | 0.0676+ |
| MU | friction it counts on | none | 0.494 | 0.394 | 0.994+ |

## Pace and turns

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| ST_BASE | share of the pace when facing the goal, before the cap of 1 | none | 1.126 | 1.01 | 1.25 |
| ST_ANGLE | less pace per radian off the goal | 1/rad | 0.5573 | 0.397 | 0.957 |
| ST_LEAST | least share of the pace | none | 0.5676 | 0.0676- | 0.818 |
| TURN_MAX | fastest turn | rad/s | 0.8636 | 0.564 | 1.46+ |
| TURN_LAT | sideways acceleration allowed in a turn | m/s2 | 1.324 | 1.08 | 1.56 |
| TURN_K | turn rate per radian off the goal | 1/s | 2.672 | 1.42 | 3.92 |
| TURN_ACC | how fast the turn rate changes | rad/s2 | 2.784 | 1.53 | 5.28+ |
| V_ACC | how fast the pace changes | m/s2 | 1.883 | 1.28 | 1.88 |
| CATCH | after this long on one waypoint it slows down to stop circling it (0 = never) | s | 2.5 | 1.9 | 5.5+ |

## Where the foot goes

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| STEP_FIX | share of a landing error learned per step | none | 0.2334 | 0.0334- | 0.433 |
| STEP_FILT | share of a new target taken per tick | none | 0.1236 | 0.0486- | 0.274+ |
| LAT_MIN | feet at least this far apart | m | 0.1363 | 0.0963 | 0.216+ |
| QUICK_LONG | quicker step per metre beyond LONG | 1/m | 0.6178 | 0.418 | 1.62+ |
| QUICK_WIDE | quicker step per metre beyond WIDE | 1/m | 0.586 | 0.186- | 1.39+ |
| LONG | from here a step is long | m | 0.6678 | 0.608 | 0.668 |
| WIDE | from here a step is wide | m | 0.3777 | 0.338 | 0.578+ |
| SINK_K | lower hips per metre beyond SINK_FROM | none | 0.6069 | 0.207- | 1.41+ |
| SINK_FROM | from this step length the hips sink | m | 0.7187 | 0.659 | 1.02+ |
| SINK_MAX | most they sink | m | 0.05693 | 0.0169- | 0.0569 |
| REACH | length of a leg that still reaches | m | 0.7725 | 0.742- | 0.802+ |
| REACH_MAX | longest step | m | 0.8505 | 0.65- | 0.89 |

## Emergency

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| EM_FROM | drift from the plan where it starts | m | 0.1343 | 0.134 | 0.134 |
| EM_OVER | further drift until it is full | m | 0.06873 | 0.0287- | 0.109 |
| SLOW_V | less pace while it lasts | none | 0.1821 | 0.122 | 0.182 |
| SLOW_TURN | less turning while it lasts | none | 0.4434 | 0.0434- | 0.843 |
| KNEE_AT | knee kept bent by at least this | rad | 0.07301 | 0.013- | 0.193+ |
| TOUCH | share of the step after which contact means landed | none | 0.9303 | 0.78- | 0.96 |

## Ice reflex

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| SLIP_AT | a loaded sole this fast is slipping | m/s | 0.5113 | 0.111- | 0.511 |
| SLIP_UP | how fast the belief in ice grows | 1/m | 12.74 | 6.74- | 12.7 |
| SLIP_DOWN | how fast it fades | 1/s | 0.1085 | 0.109 | 0.129 |
| ICE_MU | friction counted on, on ice | none | 0.3061 | 0.246 | 0.606+ |
| ICE_V | share of the pace, on ice | none | 1.099 | 0.799 | 1.1 |
| ICE_T | step time, as a share | none | 1.1 | 0.9 | 1.18 |
| ICE_WID | step width, as a share | none | 1.021 | 0.621 | 1.42 |

## Delay it expects

| name | what it is | unit | value | still works from | to |
|---|---|---|---|---|---|
| AGE | age of what it sees (2 ms each) | ticks | 1.993 | 0.493- | 4.99+ |
| TAU | time constant of the motors | ms | 6.757 | 2.76- | 10.8 |
| AHEAD | how much of TAU to look ahead | none | 1.015 | 0.415- | 1.26 |
| FORCE | share of TAU made up for by asking for more torque | none | 0.214 | -0.786- | 0.714 |
