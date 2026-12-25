# Plan, written before any repair was started

**Question.** Is a body that is cut into small parts, each with a stated purpose, inputs, entry, exit and checks, easier to repair than the same body in one piece?

**Why it might be.** A repairer has 15 minutes. Finding the place that matters and trusting that a change stays local should cost less when parts are small and say what they promise.
**Why it might not.** The one-piece body fits in one read (287 lines and a solver), a fresh Opus reads it in seconds, and the hard part may be finding out what happened to the robot, which no code layout helps with.

## Bodies (`bodies/`)

| Body | What it is |
|---|---|
| `rhythm` | Q12's evolved gait, unchanged |
| `planner` | Q03's whole-body planner. Only its senses were replaced, by the two files `rhythm` uses, so that all three read the world the same way |
| `parts` | `planner` cut into ten small files with a contract each, and a ledger that writes broken promises into the log. No number and no rule was changed |

**Same behaviour, checked.** Fed the same messages for whole trials, `planner` and `parts` give the same 12 commands to 1e-5 of full torque ([same.py](same.py)). The four trials: clean 710, weak_knee 711, payload 712, low_battery 713.

What "small parts" means here includes the words: names, units, comments and the ledger's notes in the log. The test can't tell which of these helps.

## Faults (`faults.py`, `faults.json`), sealed by this commit

| Fault | What happens at 10 to 16 s, and stays |
|---|---|
| `bent_encoder` | one hip-roll encoder reads 8 degrees too much |
| `hot_motor` | one hip-pitch motor weakens to 35% over 20 s |
| `low_battery` | every motor's torque is capped, sinking to 60% over 10 s |
| `bald_foot` | one foot loses its pad: friction 0.35 instead of 1.0 |

Leg and onset come from the seed. Sizes were chosen on 3 or 4 practice seeds (700 to 703) so that every fault costs both old bodies something (0.24 to 0.66 points). Two were made worse or milder for this: the encoder from 5 to 8 degrees, because at 5
`rhythm` lost nothing; battery and foot from 50% and 0.20 to 60% and 0.35, to leave something to repair. All on version 3 of the track (`play.py` scoring 3, no lag). No repairer sees a name, a size or the code.

The track's `ice` turned out to do nothing (the feet keep their own friction, and the simulator uses the larger one), so it isn't among the cases that must keep working. `plain` takes its place.

## Repairs

36 fresh agents (Opus 5.6, medium effort): 3 bodies x 4 faults x 3 repairers. Each gets [PROMPT.md](PROMPT.md), [INTERFACE.md](INTERFACE.md), the body and the log of one failing trial (seed 801, 802 or 803 for the three repairers,
the same for all bodies). 15 minutes and 20 practice trials, counted by [repair.py](repair.py). Six at a time: two faults, all three bodies each, so a slow quarter of an hour hits all bodies alike.
Waves: 1 encoder+motor, 2 battery+foot, 3 encoder+battery, 4 motor+foot, 5 encoder+foot, 6 motor+battery.

An agent stopped by a usage limit or a machine failure is set aside and replaced. One that did badly is not.

## Measures

Played on seeds drawn after the first wave, kept where the repairers may not look (see Checks), so that the machine can score at the lowest priority while later waves work: 12 trials of the failing case, 5 of each of the 6 cases that worked, patched and unpatched body on the same trials.

- **repair**: patched minus unpatched mean on the failing case, in points of score. Also as a share of what was lost.
- **harm**: the largest mean loss on any of the 6 cases that worked, 0 if none.
- **cost**: minutes, output tokens, practice trials, lines added plus removed, files touched.

**Main test: net = repair minus harm, `parts` against `planner`, paired by fault.** Difference of means per fault, averaged over the four; exact permutation of the labels within each fault (160,000 deals), two-sided, 0.05.
Everything else is a lead. If nets differ by 0.15 between repairers of the same cell, a true difference of about 0.17 would be found four times in five; less would probably be missed.

**I drop the idea** (small parts help) if `parts` is not ahead on net, or if it is ahead only through one fault. Because the score before the fault differs between `rhythm` and the others, comparisons with `rhythm` are leads only.

## Then: four in a row

Four agents repair the same body four times without a break, each repair with a new log, 15 minutes and 20 trials: `parts` and `planner`, each once in the order encoder, motor, battery, foot and once in reverse. Without the reverse order, a dear fourth
patch could simply be a hard fault. Reported: cost and net per position, and what the last body still scores on all four faults and all old cases. Two chains per body can only show something large.

## Checks

[watch.py](watch.py) records every file opened, [audit.py](audit.py) lists what each repairer touched outside its folder. Any hit is reported. Kit and faults are pinned in a separate worktree at this plan's commit.

## Changes after the start

- **Other failing logs, changed before any repairer was started.** On seed 801 `rhythm` walked through the bent encoder and the "failing" log scored 0.96. The logs now come from the first three seeds from 801 on where all three
  bodies score below 0.75: encoder 803, 805, 808; motor 803, 804, 805; battery and foot 801, 802, 803.
- **Scratch files, changed after wave 1 of 6.** The six repairers of wave 1 put scripts and backups in the machine's shared temporary folder. Names collided: one script imported another repairer's helper and crashed, one backup was
  overwritten. No body was mixed up. From wave 2 on the prompt says to keep scratch files in the own folder, and the temporary folder is cleared between waves.
- **Tokens** are the totals reported for each repairer, because this machine keeps no transcripts for audit.py to read.
- **A slow wave 2.** Scoring ran at low priority beside wave 2 (battery and foot, six repairers) and still slowed their practice trials. All six worked until the 15 minutes were over and were scored as the body stood at that moment; repairers in other
  waves took 3 to 8 minutes. It hit all three bodies alike. Scoring was stopped and never ran beside a repair again.
- **One repairer replaced.** The machine restarted in wave 4 and took the practice server with it. The repairer of `rhythm`, bald foot, seed 802 was set aside after 19 practice trials and a fresh one ran with wave 5.
- **Wave 5 run twice.** A usage limit cut off the first run of wave 5 before anyone had finished. All seven were set aside unscored and seven fresh agents did the wave.
- **Minutes** are each repairer's own time. The first version of the table counted until the whole wave was back.
