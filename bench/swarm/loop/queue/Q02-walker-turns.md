# Q02: corners at speed

**Track** `robo12`. **Why** The walker goes 1.6 m/s but only learned to steer in round one, by rotating the frame it walks in.

**Known.** Round one's steering body raised the score from 0.44 to 0.60 on 72 fresh trials and was still **rejected**: it fell 0.65 times more per trial, over the limit of 0.5
(exam `robo12/001`). Start from that body (`$LOOP_HOME/robo12/bodies/06e323f18a66b5f5`), and compare with it as well as with the champion. Turning the frame at 0.15 rad/s misses
waypoints, 0.5 worked best in a small sweep, and 0.8 fell more (11 falls against 2 in 9 trials). At 1.6 m/s and 0.5 rad/s it can't turn tighter than 3.2 m, but it must come within 1 m of
each waypoint, so it circles the ones it misses. The exam's logs are in the shared state under `robo12/exams/001/logs/`; they are spent, so read them freely.

**Do.** Slow down for sharp corners, choose the turning rate from speed and tilt, aim past the waypoint, and recover the turn after a shove.
The gait's 48 numbers can be set through `WALK_P`, so a small search over a few of them (step time, target speed, side placement) is fair game.

**Target.** +0.15 mean over the champion on 48 practice trials with no more falls than the champion.
