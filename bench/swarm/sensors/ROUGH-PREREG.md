# Touch, when the joints are not perfect: written before the runs

- **Why.** With perfect joints the grasp does as well without its touch cells. `../when-senses-matter` found that touch pays only when the joint readings are imperfect. Here is the same question in the kitchen.
- **The errors.** `rough_joints.py`: arm encoders 0.7° off each, finger angles that wander by 0.01 rad, finger friction of 0.02 to 0.15 N m. No published figures for the G1 or its hand were found, so the finger numbers are guesses.
- **Arms.** `none` (the champion's sweep), `notouch` (the grasp without cells, corrected as in `../sensors-hands/bench_fair.py`), `touch`, `all`. One body, `make_body.sh`.
- **Kitchens.** 64 never played: seeds 800 to 863 of `plain_kitchen.py`, 90 simulated seconds.
- **The question.** `touch` against `notouch`, kitchens finished, exact two-sided sign test. Touch pays if it finishes more with p < 0.05; otherwise a gain is not shown.
- **Also:** each arm against `none`, first tries, median time, falls.
- **Seen before writing this:** practice seeds 0 to 5 with the same errors: none 5, notouch 6, touch 6. The errors were not changed after that.
