# What the event logs know

## Role and limits
The champion's own log is read in `champion_event_log.md`. These lessons come from three logs of the generation before it: the kitchen 2 log (317 events, including two earlier kitchen 1 lives), the sprint log (32) and the kitchen 3 log (25). They hold **no single bet results, wakes or trust values**, only the engineers' findings, two solve audits and four fall-timing reports, so I could not recount the kept rates. Trust the mechanisms more than the rates.

## New, or against a card
1. **A "miss" often did the job, or changed the scene.**
   - Kitchen 1 cabinet: the seventh live hook pass was first written down as another miss (0 of 7). It had cracked the door, and the next sweep held.
   - Kitchen 3 coffee: the pass was counted a miss. The success flag came on about half a second after it ended.
   - A missed drawer pull can leave the drawer about 13 cm open; the next pass, aimed at the old place, pushes it shut.
   - The cabinet sweep held 4 of 4 on an open door and fell 4 of 4 on a closed one, in simulation. The body could not see which it was.

2. **The wall-cabinet door has a tipping angle.** The card says only that it "snaps". On one kitchen 1 door, robot away: released at 0.40 rad or less it shuts itself in 2 to 4 s; released at 0.50 or more it swings on to 0.845 rad and rests there. So a door found at 0.84 rad (where the champion's pull ends) need not have been pulled that far (inferred).

3. **A hinge past its stop is a physics artefact, not a push too far.** A finger wedged between bar or frame and door, with a stiff arm, threw hinges to between -5.3 and +3.7 rad and the robot with them. Several read as success. One hook version did this in 3 of 12 starts; an earlier one, with a softer curl and the finger slipped out before the arm dropped, in 0 of 24. The K54 door at 2.73 rad, which the cabinet card calls over-pushed, looks like the same thing (inferred). Never count a run whose joint left its range.

4. **Feet get trapped in the floor.** No card says so. The floor is a slab 40 mm thick, and a hard landing can push a sole through it. On the sprint track 12 of 18 live falls began with a sunken foot; one body lay stuck about 3 minutes. The operator says kitchens have the same slab. Steady pulling did not free the foot. A quick two-pose swing of the leg did: real falls went from a median of 5.0 to 3.1 s to walking, and cases over the joint speed limit from 10 to 1 of 62. The old getup card condemns the whip; its gain was the fault, not the idea (inferred).

5. **Some falls belong to the world.** In one revision 2 of 19 physics-guard episodes struck a standing robot, and it fell both times. Another guard lays the robot down after 3 s of deep or very hard contact, typically a hand still hooked when a pass ends. Each cost 70 to 110 s. Clear the hand first.

6. **A reflex step during a reach did not help.** Old cards say the catch was off during tasks because it voided bets. It was also tested: armed, one faucet motion solved 1 of 4 instead of 2, another 1 of 4 both ways, with no fewer falls. The counter blocks the step, and a braced lean looks like a fall. The champion's 16-to-1 result came from hand pulls, so test its guard on leaning reaches.

7. **An object knocked to the floor ends the task.** Blind sweeps pushed the ice cube off the counter. That life spent its last 14,500 s on that task without solving it. In simulation, two-handed floor picks reached 14 of 36 and the whole chain 2 of 8. The handover claims two full laps (16 solves); the audit shows 15 advances and the last notes still call the task unsolved.

8. **The same seed does not give the same scene.** The object appeared left or right of the sink from one process to the next. Contact passes also vary.

## What came before falls
- **Slow topples.** Median warning before upright fell below 0.5, by report:

| Falls | Below 0.97 | Below 0.90 | Foot unloaded |
|---|---|---|---|
| 12 | 1.58 s | 0.80 s | 0.16 s |
| 8 | 0.94 s | 0.50 s | 0.06 s |
| 5 and 6 (may overlap) | 3.0 s | 1.58 s | 0.06 s |

Tilt warns early; foot unloading, too late.

- **Posture.** In overhead and faucet reaches the pelvis crept about 10 cm toward the counter and the heels rose 5 to 10 cm, hooked or not. The fall came at the retreat or the first step.
- **Handover.** Seven of seven simulated microwave passes fell once walking took over. Folding the arm before stepping gave 0 of 4 falls against 1 of 4. Folding *slowly* beside a counter was worse.

## Repairs that changed the result
- Capture-step reflex, 24 standing pushes: 14 falls without, 6 with the first version, 0 with the second. Live, 12 of 12 catches stayed up in 663 s.
- Rolling the wrist so the finger curls toward the door: past the tipping angle in 5 of 12 starts, against 4 of 28.
- Centring the stance in its measured, lopsided safe region: settling took 13 s instead of 60 to 130.
- Reading the second side view, which the code had ignored, with other eye fixes: microwave depth error 44 to 6 mm, one run each.
- Trying the next identical button: one coffee machine had missed 8 of 8 on the same one. The new coffee card lacks this.

## Repairs that changed nothing (do not repeat)
- Looser microwave-button tolerance: 5 of 8 clean, 3 falls.
- Eleven random drawer-hook variants: 0 of 5 each, original 1 of 5.

## How the engineers fooled themselves
- **Small samples.** A floor grip scored 3 of 5, then 0 of 10 on a fresh seed. Another fell from 4 of 4 to 39%.
- **Tidy starts.** A drawer pull scored 12 of 12 from the ideal posture and about 1 in 3 from a real walk-in; a faucet stroke 2 of 2, then 0 of 2.
- **Installing in mid-step** caused one fall. Three later ones, while aligning or standing, did not, once the reflex existed.

## What kept coming back
- Of 15 audited advances only 9 were clean stands. Five had a foot unloaded during the hold; two had the body low or down (one run had both). The score does not notice.
- Wake causes are not recorded. Goals written repeatedly show what returned: floor pick 9 times, fall-catching with the refactor 7, one cabinet 6.

## Refactor target
Log every pass: start pose, scene before and after, contacts, cause of ending.
