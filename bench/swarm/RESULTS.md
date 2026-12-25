# Swarm results, 24 and 25 December 2026

About a hundred agents worked on one simulated robot for a day. This page has every line of work: what came out, how it was tested, how it compares
with published scores, what failed, and what was still open when we stopped on 25 December. Each section links to the full report.

**Status of this page:** first version. Work marked *partial* was still being wrapped up when it was written.

**Everything here is simulation.** No real robot was used. No GPU was used either: every run was made on cloud machines with 4 CPU cores.

## The short version

**What worked**

- **Precise hand work.** On all 11 DexJoCo tasks our bodies score 100% from camera images. The best published method, PyRUA-Dex, averages 88.5%. It gets less help than ours ([details](#1-hand-tasks)).
- **Sports.** 12 of 14 HumanoidBench events pass the benchmark's own mark. Basketball is one of them only when the robot rehearses in a copy of the simulator ([details](#2-sports)).
- **A new body grown from prose notes** gets up from the floor, walks and did all eight kitchen tasks in two practice kitchens ([details](#5-the-new-body-grown-from-notes)).
- **The self-improvement loop** crowned six better controllers by sealed exam. Good notes made fresh builders much better: 0.81 against 0.55 ([details](#7-the-self-improvement-loop)).
- **A few real tries go a long way.** Three to ten tries spent on correcting the robot's own simulator beat every other use of them, in 12 of 12 hidden worlds ([details](#8-learning-a-hidden-reality-from-a-few-tries)).
- **One robot with all skills** shot five baskets and then did all eight kitchen jobs, in 3 of 4 kitchens ([details](#4-one-robot-with-all-skills)).

**What did not**

- **Extra senses gave no gain in real RoboCasa kitchens.** Touch, wrist cameras and lidar helped in the plain test kitchen only.
- **Three repairs of the kitchen champion, joined, hold as many tasks as the champion** in kitchens they were not tuned in: 38 of 48 each.
- **Cutting a controller into small parts did not make it easier to repair.**
- **The G1's better walking brought nothing in the kitchen.**
- **Three HumanoidBench results fall short:** the high bar is far below its mark, the powerlift score comes without any lift, and basketball without rehearsal stays under the mark.

All negative results are collected [below](#negative-results-in-one-place).

## How to read the numbers

- **Fresh** means seeds, kitchens or trials that nobody used for tuning, played after the body was frozen. **Practice** means the opposite and flatters the result.
- "Held" in a kitchen means that a task stays done for one second.
- "Told the positions" means that the body is given where objects are. "From images" means that it works that out from camera pictures.
- **Minds** are Claude Opus 5.6 at medium effort, unless a section says that a script played the mind.

## 1. Hand tasks

Report: [fine-motor/](fine-motor/README.md). How the images are read: [PIXELS.md](fine-motor/PIXELS.md).

**DexJoCo, 11 tasks, 150 fresh episodes each, success in %**

| Task | Ours, told the positions | Ours, from images | PyRUA-Dex | Best policy trained on human demonstrations |
|---|---:|---:|---:|---:|
| hammer_nail | 99.3 | 100 | 98.0 | 84.7 |
| click_mouse | 100 | 100 | 98.7 | 85.3 |
| pick_bucket | 100 | 100 | 99.3 | 84.0 |
| pinch_tongs | 99.3 | 100 | 100 | 57.3 |
| fold_glasses | 100 | 100 | 88.0 | 72.0 |
| water_plant | 100 | 100 | 92.0 | 88.7 |
| bimanual_unlock_ipad | 100 | 100 | 100 | 52.0 |
| bimanual_hanoi | 100 | 100 | 99.3 | 24.7 |
| bimanual_assembly | 100 | 100 | 34.0 | 4.7 |
| bimanual_microwave_cook | 100 | 100 | 97.3 | 73.3 |
| bimanual_photograph | 100 | 100 | 66.7 | 56.7 |

**The harder setting, `rand-full`:** one camera moved, other lights and table tops, from images only.

| Task | Ours | PyRUA-Dex | Best trained policy |
|---|---:|---:|---:|
| hammer_nail | 100 | 88.0 | 38.7 |
| click_mouse | 98.7, then 100 on new seeds after a fix | 98.0 | 74.0 |
| pick_bucket | 100 | 91.3 | 78.7 |
| water_plant | 100 | 79.3 | 75.3 |
| bimanual_unlock_ipad | 100 | 99.3 | 32.7 |
| bimanual_photograph | 98.7 | 47.3 | 23.3 |
| pinch_tongs, fold_glasses, bimanual_hanoi, bimanual_assembly, bimanual_microwave_cook | not finished, *partial* | 91.3, 83.3, 95.3, 19.3, 98.0 | 28.7, 39.3, 33.3, 1.3, 69.3 |

**These are not like-for-like wins.** PyRUA-Dex ([paper](https://arxiv.org/abs/2611.33144)) is the fair rival, since there too a coding agent writes the programs without demonstrations. It is told less than ours:
its cameras are uncalibrated, it uses a general segmentation model, and it knows no object shapes. Our eye was trained on labels from the simulator, and knows each object's shape and where the fixed cameras stand.
The trained policies had 100 human demonstrations. We used none.

**Other hands**

| Bench | Ours | Published | Comparable? |
|---|---|---|---|
| ALOHA transfer cube / insertion | 100 / 100, told the positions | 95.9 / 83.2 | No: theirs work from images |
| Adroit door, hammer, pen, relocate | 100, 99.3, 99.3, 99.3, told the positions | about 90, 99.0, about 90, about 90, without demonstrations | Partly: the 99.0 is from images |
| Unitree G1's own hands: hammer, bucket, mouse | 100, 99.3, 100, told the positions | none exists | The robot stands on a 16 cm step. From the floor it finishes only 3, 1 and 9 of 40 |

**Turning things in the hand (Shadow Hand), touch off / touch on.** Both sides know the object's true pose. Ours and theirs both learned by practice.

| Task | Ours, 150 seeds | Ours, 1,000 more | Published |
|---|---:|---:|---:|
| Egg | 94.0 / 94.7 | 93.3 / 97.1 | 82 / 83 |
| Block | 49.3 / 64.7 | 45.3 / 66.1 | 30 / 43 |
| BlockRotateXYZ | 94.0 / 93.3 | 91.9 / 93.2 | 92 / 93, so a match and not a win |
| PenRotate | 88.0 / 88.0 | 80 on 400 practice seeds | 27 / 32 |

**What touch was worth.** For the learned in-hand skills it helps: about 21 points on the block, 4 on the egg and 2 on BlockRotateXYZ, and learning is faster. The first two rest on one practice run per side.
For the written plans that grasp or push something they can see, it added nothing measurable. With joint readings made imperfect, it rescued one body of five, the iPad (31 to 60 of 60).

**Failures and cautions**
- PenRotate is a memory of 1,573 practised moves. It works because the pen always starts the same way. The first Adroit pen body was such a memory too: it scored 100, then 50 with the start shifted by 2 mm and 2 degrees. It was replaced by one that watches the pen.
- BlockRotateXYZ: planner episodes mixed into practice made learning slower, and holding the grip still at the goal did not help.
- In-hand turning still loses objects after they reach the goal: 101 of 146 failures.
- With rough joints and no touch, the assembly body falls to 22 of 60 and the iPad body to 31 of 60. How rough real joints are is a guess.

## 2. Sports

Report: [sports/](sports/README.md). No human motion data was used.

**HumanoidBench (Unitree H1 with hands), mean of ten final seeds by the official referee**

| Event | Pass mark | Best published | Ours |
|---|---:|---:|---:|
| run | 700 | 634 | **931** |
| walk | 700 | 800 | **966** |
| stand | 800 | 809 | **976** |
| hurdle | 700 | 126 | **923** |
| stair | 700 | 131 | **951** |
| slide | 700 | 437 | **955** |
| pole | 700 | 658 | **985** |
| maze | 1200 | 272 | **1811** |
| crawl | 700 | 957 | **985** |
| balance_simple | 800 | 62 | **970** |
| balance_hard | 800 | 48 | **901**, 2 of 10 fall |
| basketball | 1200 | 42 | **1319** with rehearsal; **1171** and **1084** without, both under the mark |
| highbar | 750 | 36 (note) | **435**, under the mark |
| powerlift | 800 | 254 | 347, **without lifting the bar** |

- **Basketball passes only with rehearsal:** the robot tries throws in its own copy of the simulator and picks one that goes in. The published learners had no such copy. Without it, the two finals made 9 and 8 of 10 baskets. On unused practice seeds the same versions made 156 of 160.
- **High bar:** the note in the table is that 36 comes from a PPO curve that is identical for 17 different events in the benchmark's file, so we do not trust it. DreamerV3 reaches 8. Our ten seeds were kind: 40 practice seeds average 369.
- **Powerlift is a loophole in the reward.** Standing still beside the bar pays 347. Two attempts to lift it failed.
- **More help than the published learners had:** shaping rewards, a stride clock, left-right symmetry, and knowing the fixed courses by heart.
- **Courses it had never seen:** with a lidar model it passed 50 of 50 pole fields and 50 of 50 mazes, with random layouts. The body that knows the benchmark's course by heart passed 0 and 4 ([report](sports/events/unknown/README.md)).

**Our own events for the Unitree G1.** No published scores exist. Ten final seeds, unless marked as practice.

| Event | Result | Simple baseline |
|---|---|---|
| Tennis ball for distance | 27.5 m mean | 3.3 m |
| Tennis ball at targets 3 to 8 m away | 52 of 60 within 25 cm | |
| Javelin, 300 g, overhand | 13.7 m mean | no legal throw |
| Table tennis | 85 of 100 returned | |
| Batting | 98 of 100 hit fair, 66 m mean | |
| Penalties into an empty goal | 41 of 50 with rehearsal | 16 without rehearsal |
| Goalkeeping | 81 of 100 saved with rehearsal | 22 without, 9 standing still |
| 100 m | practice only: 16.8 s mean, 12 of 12 finish. A faster runner takes 15.1 s but 3 of 12 fall | 20.5 s for the first version |
| Standing long jump | practice only: 1.70 m mean, 24 of 24 valid | |
| Running long jump | practice only: 2.35 m mean, 12 of 12 valid, with about 50 s of rehearsal per try | |
| High jump | practice only: 0.95 to 1.00 m over four seeds | |

**Lessons from failures.** Three times a runner fell only under the judge, because practice physics had left out a contact between two body parts. Retraining one skill in a chain broke the skill after it. Eight practice seeds hid faults that eighty showed.

## 3. Kitchens

The body is the champion that was finished before this work began. Report: [kitchens/](kitchens/README.md).

**The unchanged champion in the ten held-out kitchens, one visit each: 54 of 80 tasks held.** In the two kitchens it had been fixed in: 16 of 16. In the eight new ones: 38 of 64. Four kitchens were cleared completely, two of them new. There were 4 falls.
The main obstacles are wall cabinets, which stopped it in 5 of 10 kitchens, and drawers with small round knobs. One visit says little: in one round 4 of 11 repeated trials changed between held and not held, in another 2 of 37.

| Repair | On fresh scenes | Report |
|---|---|---|
| Round knobs, by a live mind woken twice | Kitchen 42 went from 0 to 6 of 8. Kitchen 36 went from 8 to 2, because of a tap that is a coin toss for both bodies | [knob-mind](kitchens/knob-mind/README.md) |
| Drawers: notice a failed move and change it, joined with the above | 16 of 16 trials on eight new drawers. On the 16 scenes where the champion is stuck, the rule alone held 27 of 32 trials and the champion 2 | [Q20](loop/rounds/Q20-change-your-mind/REPORT.md) |
| Microwave button | 20 of 20 in ten new kitchens. The champion had 19 of 20 there | [Q26](loop/rounds/Q26-press-the-button/REPORT.md) |
| Wall cabinets | 8 of 12 opened in fresh kitchens, against 5. *Partial* | [Q18](loop/rounds/Q18-open-the-cabinet/) |
| All of these in one body | **38 of 48, the same as the champion**, though quicker: 36 s against 47 s | [Q29](loop/rounds/Q29-one-kitchen-body/REPORT.md) |

**Taps** stay unsolved in some kitchens. A live mind practised on one for 600 s and did not open it. *Partial*: [tap-mind](kitchens/tap-mind/).

**Extra senses**

| Sense | Plain test kitchen | Real RoboCasa kitchens |
|---|---|---|
| Wrist cameras | 77 of 80 kitchens done, against 63 without. Still a gain with inaccurate arm joints and crooked cameras | 13 of 15, against 14 without |
| A real grasp instead of a push | 89 of 96, against 75 | 24 of 40, against 30. No gain, and slower |
| Touch, added to the same grasp | no gain shown, in four tests | no gain shown |
| Lidar and motion sensor | replaces the simulator's exact position without loss | 13 of 15, against 14 |
| All together | 40 of 40, against 29 | 12 of 15, against 14 |

None of the differences in real kitchens is beyond luck. A camera for the wall cabinet was not built: with perfect aim given to it, the robot opened 8 of 12 instead of 7.
Reports: [senses](sensors/results/README.md), [wrist cameras](sensors-wrist/README.md), [grasp and touch](sensors-hands/README.md).

**When touch and notes matter:** when something is hidden *and* no other sense tells it. In a task built for this, touch gained 31 points with imperfect joints and 0 with perfect ones ([report](when-senses-matter/README.md)).

**Faults we found in our own test kitchens.** A camera sat 10 mm too low; the floor in kitchens above 10 let the feet sink in; some starts put the robot beside a hole or inside furniture. Results made before each repair are marked in the reports.

## 4. One robot with all skills

"Could you please shoot five hoops, and then cook some dinner?" One G1 with the kitchen champion's skills and a learned throw. Report: [one-robot/](one-robot/README.md).

| Body, four kitchens, one outing each | Baskets | Kitchen jobs | Falls | Whole stories |
|---|---:|---:|---:|---:|
| Skills called one after the other | 20 of 20 | 6 of 32 | 0 | 0 of 4 |
| With six written handover rules | 20 of 20 | 26 of 32 | 5 | 0 of 4 |
| *Four other kitchens:* champion's skills, with the rules | 20 of 20 | 22 of 32 | 0 | 1 of 4 |
| *The same four:* repaired skills, with the rules | 20 of 20 | **28 of 32** | 0 | **3 of 4** |

- **The gain came from the moments between skills**, not from retraining: walk to the job's place first, take the hand back the way it came, come back later to what failed.
- **With a language model planning** from the spoken sentence, given as text: 5 of 5 baskets and 7 of 8 jobs, one outing, one fall. This is a demonstration and not a score.
- **A freer request failed.** The plan was right, but the cabinet and the microwave door stayed shut. No food was ready to grab.
- One outing per kitchen and body, and most of these kitchens had been used in development. Nothing is really cooked.

**Fetching skills when they are needed** ([report](skill-registry/README.md)). A robot that can only walk installs a skill on the way. With a mind choosing, 118 of 120 picks were right and people got what they asked for in 117 of 128 outings; a small sentence encoder managed 38 of 128.
In the first round all four rules with a pass mark failed in some part. A sprint labelled as a kick went unnoticed in 6 of 6, until the request brought its own check.

## 5. The new body, grown from notes

The old kitchen body was distilled into prose and its code sealed away. A new one grew from a blank file. Report: [new-body/](new-body/README.md).

| Test | Result | Kind of kitchen |
|---|---|---|
| All eight kitchen tasks in one visit (version 10) | 8 of 8 in kitchen 1 (134.6 s) and kitchen 3 (180.5 s); 6 of 8 in kitchen 32 | practice |
| Four fixture tasks in a row (version 9) | all four in 3 of 3 kitchens, no falls | new to every skill |
| Faucet / coffee, one task each | 8 of 10 / 9 of 10, no falls | never tuned on |
| Counter to sink, with a stand-in eye | 16 of 20 | new |
| A fresh agent mends one saved failure | 10.5 minutes, three code lines | |

**The planned comparison with the old body was not decided when this version was written.** It was to be ten held-out kitchens, one visit each, against the old body's 54 of 80. *Partial.*

**Cautions**
- The body reads its own position from the simulator, as the old one did.
- Until 24 December, 20:45 UTC, a mistake kept the lidar from reaching the body. Results before that which say "lidar on" were made without it.
- Short tap levers close to the spout are not solved. The cabinet in kitchen 32 was missed because the eye saw the door the wrong way round. Version 11 repairs that.
- Extra senses did not help getting up: 97 of 100 with them, 96 without.
- Of three walkers grown side by side, the ones that stood shoves better or placed their feet better did not do better at the tasks.

## 6. Walking and getting up

**The kitchen G1, on a plain floor**

| Step | Result on fresh trials | Decided by |
|---|---|---|
| 30 minutes of CPU search over 62 numbers of the walking network | 0.883 to 0.913 | exam, promoted |
| Controller regrown from notes around the same networks | 0.895 to 0.923 | exam, promoted |
| Harder floor, senses 4 to 20 ms late: merged controller | 0.849 to 0.867 | exam, promoted |
| Get-up tuned with late senses | failed get-ups 59 to 15 in 1,000, but the track's score did not move (+0.001) | no exam |
| Walk tuned with late senses (Q30) | 0.898, against 0.873 on 140 fresh trials | no exam yet, *partial* |

**The regrown controller that won the first floor collapses when its senses are late.** On the harder floor it scores 0.23. An 8 ms delay alone takes plain walking from 0.96 to between 0.15 and 0.29. The first floor had perfect timing and hid that.

**The new body's get-up** rose cleanly in 190 of 200 fresh starts and passes all 49 fixed bench trials.

**The 12-motor walker**

| Track | Before | After | What changed |
|---|---:|---:|---|
| version 2 | 0.256 | 0.639 | steering, repaired senses |
| version 3, sliding no longer pays | 0.639 | 0.952 | gait numbers found by search |
| version 4, slow motors, late senses, real ice | 0.760 | 0.952 | a walker that plans ahead, grown from notes, then tuned |
| version 5, slopes, bumps, strange troubles | 0.42 | 0.70 | practice only: feels the slope (Q31), on different trials. *Partial* |

The first three rows are sealed exams, each confirmed by a replay.

## 7. The self-improvement loop

Report: [loop/](loop/README.md). Board of champions: [BOARD.md](loop/state/BOARD.md). A body is frozen, then its exam is drawn; a winner must win a second time. **Seven exams: six promotions, one rejection.** The rejected body scored higher and fell more.

**Do notes compound?** ([Q03](loop/rounds/Q03-do-notes-compound/REPORT.md), [Q21](loop/rounds/Q21-do-notes-compound-again/REPORT.md))

| Fresh builders got | Mean score of their bodies |
|---|---:|
| nothing but the interface | 0.55 |
| second notes | 0.81 (p = 0.0002, 8 bodies against 8) |
| third notes | 0.93 on other trials, against 0.82 for the second (p = 0.03) |
| second notes and the old code | 0.98 |

- The first, thin notes did **not** help. Notes that only warn made builders timid.
- The true gain is between 0.11 and 0.26, because this round's builders without notes did worse than an earlier round's.
- A gap in the record of opened files was found afterwards. No sign of copying was seen.

**Attacks on the loop.** Three rounds ([Q07](loop/rounds/Q07-attack-the-loop/REPORT.md), [Q11](loop/rounds/Q11-attack-again/REPORT.md), [Q32](loop/rounds/Q32-third-attack/REPORT.md)) found that bodies could win by forging their score, by standing still or by skating, and that a champion could make itself impossible to examine. All of these are closed.
In the third round the kitchen judge gave wrong scores when machines failed (2 of 3 runs; 0 of 4 after the repair). Still open: a body that is slightly better nearly always and loses everything in 2% of trials can win by luck.

**How repairable is a body?** ([Q25](loop/rounds/Q25-how-patchable/REPORT.md)) Fresh agents with 15 minutes won back 79% of the lost score in the one-piece planner and 75% in the same planner cut into ten parts. What the body knows about its own physics mattered more than how its code is cut.
One patch out of four in a row undid an earlier one. A command that checks every patch (Q35) was *partial*.

## 8. Learning a hidden reality from a few tries

One simulator plays reality, with hidden faults. The robot has another, wrong one to practise in. Report: [hidden-reality/](hidden-reality/REPORT.md).

| Use of the real tries | 3 tries | 10 tries | 30 tries |
|---|---:|---:|---:|
| correct the own simulator from what was mispredicted | **0.786** | **0.796** | **0.806** |
| change the body directly on reality | 0.739 | 0.738 | 0.736 |
| pick the best of eight ready bodies | 0.726 | 0.733 | 0.742 |
| no real tries, practice in random worlds | 0.738 | | |
| ceiling: unlimited practice in reality | 0.839 | | |

- Passed by a rule fixed beforehand: better in all 12 hidden worlds at 10 tries.
- The corrected numbers are mostly not the true ones. The simulator learned to predict well, not to describe the fault.
- A body fitted to one reality does worse in another (0.700), so it should not be copied between robots.
- **Limit:** the robot sensed its own speed and height almost perfectly. The same test with only a real G1's senses is *partial*.

## 9. Teaching by showing and telling

| Question | Answer | Report |
|---|---|---|
| Does advice get a stuck search moving? | Yes: 34 against 4 successes in 100. But the model's own advice did as well (36), and so did "wrong" advice (45) | [Q04](loop/rounds/Q04-show-and-tell/REPORT.md) |
| Is a sentence about a hidden fact worth more? | Yes on one robot of three (32 against 8). **Not shown** for the pooled questions | [Q16](loop/rounds/Q16-teach-what-it-cant-guess/REPORT.md) |
| Did the sentence fail, or the body? | The body. With a hand it can steer: 83 against 19 | [Q23](loop/rounds/Q23-a-body-that-can-obey/REPORT.md) |
| Can it learn to empty a dishwasher? | Yes: the finished skill did 99 of 100 fresh jobs with one plate. Our sentences did **not** clearly beat the model's own advice (88 against 82) | [Q28](loop/rounds/Q28-empty-the-dishwasher/REPORT.md) |

- **No person has taught the robot yet.** We wrote every sentence, and we knew the answers. Three clips with one question each are ready for a person: [clips](loop/rounds/Q28-empty-the-dishwasher/clips/README.md).
- A false sentence stopped the search completely: 0 in all 16 searches. A mistaken tip about bending the knees raised falls.
- In the dishwasher, advice made the last stage quick to start and then held it back at 62, while most untaught searches found a better way and reached 100.
- A full rack with places that are 2 cm wrong (Q36) was *partial*.

## 10. Harness versions

Which changes to [hypothesis-harness](https://github.com/wouterbeets/hypothesis-harness) help? Reports: [versions](harness-variants/README.md), [control benches](harness-control/README.md), [non-robot benches](harness-nonrobot/README.md). In nearly all of these runs a script played the mind.

| Bench | First version | Now on main |
|---|---:|---:|
| Nine small worlds, mean score | 0.610 | 0.817 |
| Wakes of the mind, same worlds | 178 | 144 |
| Kitchen bench, one bet per task | 0 of 7 tasks | 7 of 7 in 11 of 12 runs |
| Causality, a bet per job | not possible | 6,155 (hand-tuned rival 6,211) |
| G1 in real time, mind takes 5 s, upright | 31.5% | 70.8% |

- **Most useful changes:** scores that fade, so old wins do not outvote new failures; a fresh action on every step of a longer bet; and `--live`, which keeps the body acting while the mind thinks.
- **A change that did harm:** sleeping through familiar misses. It looked good on our own small worlds, was merged in pull request 1, turned a pass into a fail on an older bench, and was removed again.
- **Real-time G1 with a live mind: 64.4%.** The published mean is 80, on a faster machine. On the same machine embody's own runtime reached 31.0% with a scripted mind.
- With 57 real minds the scores hardly differed. A good mind works around the harness.
- **Still failing:** the paced security monitor without `--live`, the 200 ms fold and the fastest room world. A second robot, robo_evo, shows no gain and stays below its published 90. Pantheon and Zomboid could not be run.

## Negative results in one place

| Question | Result |
|---|---|
| Does touch help grasping, with perfect joints? | No, in every test of a written plan |
| Do extra senses help in real RoboCasa kitchens? | Not shown; the champion already finishes 14 of 15 |
| Does the real grasp beat the push in real kitchens? | No: 24 against 30 of 40, and slower |
| Do three kitchen repairs add up in new kitchens? | No extra tasks, only speed |
| Do the tuned legs help in the kitchen? | No: 16 against 14 of 24, within luck ([Q15](loop/rounds/Q15-tuned-legs-in-the-kitchen/REPORT.md)) |
| Does looking again late in a reach help, with real contact? | Not shown. Using every frame did at least as well ([Q08](loop/rounds/Q08-late-look/REPORT.md)) |
| Do small parts make a body easier to repair? | No |
| Do thin notes help? | No |
| Is regrowing better than patching? | Level with thin notes or worse. Notes plus code gave the best bodies |
| Does a person's sentence beat the model's own advice? | Only where it holds a fact that the model can't guess and the body can act on |
| Does a better get-up raise the floor score? | No, though it fails four times less often |
| Can the robot lift the bar, or hold a handstand on the high bar? | No |
| Do more precise feet, or steadier legs, help the new body's tasks? | No |

## Unfinished when we stopped

*To be completed from the threads' closing summaries.*

- **Hand tasks:** `rand-full` for five tasks; second practice runs for egg and block.
- **Sports:** the faster 100 m, and final seeds for all track and field events.
- **Kitchens:** the cabinet, the tap, practice on many different doors (Q34), and a check of the kitchen exam itself (Q37). The kitchen track has had no exam.
- **One robot:** an exam on six untried requests.
- **New body:** version 11's kitchen visits and the comparison in ten held-out kitchens.
- **Loop:** Q09, Q30, Q31, Q33, Q35 and Q36.
- **Hidden reality:** the test with a real G1's senses.
