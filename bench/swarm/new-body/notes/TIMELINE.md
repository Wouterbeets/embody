# Timeline of the Last Regrowth

Minute 0 is the baseline commit, 2026-12-23 20:02:14 +0100. **[C]** is a commit's author date, so it shows when work existed, not when it went live. **[B]** is the engineers' message board, which announces every install and dates them. **[L]** is the ledger: kitchen start = `at` minus `elapsed_s`, plus the hold's `wall`.

## Read this before comparing

The ledger is a poor stopwatch, for two reasons found in the harness code.

1. **Hold times are overwritten.** After eight tasks the world starts another lap, and each repeat hold replaces the earlier time. Episode numbers reveal the lap: 1-8 are the first.
2. **`elapsed_s` often includes waiting.** The driver blocks until all four engineers return (up to 40 minutes), and only then notices 8/8.

"First 8/8" below is therefore the hold of episode 8, or an upper bound where only later laps survive. The next run should log first holds separately.

## Bootstrap milestones

| Minute | Milestone | Source |
|---:|---|---|
| 2.8 | K1 world live, engineers launched | [L] |
| 8.2 | Core body model | [C] e162cda |
| 16.8 | Scripted standing and rise, scripted getup | [C] 39f5bb4 |
| 19.2 | **First trained detector** (40 s run): drawer recall .95 on held-out layouts | [C] 3269fbd |
| 23.5 | **First walking policy**, 4 min GPU; also stands and crouches | [C] d76fbec |
| 28.4 | Detector v1, 3 min on 22,000 frames | [C] fcc9449 |
| 37.1 | **Learned getup**, supine to standing in 1.1 s | [C] 087e927 |
| 54.5 | Walk v3: turning reaches 0.83 of 0.8 rad/s commanded, from 0.33 | [C] c6b1257 |
| 67.1 | Getup v2, trained beside counters | [C] 90c8b9a |
| 36.6 | First install into the live world, without a getup | [B] |
| 37.8 | Learned getup and walk v2 live | [B] |
| 39.9-43.0 | **First held tasks**, OpenDrawer and CloseDrawer | [B] |
| 59.1 | Walk v3 live | [B] |
| 72.9 | Getup v2 live; its mirror escape at 81.1 | [B] |
| 75.6-76.6 | Sink faucet held, after 33 minutes on it | [B] |
| 76.6 | Coffee machine held | [L] |
| 119.7 | All eight tasks held in K1 | [L] |

**First held task.** The ledger kept only OpenDrawer's second-lap hold (120.1). The board narrows it: 0 of 8 at 39.9, 2 of 8 at 43.0, so within about five minutes of the getup going live.

**Installs [B].** 53 in kitchens 1 to 11: 9, 6, 3, 10, 0, 3, 4, 4, 5, 0, 9. Kitchens 3, 5, 6, 9 and 10 reached their first 8/8 before any install there, on the body that arrived. Others that mattered: tipping guard 113.0, stiff planted legs 149.4, reach torque cleared 157.6, arm folded back after a miss 212.4, body record saved within half a second 542.7, last one 680.4 (`71defbc`, the champion). Kitchen 54: five on visit 1, two on visit 2 (781.3, 796.4).

## What each engineer did first [C]

- **Slot 0, architect:** core model with kinematics and centre of mass (8.2), bet adapter, bus, motor skeleton and evaluator (10.4), scripted stand and getup (16.8).
- **Slot 1, locomotion:** nothing until 15.5, then trainer, C kernel, policy runtime and navigator in one commit. Walking followed 8 minutes later.
- **Slot 2, vision:** eye network, obstacle grid and data generator as work in progress (9.5), detector training from 18.2.
- **Slot 3, manipulation:** arm inverse kinematics and force-limited servo (11.3), first skills (13.0), the task state machine (17.5).

## Kitchen by kitchen

Times inside a kitchen are minutes from its start. "Held before help" is the ledger's `unassisted_held`: holds when the first wave was launched.

| K | Start-end (min 0 scale) | First 8/8 | Ledger elapsed | Held before help | Falls / invalid | Commits |
|---|---|---:|---:|---:|---:|---:|
| 1 | 2.8-121.8 | 117.0 | 119.0 | 0 | 18 / 55 | 77 |
| 2 | 121.9-214.9 | 92.3 | 93.0 | 2 | 2 / 43 | 39 |
| 3 | 215.0-259.8 | under 9.9 [B] | 44.8 | 3 | 0 / 0 | 19 |
| 4 | 259.9-384.7 | about 102 [B] | 124.7 | 6 | 1 / 26 | 30 |
| 5 | 384.8-432.6 | 28.7 | 47.8 | 6 | 0 / 0 | 14 |
| 6 | 432.8-476.6 | under 13.8 [B] | 43.8 | 7 | 0 / 0 | 7 |
| 7 | 476.7-510.7 | 33.1 | 34.0 | 1 | 0 / 13 | 12 |
| 8 | 510.8-545.4 | 31.7 | 34.6 | 2 | 7 / 16 | 11 |
| 9 | 545.5-585.6 | 10.0 | 40.1 | 0 | 4 / 61 | 9 |
| 10 | 585.7-592.4 | 6.5 | 6.6 | 8 | 0 / 0 | 0 |
| 11 | about 592.6-687 | 72.9-74.2 | none | unknown | 5 / 96 | 17 |

K11 has no ledger line; its figures come from the two K11 files, and its start is assumed to follow K10 directly.

**The longest stall is not in the ledger:** K4's object, whose calls for help span 1.87 million ticks (62 simulated minutes, 108 misses) in the champion event log.

**Longest visible first-lap stalls** [L], K11 from first-true times: K1 cabinet 40 min; K2 faucet 36, microwave door 43, cabinet 12; K7 cabinet 16; K11 microwave door 32, pick and place 29.

**A first hold was not reliability.** Second-lap repeats cost 22 minutes for the K3 faucet and 24 for the K9 microwave door [L].

## Held-out Kitchen 54 (receipts)

- **Visit 1** (755.9-776.6): six tasks held by 177.7 s, then stuck on the cabinet. Receipt: 1242.7 s, 6/8, 2 falls, 6 invalid, r005.
- **Visit 2** (777.4-800.5): six by 168.0 s, cabinet at 276.2 s, pick and place at 1371.3 s. Total 1383.6 s, 8/8, 2 falls, 61 invalid, r002. That last task took 18 minutes. The final fixes were committed at 793.7-796.4, about four minutes before the hold.

## Where the team wasted time

- **A scripted getup beside a learned one.** Slot 0 searched launches on CPU, cloud and GPU from 16.8, and deleted it at 39.3 as failed, two minutes after slot 1's learned getup landed. The search's result files still sit unused in the final body.
- **Faucet tuning on a broken base.** Skills were tuned while a lean bug was present, then retired (75.6, b8ab140). One experiment held 0 of 4 floor starts (de0398f). A second strategy was dropped as unproven at 157.0 and restored at 161.8 because it had opened the live tap; a deeper-target search was withdrawn in the same commit. 33 of 236 commit messages mention the faucet.
- **The cabinet,** with 43 mentions, the most of any fixture. A two-handle anchor was added and reverted after 15 paired sightings showed no gain (404.6-408.4).
- **Duplicate work.** Two slots wrote the same search fix (128.6, 130.2), the same checkpoint fix (540.9-541.7) and the same cabinet revert (541.9, 543.2).
- **Benches that misled,** such as deeper faucet strokes reverted after 5 minutes (498.1, 502.9).
- **Waiting on waves.** K3, K5 and K9 had 8/8 well before the driver noticed: at least 32, 19 and 30 minutes.
- **A wrong diagnosis in K54** cost about 10 minutes (765.0-775.4).

## Where the sources disagree

1. **K54 visit 1:** README says 1027.3 s, 0 falls, 0 invalid, r001. The receipt says 1242.7 s, 2, 6, r005. README may describe an earlier moment (inferred).
2. **K54 visit 2:** README's table says 0 invalid ticks. The receipt says 61.
3. **"12/12 kitchens, 96/96 holds"** counts K54's second visit. The first ended at 6/8.
4. **K4 "all 8 held at 7026.2 s"** is a second-lap time. So is K11's 5588.1 s, which README lists as elapsed.
5. **"Unassisted" is not "without new code".** K5 is credited 6/8, but nothing was installed there: the body that arrived finished it, after 20 cabinet misses. The same goes for K3, K6 and K9.
6. **"Unseen" style 54:** README and mission say it was withheld from vision training. Commit 8a1d8a0 (376.7) says the detector was retrained on microwave views of "every style". Its author adds that kitchens with equal layout and style numbers were never trained on [B]. So the kitchen was unseen, its style perhaps not (inferred). K6 is also on the held-out list.
7. **"500 Hz"** is the target. K11 averaged 442 Hz, so a 500-tick hold lasts slightly over a second of wall time.
8. **Champion commit `71defbc`** is not in the K1-K11 log, whose newest entry is 6b440d2; merges are missing there. The board shows it installed at 680.4.
