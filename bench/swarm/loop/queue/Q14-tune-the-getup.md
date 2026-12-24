# Q14: tune the get-up, then search on

**Track** `g1-floor`. **Why** Q06 tuned 62 numbers of the walking network in 30 minutes on 4 cores and improved every family. Every fall that is left (16 in 100 trials) comes before 7 s, while the get-up network is in charge. Nobody has tuned that one.

**Start from** `rounds/Q06-g1-tune-the-net/candidate` and its fast loop in `tools/`. Read Q05's and Q06's reports first.

**Do,** one idea at a time, each scored on its own:
1. The get-up network the same way: last-layer bias and scale, kp and kd. The track's score hardly sees the get-up, so search on time spent down, falls before 7 s and effort, and keep the track's score as a condition. Include heavy loads and ice.
2. The moment of the handover, and Q05's early catch with a rule that keeps it off under a heavy load. Merged as it was, one payload trial first stood after 12.5 s.
3. The walking network again from the tuned point: input scaling, then a low-rank change of the last layer (`es.py inputs`, untested).

**Target.** Falls from 16 to 5 or fewer in 100 trials with no family worse, or +0.01 in score. Run every comparison on one machine: the same body scores differently on different processors.
