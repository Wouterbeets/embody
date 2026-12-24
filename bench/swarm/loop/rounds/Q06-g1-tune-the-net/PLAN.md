# Plan, written before any candidate was scored

**Question.** Can a CPU improve the trained walking network by moving a few numbers, on five kinds of trouble it is never told about?

**Speed, measured first.** `tools/fastg1.c` plays the kit's world, the champion's controller and the score in one C loop. On ten practice
trials seven scores agree with the kit to 0.004. The other three drift apart, because contact physics is chaotic and the two runs differ in the
last digits. On 4 cores it plays about 790 short episodes a minute (7 s, starting where the get-up hands over) or 270 full ones. The kit's own loop does about 55.

**Method.** Evolution strategies: mirrored perturbations, every candidate of a generation plays the same episodes, equal numbers from all five
families, new episodes each generation. Scores are the track's, minus a price for effort above the champion's and for being down when a short episode ends.
Changes are symmetric between left and right, since no family prefers a side.

**Ideas, one at a time.**

1. *Last layer and motors*: per-joint output bias, action scale, kp and kd (62 numbers after symmetry). It could work because the simulator, the hands and
   the hidden loads differ from training, which shifts how far each joint sags under its target.
2. *Input scaling*: how the network hears its commands and its measured speed (offsets and gains on a few inputs). It could work if the walk is
   systematically slow or fast for its command.
3. *Low-rank change to the last layer*, on the main directions of the last hidden layer. More freedom, more episodes needed.

**Seeds.** Search: 100,000 to 899,999. Selection: the best five of a search are scored again on full episodes from 900,000 to 999,999, which the
search never plays. The standard 40 practice trials are only for the final comparison.

**Drop an idea** if, after 60 minutes of search, its best point gains less than 0.005 on the selection trials, or gains only by losing more than 0.01 in one family.

**Stop** at the target (+0.015 on 40 practice trials, no family more than 0.01 worse, effort no higher), after three ideas without gain, or after 6 hours.
Then report the learning curve either way.
