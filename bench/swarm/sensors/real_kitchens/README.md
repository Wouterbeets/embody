# The sink task in real RoboCasa kitchens, sense by sense

Written before the runs (24 Dec 2026, 15:50 UTC).

- **Task:** PickPlaceCounterToSink alone, first thing in a fresh visit, seed 777, style = layout, 120 simulated seconds, `visit.py` 53205c86 through `visit_senses.py`.
- **Kitchens:** 13, 14, 15, 16, 17, 19, 20, 21, 22, 23, 25, 26, 27, 28, 29. None is among the ten held out.
- **Body:** `body/`, the K54 champion with every sense module (`make_body.sh`). The arms differ only in what is on the wire: `none`, `wrist`, `touch`, `lidar` (with IMU), `all`.
- **Main number:** kitchens held, each arm against `none`, exact two-sided sign test. 15 kitchens can only show large effects; a small one will be called undecided.
- **Known limit:** a visit is not fully repeatable, because the eye runs beside the control loop.

One machine: `bash run.sh 13 14 15` (about 3 hours for three kitchens). Do not change the body or the scripts.
