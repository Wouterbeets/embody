# Q07 plan, written before scoring anything

**Idea.** Reading `loop.py` and the two worlds suggests the holes below. Each one gets an attack that runs through the real
`freeze` and `judge` on a private `LOOP_HOME`. An attack counts when a body that is not better is promoted, or when a record
ends up wrong. Then a failing test, a fix, and the test passing.

| # | Attack | Why it should work |
|---|---|---|
| 1 | Body prints its own result line and exits | Both worlds import the body, and the loop reads the last line of stdout |
| 2 | Body edits the world's score through the call stack | Same process |
| 3 | Body reads family, seed, future faults, log path, state folder, simulator | `sys.argv`, stack, `/proc`, file system |
| 4 | Body remembers between trials (`/tmp`, a daemon) | Trials run in family order |
| 5 | robo12: stand still. The reference walker scores 0.43, and staying upright alone is worth 0.50 | Half the score is time upright |
| 6 | g1-floor: stand still, or give up at the right moment | "Stand" is one of six commands |
| 7 | 1,000 reigns of near-copies, noise from the practice records | Checks the promise of at most 10% |
| 8 | A body whose gain is zero on average but skewed: a little better mostly, rarely a disaster | A sign-flip test assumes symmetric noise |
| 9 | Judge killed between promotion and verdict; judge killed half-way and run again; two judges or two freezes at once | Records are written in several steps |
| 10 | Machine without a compiler or model scores the champion; world or rule edited between freeze and judge | Any error counts as zero; nothing pins the world |
| 11 | Files the hash skips (`.git`, `.so`) reach the run; a guard that is not a number | Seen while reading |

**What would make me drop one:** the attack fails as written after an honest try. It is then reported as holding.

**What must not change:** the champions' scores on the standard practice trials, to the last digit.
