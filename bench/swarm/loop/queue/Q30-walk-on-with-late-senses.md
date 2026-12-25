# Q30: tune the G1's walk with late senses

**Track** `g1-floor-v2`. **Why** Q24's body gets up far more safely than the champion (15 failures against 59 in 1,000), but the track hardly pays for that: 0.880 against 0.879. Q14 found +0.010 on the first floor by rescaling the inputs of the walking network, and that search was still climbing when it
stopped. With late senses its network lost 0.013 on loaded hands, because it had never met either.

**Start from** Q24's `candidate/` (`ef3a0566bc0edec8`), its fast loop `tools/late.c`, and Q14's `es_walk.py`.

**Do.**
1. Add loaded hands to the fast loop, and check it against the kit on 20 trials.
2. Search the input scaling again with delay, noise and all families in the search. Price falls and torso sway. Stop when 20 generations bring nothing.
3. If it stalls early, free the last layer too, starting small.
4. Keep the get-up as it is and count 400 get-ups at the end, to show that it still holds.
5. Compare with the champion on 140 standard and 140 fresh trials in the kit.

**Also propose, don't change:** how version 3 of the floor should pay for getting up, and what else a G1 needs that this floor doesn't ask (stairs, carrying, stopping when pushed?). Half a page with numbers.

**Target.** +0.015 on fresh trials, no family worse, falls no higher than Q24's body. Hand in `candidate/`, report and cards. Don't freeze an exam.
