# Q24: get up when the senses are late and the delay wobbles

**Track** `g1-floor-v2`. **Why** The merged controller (Q17) gains 0.025, and its one bad trial in 119 was a get-up at 20 ms of delay: it stood after 9.8 s, fell twice more and scored 0.05. One such failure in a hundred trials hides a real gain from an exam. Q14 tuned the get-up
network on the first floor, where senses are instant, and cut the falls from 25 to 4 in 200 runs. Nobody has joined the two.

**Start from** the reigning champion of `g1-floor-v2` and Q14's `candidate/`. Read both reports.

**Do.**
1. 400 get-ups with delays of 4 to 20 ms: count failures and seconds by delay, for the present get-up and for Q14's.
2. Search Q14's gains and offsets again with the late, noisy senses in the search. Give falls and slow starts a high price. Test the handover time to the walking network again, too.
3. Try an answer to a failed get-up: notice after about 5 s that it isn't working, relax, and start again from the new pose.
4. **A delay that jitters.** A real robot's delay isn't constant within a trial. Write it as a switch in a copy of the world, not in the track: 0 to 6 ms around the trial's mean, changing every few readings. Score the champion and your body with it.
   If the waist loop breaks, repair it.
5. Merge the best get-up into the champion and compare on 140 fresh practice trials.

**Watch for** gains on the plain floor that cost the weak leg or the payload. Compare bodies on one machine only: scores differ between kinds of processor.

**Target.** At most 1 failed get-up in 400, no family worse, +0.01 on the track. Hand in the whole body as `candidate/`, the jitter switch, and cards. Don't freeze an exam.
