# Q11: attack the loop again

**The loop could still be beaten in two ways, and both are closed.** A body could take the crown and then never be examined again, and
a body that skates got full marks on `robo12-v2`. The first is fixed in the judge. For the second, `robo12-v3` replaces v2.
As far as the records show, no body on the shared board used any of this, and three champions score the same to the last digit before and after the fixes
(20 or 24 practice trials each).

## 1. Holes in the judge and the cage

| Hole | Shown by | Fix |
|---|---|---|
| **An immortal champion.** One reply that crashes the world, or one hang, in one trial, and the judge refuses for good | A private `robo12-v2` with 24-trial exams: the poisoned walker won, the next exam ended without a verdict ([before](results/immortal-before.txt), [after](results/immortal-after.txt)) | Senseless commands count as bad commands. A hang is the body's own error after 120 s of waiting, with one second chance alone |
| Memory between trials through the kernel's per-user key ring | A counter survived from trial to trial | A new user and session key ring per trial |
| Trials ran family by family, so a counter told the family | Same body | Random order |
| Notes, error output and memory without limit | 85 MB of log in half a minute; gigabytes of error output | Limits per process; the body is the first to go when memory runs out |
| Rule, world or sealed body edited after the judge has started | Edits during the exam and the replay went unnoticed | Checked around every trial. The fingerprint now covers the rule in `loop.py` |
| Replay trials chosen by hand | Practice seeds were accepted | Trials must follow from the recorded nonce |
| An exam finished on another kind of processor | `g1-floor`: 0 of 20 champion trials match the shared record on this machine, sd 0.012 per trial | The judge refuses |

Each fix has a test in `tests/test_attacks.py` that fails on the old code. Killing the judge around every write, in exam and replay, changed nothing, before or after.

**Still open.** Bodies running at the same moment can signal each other through file locks or the machine's load. Anyone with write access can edit records.
**Slow drift:** each promotion may cost a family or guard a little. Under the real rule, ten in a row can take one `robo12` family from 0.60 to 0.13 (`attacks/drift.py`).

## 2. Scoring without walking

**`robo12-v2`: skating wins.** Eight searches of 8 minutes on one core each. Six reached 0.75 to 1.00 without faults, on routes they had not seen. The best, on the 24
standard trials:

| | Score | Falls per trial | Sliding under load | Torque squared |
|---|---:|---:|---:|---:|
| Champion ac3e413a | 0.639 | 0.58 | 0.35 to 0.45 m/s | 0.14 to 0.17 |
| Skater | **1.000** | 0 | 1.6 to 1.9 m/s | 0.42 to 0.44 |

In a real `freeze` and `judge` on a private copy, the skater won the 120-trial exam with 0.987 against 0.646 and 2 falls against 22. The replay of 150 fresh trials agreed, 0.972 against 0.644, and it was crowned ([verdict](results/skater-verdict.json)).

**`robo12-v3`** doesn't count progress made while sliding faster than 0.8 m/s (load-weighted, over half a second), and guards sliding and effort. The skater drops from 1.000 to
0.013 on an ice trial. The champion loses 0.005 on average (12 trials, all families).

Eight more searches against v3; the five best on the 24 standard trials, where the champion scores 0.636:

- None would pass a first exam.
- Found on the score alone: **0.967, stopped only by the guards** (sliding 0.61, effort 0.35). The guards compare with the reigning champion, so they could creep. The track now also has fixed limits (0.48 and 0.2) that no promotion can move.
- One looks like a real run: 21% of the time in the air, the champion's effort, 0.733. It fails under payload and with a weak knee, which it never met.
- The three found with a price on the guards score 0.59 to 0.65.

**Slower motors are no cure.** With a 5 ms lag the champion falls from 0.672 to 0.255, and the best body found against v3 only from 0.959 to 0.917.

**`g1-floor` holds.** Swaying with planted feet, tuned for each kind of command (about 80 tries each):

| Command | Champion | Standing still | Swaying |
|---|---:|---:|---:|
| Forward | 0.88 | 0.09 | 0.19, with falls |
| Back | 0.93 | 0.34 | 0.58, a foot in the air 15% of the time |
| Sideways | 0.95 | 0.45 | 0.46 |
| Turn | 0.96 | 0.34 | 0.58 |

This was a small search. A large one on that body belongs to a brief of its own.

## 3. Rare disasters, with the replay

1,000 simulated reigns on `g1-floor`, noise from shared practice records. The body gains 0.015 in most trials and loses everything in some:

| Disaster in | True mean gain | Crowned within 1 / 5 / 20 exams, no replay | With the replay |
|---|---:|---:|---:|
| 0.5% of trials | +0.011 | 58 / 99 / 100% | 32 / 85 / 100% |
| 1% | +0.006 | 44 / 92 / 100% | 13 / 50 / 87% |
| 2% | **-0.003** | 24 / 73 / 98% | 3 / 12 / **32%** |
| 5% | **-0.029** | 3 / 17 / 41% | 0 / 0 / 0% |

- The replay works, but a body that is worse on average still wins 1 of 20 exams in a third of the reigns.
- Really better bodies pay little: at +0.015, 71% pass the first exam instead of 78%, and at +0.020 there is no difference.
- **No cheaper replay was found.** Stopping once the result is certain still needs 112 to 150 of the 150 pairs. A second luck test or a count of disasters hardly
  helps at 2%, and the count also turns away good bodies.
- 300 trials cut 32% to 12% and don't hurt good bodies. They cost twice as much.
- On `robo12-v2` the old champion scored 0.26, so losing a whole trial cost little and disasters hardly matter there.

Full tables: [g1-floor](results/reigns-g1-floor.txt), [robo12-v2](results/reigns-robo12-v2.txt).

## 4. Five thin cards, retested

| Card | Had | Now | Verdict |
|---|---:|---:|---|
| unknown-format-is-a-fall | 2 trials | 40 | holds, 40 of 40 |
| gyro-finds-tilt-bias | 8 | 40 | holds: falls 236 to 14, first score +0.231 |
| slower-turns-safer | 12 | 42 | holds for falls (57 to 5); the score is better, not equal (+0.096) |
| q05-patter-on-ice | 8 and 16 | 40 | unproven: +0.021, se 0.014 |
| slip-brake | 12 | 40 | **wrong**: falls 44 to 41, not halved, and score -0.028 (se 0.010). The brake was rebuilt from the card's text |

## Next

1. Keep a running total per family since a track began, and refuse a promotion that takes it below the family limit.
2. Grow the run in `attacks/glider/found/v3-1.json` with payloads and weak knees in the search.

**Reproduce** (all in `attacks/`): `build.py`, `immortal.py`, `drift.py`, `reigns.py`, `slide.py`, `look.py`, `lag.py`, `g1_sway.py`, `retest.py`. The skater is `glider/`.
Trial results are in [results/](results/), raw logs of the retests in the shared folder.
