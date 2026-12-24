# Plan: a walker for slow motors and late senses

Written before any body was scored on version 4.

**The world.** `kit/robo12late/`: version 3 plus two draws per trial, unknown to the body. Torque follows a command with a time constant of 2 to 8 ms,
and what the body sees is 2, 4, 6 or 8 ms old. Together 4 to 16 ms.

| Measured on | Delay |
|---|---|
| Minitaur, position loop on its microcontroller ([Tan 2018](https://arxiv.org/abs/1804.10332)) | 3 ms |
| Minitaur, loop through its main computer (same) | 15 to 19 ms |
| ANYmal and TYTAN, one delay fitted to the whole chain ([2509.06342](https://arxiv.org/abs/2509.06342)) | 7.5 ms |
| A new humanoid, step response of its leg joints ([2612.03747](https://arxiv.org/abs/2612.03747)) | 13 ms, median |
| Mini Cheetah's motor, current loop ([Katz 2018](https://dspace.mit.edu/handle/1721.1/118671)) | 1 kHz or more, so under 0.2 ms |

So good motors themselves are faster than our 2 to 8 ms; the drive, the bus and the computer are not. The time constant stands for that whole path. What is
measured is the total, and 4 to 16 ms covers it. I found no separate measurement of the two parts on one robot.

**Start.** Q12's walker (0.962 on version 3). The reigning champion is scored too.

**Three ways, the same number of search episodes each:**

| | Way | Why it might work | Drop it if |
|---|---|---|---|
| A | Search the gait numbers again with the delays in the search | lower gains leave more room for delay | under half of the delay-free score |
| B | Keep the gait; predict the state at the moment a command lands, from the body's own commands | the gait then sees the world it was tuned for | no better than A |
| C | Measure the delay from the first steps, then choose gait numbers that depend on it | a gait for 4 ms and one for 16 ms may differ | numbers barely depend on the delay, or the measurement is off by more than 3 ms |

**Changed after the first search had started, before any final score:** the track now pays up to 2.5 m/s instead of 2, because Q12's walker nearly fills version 3. A walker that circles a waypoint for a
full turn without coming nearer walks straight for a second. The search climbs progress without a cap, so it isn't affected.

**After the three ways:** all of them together (D), with the same number of episodes again.

**Seeds.** Search from 240000 up. Choose between finalists from 700000 up. The 120 standard trials only for the final comparison, in the real kit.

**Target.** 80% of the champion's delay-free score with the delays in, and at most 0.05 lost without them. I hold both the reigning champion's score and Q12's against it.
**Watch for** bodies that are only stiffer or slower: speed, falls, slide and effort are reported for each.
