# Q24 plan: get up when the senses are late and the delay wobbles

Written before anything was scored. Steps 1 and 4 come first; steps 2, 3 and 5 wait for Q14's final get-up.

**Step 1, where it fails.** 400 get-ups of 8 s, 80 per family of version 1, on the second floor (senses 4 to 20 ms late, with noise). Four bodies, same trials: the untouched get-up network or Q14's (as committed so far, not yet its final one),
each with Q17's early handover or the first champion's slow one. So the network and the handover are told apart.
A get-up **failed** if the robot doesn't stand at 6 s, or falls again before 8 s. Report failures and seconds spent not standing, by delay in four bands.

**Step 4, a delay that jitters.** A switch in a wrapper of the world, not in the track. The delay moves to a new value within J ms of the trial's mean every 2 to 6 readings; J is 0, 3 or 6. Readings never go back in time: when a newer one hasn't come, the last one stays.
Bodies: Q17's merged body and `q06`, on the same 70 trials (10 per family). The waist loop counts as broken if J = 6 costs the merged body 0.01 more than it costs `q06`, or raises its sway by 0.1. Then repair it: a lower gain, or a delay estimate that is refreshed.

**Then.** Search Q14's numbers again with the late senses, a restart after 5 s without success, and the handover time. Merge, and compare on 140 fresh trials from 500,000 to 999,999, drawn after the body is finished.

**Dropped if:** a new get-up fails no less often on unseen trials, or any family loses 0.01. **Target:** at most 1 failure in 400, +0.01 on the track.

Practice seeds 100,000 to 499,999. All comparisons on one machine. Nothing is frozen.
