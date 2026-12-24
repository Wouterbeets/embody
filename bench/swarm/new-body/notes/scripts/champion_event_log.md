# The champion's own event log

## Span and limits
Two logs: kitchens 1 to 11 (11,419 events) and K54, second visit (1,602). The first is really two logs. The driver erased bet results and status lines between kitchens, so **K1 to K10 keep only misses, phase changes and calls for engineers, almost without clock ticks. Only K11 (2.51 million ticks) and K54 (0.59 million) are complete.** I split the kitchens by tick resets, fixture positions and the ledger. A hold in K1 to K10 is therefore known by the task advancing, not by which motion did it. Attempts cut short by a restart leave no miss (50 restarts, counted from phase jumps). Seconds are simulated, at 500 ticks.

## New, or against a card
1. **The robot sank into the floor just after getting up** (`getup.md`, `falls.md`; `event_log_lessons.md` had it for the older body). A standing foot carries about 175 N. Three times both feet carried 1,200 to 2,400 N with the pelvis dropping: K11, 0.4 s after one getup was scored as kept and within 2.6 s of another, and K54 right after a restart. Soles pressed into the floor slab would do that (inferred). Two cleared within 3 s. The third ended only when the robot had been laid down again. Both K11 cases followed a normal start, 2 of its 17. None of the four collapses visible inside a task interrupted a reach; the fourth was the walk into an open drawer (`engineers_board.md`).

2. **Getup was kept 29 of 29 times** (K11 19, K54 10). From the end of the last task to standing took 1.1 to 1.5 s in all 23 starts that can be timed, including 0.2 s of required calm. The score hides item 1: "on feet" settles before the stand is proven.

3. **One attempt in seven held: 162 holds against 966 logged misses** in 171 task starts of K1 to K11. "First try" below means no logged miss.

| Task | Holds | Misses | Kept | First try |
|---|---:|---:|---:|---:|
| Microwave button | 19 | 7 | 73% | 13 |
| Open drawer | 25 | 10 | 71% | 17 |
| Coffee | 20 | 22 | 48% | 15 |
| Close drawer | 23 | 68 | 25% | 17 |
| Microwave door | 20 | 138 | 13% | 10 |
| Cabinet | 16 | 160 | 9% | 6 |
| Counter to sink | 16 | 197 | 8% | 10 |
| Faucet | 23 | 364 | 6% | 4 |

Closing a drawer is 79% without one K7 start.

4. **Misses came in long runs.** Ten task starts hold 723 of the 966. In 92 of 162 holds nothing was missed and in 29 one bet was; 15 took ten or more. Ten of those 15 came at most two misses after a restart, so probably after new code (inferred). The K5 cabinet (23) and first K11 faucet (15) held with none at all. K3, K5, K6, K9 and K10 show no restart before their eighth hold (`task_flow.md` said only K10).

5. **Trust stopped choosing.** It has a floor near 0.05, reached after about 20 misses. In K4 both sweeps sat at 0.050 and simply took turns for 108 misses; K7 alternated its two drawer pushes 31 to 31. In K2 and K4 one motion stood alone and repeated 187 and 60 times.

6. **The empty hand was known and ignored.** In K4, 59 of 60 `cab_pair` misses ended at the same step with the fingers closed to 0.011 to 0.015, an empty reading. The next try used the same place: its touch correction was zero in 97 of 98 cabinet-pair misses, and in all 364 faucet misses.

7. **A single bad stance costs more than any motion.** 262 of 294 blocked walks belong to two starts: the K2 microwave (227) and the K7 cabinet (35). Each held soon after a restart.

8. **Every logged miss in opening drawers was the hook** (10 of 10; `drawers.md` calls it first choice). Three stopped early on a worktop lip; seven ran to the pull. All three recorded holds, twice in K11 and once in K54, were the pinch.

## Why bets missed
- **Tipping guard: 322 of the 934 misses that record it.** K2 faucet 158, K11 sweeps 67, K7 drawer 62. In K2, 104 of the 158 fired in the first two steps, before any push: the stance was already unstable (inferred). In K11 it fired as the hand came down, 3.8 s into each bet, 61 times. The mirrored sweeps never held there; the other hand did, after a restart.
- **The guard works.** K7 pushed a shut drawer 62 times and the ledger shows no fall.
- **Touching nothing.**
  - K3 coffee: all 9 pokes and 15 of 16 search probes met nothing.
  - K4 sweeps: 91 of 108 never felt the worktop, yet ran to the end.
  - K54: all 15 rim strokes and 6 of 10 sweeps, likewise.
- **Microwave handle slipped or empty.** In K11 the first hand read empty or slipped in all 20 recorded pulls; ten of those had read as full just before.
- **Faucet:** 146 of the 200 misses without tipping reached the last logged step. The finger passed; nothing stopped it.

## Which motion finally held (K11 and K54 only)

| Start | Misses before | Held by |
|---|---:|---|
| K11 faucet, first | 15 (three motions, 5 each) | pin stroke, sixth try, no restart |
| K11 microwave door | 55 | far stance, after four restarts; it had missed 11 times |
| K11 counter to sink | 72 | wide sweep, other hand |
| K54 counter to sink | 25 | blade sweep, after four misses |

The microwave finish-only motion held 0 of 23 and the new inside entry 0 of 9 in K11; the plain door motion held 0 of 12 there and on its first try in K54. The two other faucet strokes held 0 of 19. All three recorded cabinet holds were the finish-only motion, so an earlier motion had opened a door (inferred). K11's second faucet hold left no result line.

## A hold did not mean a skill
74 task holds repeated an earlier one in the same kitchen. Of 35 that had first gone without a miss, 8 later missed. Of 39 that had missed, 19 missed again: K3's faucet took 2, 3, then 51.

## Where K11's 84 minutes went

| Use | Share |
|---|---:|
| Motions that missed | 39% |
| Walking | 31% |
| Folding the arm back | 13% |
| Looking | 12% |
| Motions that held | 4% |

A lost sweep took 3.8 s; the next came about 20 s later. In K54's 944 s sink task only 341 s were spent acting. Walks were kept 461 of 499 times, looks 234 of 234, withdrawals 197 of 197.

## Calls for the mind
152 calls: faucet 66, cabinet 32, microwave door 27, counter to sink 19, closing a drawer 6, coffee 1, opening a drawer 1. In K1 to K11, 111 of 149 repeated an earlier call from the same process, up to 19 times. Sixteen came from processes that had settled no attempt: K1 and K2 faucets (12), K7 cabinet (4), not found or not reachable. One came 2.8 s into K9, with 8 falls already counted. In K8 it counted 17 where the ledger has 7. The body's fall count flickers (inferred). K11 logged 213 wakes, 197 for misses and 16 for calls, none for a fall.

## K54 against K11
Seven of eight tasks missed one bet between them (the drawer hook) in 239 s. Everything lost was one object: 25 misses, one by tipping, against 67 of 72 in K11. In K54 the stroke finished and the object stayed.

## Refactor target
- Prove the stand for 3 s and watch foot load above twice normal before calling getup done.
- After two misses that ended the same way, change place or look; do not alternate.
- End a sweep that has not felt the worktop. Act on an empty grip.
- Log which motion held, the step it ended on and why, and never erase results between kitchens.
