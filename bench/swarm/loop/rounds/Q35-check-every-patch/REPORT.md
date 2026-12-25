# Q35: one command that catches a bad patch

**Partial: stopped early at the project owner's request.** The command works and is ready to apply. Whether it makes a chain of repairs safer is **not answered**, and the long-body test was prepared but not played.

| Part of the brief | State |
|---|---|
| 1. `loop.py regress` | done, 12 tests: [regress.patch](regress.patch) |
| 2. Error rates | simulated; tried on 5 of the 16 real patches I had planned, out of Q25's 52 |
| 3. Does it help a chain? | 1 of 3 pairs repaired, **not scored** |
| 4. A long body | the kitchen body is cut into 60 files, same code; **no repair was played** |
| 5. A page for patching agents | done: [PATCHING.md](PATCHING.md) |

## The command

`loop.py regress TRACK BODY [--parent DIR] [--only CASE ...]` plays the patch and its parent on the same trials and prints one line per case: held, broken or not sure, with the worst seed.
Cases are the track's families plus the faults listed in `cases.json` inside the body or its parent, so a patch can't drop an old one. It looks after 3, 6, 12 and 24 trials and goes on only where the answer isn't clear.
The parent's trials are kept for the next try, and a case that was broken once gets more trials next time. It exits with 1 if something broke or a guard or ceiling was passed.

**Simulated error rates** ([rates.py](rates.py), 1,000 draws per row, spreads from 336 real cells of Q25):

| What the patch really does to a case | Called broken | Passed as held | Trials |
|---|---:|---:|---:|
| costs 0.1 in every trial | 100% | 0% | 3.5 |
| costs 0.1 on average, shaped like real harm | 90% | 10% | 6.2 |
| costs 0.1 on average through rare disasters | 73% | **27%** | 10.4 |
| nothing, trials identical (58% of real cells) | 0% | 100% | 6.0 |
| nothing on average, but noisy | 1% | 99% | 6.3 |

The rule was picked from 48 on these same cells, so expect it to do a little worse. These are rates per case. With ten cases, a clean but noisy patch would raise some false alarm in up to about one check in ten.

**On real patches** ([all 33 cases](results/q25-patches.md)), fresh trials, five of the patches with the largest known harm:

- Both large harms of Q25 were caught: all six cases that the bald-foot patch of `rhythm` broke (3 to 6 trials each), and the battery repair that a fourth patch switched off (6 trials).
- Four smaller losses, 0.05 to 0.07, were called broken too. Q25 had measured 0.01 to 0.10 there.
- Two cases passed where Q25 had measured a loss from one bad trial in five: 0.094 (weak knee, here six identical trials) and 0.067 (shove, here 0.002 on 12). The first may be a real miss of a rare disaster; more trials would tell.
- No false alarm rate can be read from this: the eight harmless patches weren't played.

**Time:** 3.1 to 11.8 minutes per patch with four workers, the parent's trials included, on a machine that was partly busy with other work. **That misses the brief's minute.** A clean patch with ten cases needs 120 trials at first and 60 when the parent's are known.

## The one pair of chains

Two agents (Opus 5.6, medium), body `rhythm`, faults in the order gritty knee, wind, side load, late leg; 25 minutes and 240 trials per repair for both.

- **The agent with the command ran it in the last repair only.** In the first three it spent 170 to 212 trials, nearly all on the failing case. So this pair says little about the command even once it is scored.
- **In the fourth repair it said "held" nine times out of nine.** Eight cases were identical in all six trials and `payload` in five of six: the late-leg patch stays silent elsewhere. It took 108 trials and 8.9 minutes with two workers.
- **The agent never read that answer.** Its session was interrupted during the run, it started a second one, and its last batch queued behind it. My server printed only at the end; `loop.py` prints each line as it comes.
- That check also gives the only figures on seeds the agent hadn't tuned on. After three repairs: gritty knee 0.87, wind 0.83, side load 0.76 (6 trials each; the untouched body wasn't played on those seeds).
- Both agents reported large gains in practice on all four faults, on seeds they partly tuned on. The agents' own scores are not a comparison of the arms.
- The agent without the command went past its time in the fourth repair, so its entry is the copy taken at 25 minutes. The other was charged 279 trials of 240, because a check is charged when it ends.

The bodies after each repair are in [chains/](chains/).

## The long body

[kitchen/parts](kitchen/parts) is the kitchen champion's Python cut from 16 files into 60, each headed by a contract. [same_code.py](kitchen/same_code.py) finds 367 functions, methods and classes identical and four split ones equal once put back together.
On 24,000 made-up states both gave the same commands (the cutting agent's own check). It was never run in a kitchen. The kitchens do install on this kind of machine (`bench/swarm/kitchens/setup`).
To run the parts, copy the champion `3e9b927f891aec3f`, delete its `.py` files and put these in.

## Next agent, in this order

1. Apply `regress.patch`. It leaves the exam rule, `trial` and `run_all` alone.
2. Score the pair: `chains/` against `rhythm` and against each other, 8 fresh trials per cell, as in [PLAN.md](PLAN.md).
3. Play the eleven old patches that are left, the eight harmless ones first: they give the false alarm rate.
4. For pairs 2 and 3, make the check part of handing in a repair. Offered as an option, it was skipped three times out of four. The faults are public now, so seal new ones.
5. Kitchen repairs: pick three scenes the champion loses (Q13's report lists them), and allow about 45 minutes each, since a missed trial takes 10.

**What breaks if you change the rule:** `ONE_MORE` sets how many identical trials pass a case. At 0.3 a clean patch needs 3 trials instead of 6, and rare disasters pass 46% of the time instead of 27%.

Raw logs are outside the repository, in the round's shared folder.
