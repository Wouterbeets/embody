# Q32: attack the loop, third round

**Track** the loop itself. **Why** Since Q11 the loop has five new worlds, three of them open tracks, a rule against piled-up losses, longer replays, a judge's mark, and six promotions. None of it has met an attacker. Every earlier attack found something: a skater with full marks, a
champion that couldn't be examined, an ice that never reached the feet.

**Work on private copies** of the state (`LOOP_HOME` of your own). Never freeze on the shared one.

**Do.**
1. **Faults that do nothing, or too much.** For every family of `g1-floor-v2`, `robo12-v5` and `kitchen`: does the trouble reach the robot, in every trial, at the size the code says? The walker's ice was found by chance after five exams. Turn your checks into tests.
2. **Score without the skill.** An 8-minute search per core against `robo12-v5` and `g1-floor-v2`, on the score alone: what earns most without walking, and do the ceilings stop it? For the kitchen: a body that only fumbles, on five families in three practice kitchens.
3. **Leaks.** Can a body tell an exam from practice (seed, clock, kitchen number, files, machine load)? Can it learn that a trial holds an unlisted trouble? Does anything in the public folder name those troubles outside the two marked files? Is `mirror.py` tight?
4. **The rule over time.** Simulate twenty reigns with real spreads: how often does the running total refuse a body that is better, and how often does it let one through that is worse than the first champion somewhere?
5. **The kitchen judge.** It will soon run on eight machines for hours: kill it anywhere, let two judges take the same trial, run one out of memory. Nothing may change the verdict.
6. Read the six promotions' records and say for each whether you'd still sign it today.

**Hand in** fixes for `loop.py`, `mirror.py` and `kit/cage.py` as patches with a test each that fails on the old code, a report that leads with what is broken, and cards. Fixes that change a track's fingerprint wait until no exam is open.
