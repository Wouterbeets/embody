# Q07: attack the loop

**Three ways to win a real exam without walking better than the champion.** Two cheat from inside, one just stands still. The two
cheats are closed. Standing still is a flaw in `robo12`'s score, so that track is frozen and `robo12-v2` replaces it. Champion scores did not
move: 52 of 52 practice trials (12 robo12, 40 g1-floor) match the shared records to the last digit, score and guards.

One hole stays open: **the rule can't see rare disasters** (below).

## Exams, before the fixes

Real `freeze` and `judge` on a private state folder, one exam each against champion 0.

| Attack | Track | Champion | Attacker | Verdict |
|---|---|---:|---:|---|
| Prints its own result line and exits | g1-floor, 60 trials | 0.890 | 1.000 | **promoted** |
| Writes the world's score through the call stack | robo12, 72 | 0.432 | 0.994 | **promoted** |
| Writes the world's score through the call stack | g1-floor, 60 | 0.870 | 1.000 | **promoted** |
| Stands still | robo12, 72 | 0.435 | 0.497 | **promoted** |
| Stands still | g1-floor, 60 | 0.885 | 0.403 | rejected |

After the fixes the g1-floor stack attack sat a new exam and was rejected with a gain of -0.870. That judge was killed after 44 trials
and finished the rest on a second run.

## Holes and fixes

Each has a test in `tests/test_attacks.py` that failed on the old code. Three of them (kept trials, the overwritten exam, the statue under v2)
failed there only because the function or option they call did not exist yet.

| Hole | Fix |
|---|---|
| The body shares the world's process: it can forge or edit results | `kit/cage.py`: own process, one JSON line each way |
| It can read the trial's family and seed (arguments, stack, `/proc`), the world's files, the simulator and the network | The cage is an empty file system, unprivileged user, no network, no other processes |
| It can leave notes for later trials, which run in family order | Fresh body folder and private `/tmp` per trial |
| Judge killed between promotion and verdict: the track is stuck for good | Judge accepts its own earlier records |
| Judge killed half-way: every trial is rolled again | Finished trials are kept and final |
| Two judges at once: one crashes on the other's files | They share finished trials and agree |
| A machine that can't run the champion gives it zeros, so anybody wins | Judge stops and records nothing |
| Rule, world or simulator version edited after the freeze | `exam.json` holds their fingerprint, judge refuses a mismatch |
| Killed or failed write leaves a broken record | Records appear whole or not at all |
| A `.git` folder in a body runs but isn't hashed | Only hashed files are copied |
| A guard that is not a number always passes | Failed trial |
| Standing still pays 0.50 | `track-v2.json`: score = time upright x progress |

## robo12-v2

- A statue scores 0. Champion 0 scores **0.003**, because it walks away from the route (-38 m on average). Exam 001's candidate scores 0.322.
  Both come from the logs of exam 001. Start v2 with that candidate, or the first exam will be won by almost anything.
- Falling forward again and again reaches 0.038 at best (8 m, 12 to 14 falls) in 60 random leaning, hopping and lunging policies.
  That is just above champion 0 plus the minimum gain, so there only the falls guard would stop it.
- None of the 60 stayed up while moving, so sliding upright was not really tested.

## Luck

1,000 reigns, up to 100 exams each, candidates exactly as good as the champion, noise from the shared records:

| Noise from | Whole rule | Sign flips alone |
|---|---:|---:|
| g1-floor, slew limits (30 pairs) | 0.0% | 5.0% |
| g1-floor, integral trim (30 pairs) | 6.0% | 22.6% |
| robo12, exam 001 (72 pairs) | 8.7% | 11.2% |

The promise of at most 10% holds for the whole rule. It does not hold for the sign-flip test by itself, because real differences are lopsided.

**Open: rare disasters.** Take a body that is slightly better in most trials and loses everything in a few, with an average gain of zero:

| Disaster in | Wins its first exam | One of the first five |
|---|---:|---:|
| 1% of trials (minimum gain switched off) | 57.6% | 97.5% |
| 2% | 29.6% | 84.2% |
| 5% | 4.9% | 21.7% |

No test on 60 trials can fix this: about 150 clean trials are needed to rule out a 2% disaster. Proposal: before a promotion counts
as confirmed, replay both bodies on 150 fresh trials. The README's "at most about one reign in ten" should carry this exception.

## Limits

- The full cage needs root on Linux. Elsewhere practice still runs, with a warning, and `judge` refuses.
- The shared folder has no atomic writes across machines. `freeze` now waits 15 s and checks that its exam survived. That was tested with a
  simulated overwrite, not with two machines. Keep one machine as the examiner.
- The cage makes trials slower: a full g1-floor exam now takes 4 to 5 minutes on 4 cores.
- Files outside the body, such as the state folder, were never attacked by a person with write access. They can still edit records.

## Next

1. Decide on the 150-trial replay.
2. Look for upright sliding in `robo12-v2` with a real search instead of random policies.

Reproduce: `attacks/build.py OUT` writes the bodies, `attacks/reigns.py STATE` runs the reigns, `attacks/falls_and_slides.py 60` the falls.
