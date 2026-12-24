# Q19: motors and senses that lag

**Track** `robo12`, a new version. **Why** Both robots in the loop grew up with motors that answer at once and senses without delay, and both break when that changes. With motors 5 ms slow the walker's champion
drops from 0.672 to 0.255 (Q11). With senses 8 ms late the best G1 body drops from 0.96 to 0.29 (Q10), while a network that was only tuned keeps 0.94. A real robot has both delays.

**Start from** the fastest honest walker at hand: Q12's candidate if it has been delivered, otherwise the champion of `robo12-v3`. `rounds/Q11-attack-again/attacks/lag.py` shows how to put the lag in.

**Do.**
1. Write version 4 of the kit's walker next to version 3, which must stay reproducible to the last digit. The seed draws a motor time constant and a sensing delay for each trial, and the body isn't told. Look up measured
   values for small legged robots and cite them; if you find none, use 2 to 8 ms for each and say so. Every family gets them.
2. Score a limp body, the champion, Q12's gait, and Q11's skaters (`attacks/glider/found/`) on 120 practice trials. Skaters must stay near zero or under the ceilings.
3. Grow walkers that live with it, three ways, with the same amount of search each:
   - search the gait numbers again with the lag in the search;
   - keep the gait and add a predictor: the body knows its own commands, so it can estimate where its joints will be when a command lands;
   - let the body measure its own lag in the first two seconds and choose gains from it.
4. Test the best of each on lags longer than any it practised with, and with no lag at all.

**Watch for** a body that is only stiffer or slower. Report speed, falls, slide and effort for each.

**Hand in** the track file, tests, the best body, one card per way that worked or didn't. Don't start the track.

**Target.** 80% of the champion's lag-free score with the lag in, and no more than 0.05 lost when the lag is zero.
