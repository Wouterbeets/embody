# Do notes compound?

**Not shown, but the second generation leans that way.** The first notes did not help: fresh minds with notes built bodies scoring 0.83 (median), minds with nothing 0.88. After one round of better notes the order
turned round: 0.90 against 0.84. Neither difference beats luck with four bodies per arm.

**The best body of all 24 came from the second notes.** It scores 0.972 with 2 falls in 72 trials, was grown in 12 minutes and 60 practice trials from prose alone, and is in [candidate/](candidate/). On 24 standard
practice trials of today's track (`robo12-v3`) it reaches 0.940. The current champion, whose numbers were evolved over far more trials, gets 0.962. The candidate slides less than half as much (0.18 against 0.42). It is not
an exam candidate as it stands: it would have to win by 0.03.

**Every one of the 24 fresh bodies beat the champion they started from** (0.43 to 0.44), which also lost to standing still (0.49).

## Generation 1: 72 fresh trials per body

| Arm | Bodies | Median | Mean | Falls per trial |
|---|---|---:|---:|---:|
| cold: interface only | 0.896, 0.890, 0.872, 0.767 | 0.881 | 0.856 | 0.35 |
| notes: 11 cards | 0.854, 0.828, 0.827, 0.826 | 0.827 | 0.834 | 0.17 |
| code: the champion's files | 0.917, 0.817, 0.781, 0.746 | 0.799 | 0.815 | 0.98 |
| both | 0.884, 0.878, 0.865, 0.859 | 0.872 | 0.871 | 0.41 |
| *champion / standing still* | *0.436 / 0.492* | | | *2.67 / 0.32* |

| Comparison | Difference of means | Exact p |
|---|---:|---:|
| **notes against cold (main test)** | **-0.023** | **0.49** |
| both against notes: patch against regrow | +0.038 | 0.029 |
| code against notes | -0.018 | 0.69 |
| cards, pooled | +0.017 | 0.52 |
| code, pooled | -0.002 | 0.95 |

**Patch or regrow?** With the same first notes, patching won: all four patched bodies beat all four regrown ones. That was one of several side tests, so it is a lead. It holds for thin notes only. With the richer second notes two of
four regrown bodies beat every patched one, but no body was patched with those.

## Generation 2: 72 other trials, with the first generation's bodies on the same ones

| Arm | Bodies | Median | Mean | Falls per trial |
|---|---|---:|---:|---:|
| second cold | 0.874, 0.858, 0.825, 0.802 | 0.841 | 0.840 | 0.53 |
| second notes: 21 cards | 0.972, 0.926, 0.882, 0.809 | 0.904 | 0.897 | 0.21 |
| first cold | 0.897, 0.897, 0.871, 0.782 | 0.884 | 0.862 | 0.26 |
| first notes | 0.864, 0.833, 0.830, 0.826 | 0.832 | 0.838 | 0.14 |

| Comparison | Difference of means | Exact p |
|---|---:|---:|
| **second notes against first notes (main test)** | **+0.059** | **0.20** |
| second notes against second cold | +0.058 | 0.17 |
| first notes against first cold | -0.024 | 0.49 |
| second cold against first cold (should be nothing) | -0.022 | 0.54 |

The gap between notes and cold went from -0.024 to +0.058.

**What could have been seen.** With four against four, p falls below 0.05 only when every body of one arm beats every body of the other. That needs a true difference of about 3 standard deviations between bodies for an 84%
chance. Bodies in the second generation differed by 0.03 to 0.07, so only a gap of roughly 0.15 or more was within reach. Twelve bodies per arm would be a fair test of a gap of 0.06.

## What the notes did do

- **They prevented one specific disaster.** The telemetry changes into one of two layouts. Three of the eight cold minds had met only one of them, and their bodies score about 0.36 on the other, with 10 falls per trial. None of
  the twelve bodies grown with cards has this hole. It explains part of the second gap, not all: without that family, second notes lead second cold by 0.038 (p = 0.37).
- **They gave a faster start** (looked at afterwards, so a lead). The first practice trial to reach 0.8 was number 1 to 24 with notes (median 8.5) and 9 to 50 without (median 34), p = 0.002 over both generations.
- **In the first generation that start was not turned into speed.** The four `notes` bodies walk at 1.4 to 1.6 m/s and fall rarely. The first cards said that going faster causes falls, and said nothing about how to go faster. Three of the four cold bodies went
  faster and fell even less. Notes that only warn may have made builders timid; that is a guess.

## What the notes were missing

From the builders' own closing words, and from the logs:

| First notes | Second notes |
|---|---|
| the two layouts, field by field (all four asked) | what limits speed: stance hip torque, saturated by swinging the other leg |
| how to walk at all: every card was about steering or method | how close the feet may pass: 0.13 to 0.185 m, or the legs collide |
| what each family does | one number was too confident: the foot's twisting grip. The cards said 0.12 Nm per N; builders found 0.07, 0.10 to 0.12 and 0.13 |
| that the stance foot slips in yaw | control the height of the centre of mass, not of the pelvis (the best body's main lesson) |

The seven method cards inherited from other tracks were called no help by the reader who tested the notes.

## Second score, added later

`uptime * progress / 80`, where standing still earns nothing, was proposed after half of generation 1 had been grown. Everyone was told the original score throughout, so this is a second look at the same trials. It changes no
conclusion. Medians: cold 0.763, notes 0.658, code 0.635, both 0.751; then second cold 0.700, second notes 0.810. No body stands still. Tables are in [results/](results/).

## How far to trust this

- **Isolation.** From the fourth wave on, every file opened on the machine was recorded, and no mind opened another's folder or the world's code. For the first twelve bodies there is no such record, only the instruction and the
  absence of traces. Some of them left scratch files where a later mind could have found them; none of the final bodies reads anything beyond the state and its own files.
- **Wave 4 was started twice,** because a usage limit stopped its first four minds after five minutes. Those are not scored.
- **The kit changed during the first scoring.** The 243 affected trials were replayed on the original kit, and every score came out identical.
- **One mind chose which body to distil and wrote the cards.** The cards came from two bodies, as planned, but the writer had also read the other builders' closing words and the world's code.
- The minds stopped at 7 to 21 of 40 minutes, when their 60 trials were gone. Trials were the limit, not time.

## Cost

| Arm | Tokens per mind, thousands | Minutes until the last trial |
|---|---|---|
| cold | 270, 303, 274, 310 | 13 to 17 |
| notes | 208, 262, 298, 272 | 12 to 21 |
| code | 232, 218, 227, 202 | 7 to 9 |
| both | 250, 185, 221, 148 | 7 to 8 |
| second cold | 295, 240, 300, 223 | 12 to 16 |
| second notes | 204, 246, 267, 270 | 12 to 20 |

Tokens are the totals reported for each mind.

## What to try next

1. Grow 8 more bodies per arm, second notes against cold, on `robo12-v3`. That settles whether the gap is real.
2. Patch the candidate with the second notes. Patching won with thin notes and has not been tried with rich ones.
3. Give the evolved champion's number search to the candidate: its gait has never been tuned by a search.

Files: [PLAN.md](PLAN.md) with all changes after the start, [PROMPT.md](PROMPT.md), [INTERFACE.md](INTERFACE.md), the notes ([first](notes-1.md), [second](notes-2.md)), all 24 [bodies](bodies/), and [results/](results/) with every trial.
