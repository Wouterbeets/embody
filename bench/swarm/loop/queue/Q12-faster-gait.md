# Q12: a gait that is stable at 2 m/s

**Track** `robo12-v2`. **Why** The champion (reign 1) almost never falls any more: 0.27 falls per trial, score 0.639 on fresh trials. It covers about 53 of the 80 m that earn full marks. Speed is what is left.

**Known.** The gait has 48 numbers (`WALK_P` in `ref_walk.c`) and sits on a narrow ridge. Q02 tried single changes to step time, foot spacing and yaw gains, and one generation of a search over 20 numbers: nothing better, stopped early.
Walking 0.2 m/s slower was what made fast turning safe, so speed and turning compete. Read Q02's report and the `robo12` cards first.

**Do.**
1. Build a fast loop first: the world, the gait and the score in one compiled process. Check it against the real kit on 20 practice trials before trusting it, and report episodes per minute.
2. Search the gait numbers with evolution strategies, common random numbers and all six families, for straight stretches at 1.8 to 2.2 m/s. Then add turning: gait numbers as a function of speed and turn, not one compromise for all.
3. If the ridge won't move, replace the gait: a small policy trained in the fast loop, with the current gait as its starting point or its teacher. Keep the champion's senses and steering around it.

**Watch for** gains that appear in the fast loop only, and falls that return in `payload` and `weak_knee`.

**Target.** +0.10 over the champion on 120 practice trials (`--dev 20`), falls no higher than +0.3 per trial, no family worse.
