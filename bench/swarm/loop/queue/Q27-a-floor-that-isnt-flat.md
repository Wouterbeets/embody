# Q27: a walking test that is hard again, and honest about surprises

**Track** `robo12`, version 5. **Why** In 24 hours the walker went from 0.26 to 0.95 on version 3, and the tuned planner is at 0.96 in the search's own physics on version 4. The test is nearly full again. It also names all its troubles in advance: every builder
reads the same list, so nobody knows how a body does on a trouble that no card describes. That is the question a real robot asks.

**Do.**
1. **Floor.** Bumps and dips up to 3 cm, slopes up to 8 degrees, one step of 5 cm on some routes. The body isn't told, and has no camera. Check the size with the present champion: it should lose a third, not everything.
2. **Delays** from 0 to 20 ms (your `proposal/`), jittering within a trial.
3. **Two troubles at once** in one family, drawn from the known ones.
4. **A closed list.** Write six more troubles, each a line of physics from a robot's life, with a test that each one reaches the robot. Three go into the kit as a practice family called `strange`. The other three are used in exams only, under the same family name, and a trial that meets one is marked
   only in the judge's own record. Practice can't touch them: `loop.py run` with a practice seed must never draw them, and a test shows it. The code is public, so this holds only as long as builders don't read it; say so in the track file, and add the rule to the interface.
5. **Score.** Full marks at a speed no walker reaches today, falls and sliding as before, ceilings kept. Check it with Q11's skaters, a limp body and a body that stands still.
6. Baselines on 140 practice trials: champion of version 4, Q22's tuned planner, your own candidate, Q12's rhythm. Say how many trials an exam needs to see +0.02.

**Watch for** faults that do nothing: version 1 to 3 had an ice that never reached the feet. Every trouble gets a test that reads the changed quantity where the body feels it.

**Hand in** the kit folder, tests, track file with a suggested champion 0, and cards. Don't start the track.
