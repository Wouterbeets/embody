# One body, four generations, three kitchens and a running track

21 and 22 December 2026. A simulated Unitree G1 with 43 motors starts flat on
its back on a kitchen floor. A visiting model writes programs for it, then
leaves. The programs keep running at 500 Hz, and the next visitor, often a
different model, inherits the body and its memory.

[Watch Kitchen 2, all eight tasks](kitchen2.mp4) (2.5 minutes, no sound).

## What happened

| Life | Mind | Started from | Tasks solved | Time to last new task | Falls |
|---|---|---|---:|---:|---:|
| Generation 1, Kitchen 1 | Gemini 4 Neon | motors off, no skills | 2 of 8 | 45 min | 11 |
| Generation 2, Kitchen 1 | Gemini 4 Neon | generation 1 | 4 of 8 | 3 h 56 | 122 |
| Generation 3, Kitchen 1 | Gemini 4 Neon | generation 2 and lab work | 4 of 8 | 3 h 39 | 244 |
| Generation 3, Kitchen 1 | Claude Fable 5.2 | the generation 3 body | **8 of 8** | 3 h 20 | 203 |
| Generation 4, Kitchen 1 | Claude Opus 5.6 | the Fable body | **8 of 8**, two laps | **39 min** | 119 |
| Kitchen 2 | Claude Opus 5.6 | generation 4 | **8 of 8** | 3 h 06 | 42 |
| Kitchen 3 | **none** | Kitchen 2 body, unchanged | 2 of 8 | 13 min | 32 |
| 10 m track | Claude Opus 5.6 | Kitchen 2 body | 13.74 s, then **1.87 s** | 3 h 22 | 38 |
| Kitchen 3, hands in sight | Claude Opus 5.6 | Kitchen 2 body | **6 of 8** | 53 min | 69 |
| Kitchen 4, merged body | Claude Opus 5.6 | track and hands bodies, merged | 4 of 8 so far | 4 min | in progress |

The tasks are RoboCasa's: open and close a drawer, turn on a tap, start a
coffee machine, open and start a microwave, open a cabinet, and move an object
from the counter to the sink.

- **Competence carried over between models.** Generation 4 inherited a body
  that needed 3 h 20 to finish the kitchen and finished it in 39 minutes.
- **It carried over to other kitchens, partly.** Kitchen 2 moves every
  fixture. The visitor removed the fixed coordinates and trained a small camera
  network. In Kitchen 3 the same files, with no model connected, opened and
  closed a drawer, then stayed stuck on the tap.
- **Walking became running in one visit.** See [the track](#the-track).
- **The body learned to know its own hands.** See [hands in sight](#hands-in-sight).
- **The kernel did not grow.** From the Fable life on, `embody.py` is the same
  95 lines as on `master`. The skills live around it.

## The track

One life of 3 h 40, stopped by choice. The inherited body could only walk. The
visitor wrote a trainer for one RTX 4090, and the first running version went
live after 39 minutes.

| Minute | Best official 10 m | Top speed |
|---:|---:|---:|
| 2 | 13.74 s | 0.74 m/s |
| 40 | 3.62 s | 2.89 m/s |
| 60 | 2.53 s | 4.24 m/s |
| 82 | 2.26 s | 4.76 m/s |
| 122 | 1.98 s | 5.39 m/s |
| 202 | **1.87 s** | 5.77 m/s |

476 of 575 finished sprints were official. Of the others, 89 drove a joint past
Unitree's published speed for more than 10 ms and 10 fell while braking. Four
more fell before the line. The last version tightened its own motor limit to
stop the overspeed.

**Getting up.** Two hours in, we asked for about ten different get-up moves, with
the body joining whichever one the fall had already brought it closest to. The
visitor replaced twelve files of separate rolls, kicks and escapes with one
library, one selector and one learned player.

| | Before | After |
|---|---:|---:|
| Live, fall to standing, median | 13.3 s (16 trips to the floor) | 1.2 s (9 trips) |
| Simulator, 60 held-out falls, walking within 5 s | 37% | 97% |

The first live get-up failed. A foot was trapped under the floor (see below) and
the body lay still for three minutes, until the visitor reproduced the state,
tested a fix and installed it. The "after" column starts from that version. The
new get-ups do not catch more falls before they reach the floor.

## Hands in sight

The camera network mistook the robot's own hands for handles, so the body used to
stop looking once it reached for something. We asked for the opposite: predict
where the hands must appear in every picture, compare, and keep looking.

- Joint angles alone now predict palms and fingertips. Live, seen and predicted
  palms differ by about 2 pixels.
- On ten kitchens the network never trained on, objects reported on the robot's
  own body fell from 0.151 to 0.020 per picture. It also finds slightly fewer
  real parts (85% to 83%).
- Comparing prediction with sight exposed a timing fault: the eye placed old
  pictures on the present body. The tap, missed for 25 minutes, turned on 16
  seconds after the fix went in. A later check showed that the clock, not the new
  hand vision, moved the tap to the right place.
- The microwave door needed the visitor to put back a position it had deleted by
  mistake. Both cabinet doors opened but the task was never scored.
- In paired simulator runs the new body solved some tasks the old one did not, but
  with one run each and mixed results between versions. That is not a success rate.

[`account.json`](runs/9-kitchen3-hands-opus/account.json) is what this life offers
to the others: what it learned, its dead ends and how to check it in another body.
It is a draft from about halfway through.

## Two lives, one body

The running life and the hands life grew apart for an evening. We joined their
files with an ordinary three-way merge. They had changed three of the same files,
and one line conflicted. No model took part.

Nine paired simulator starts, no model connected: drawer, tap and coffee machine
in Kitchen 3 and in layout 52.

| | Merged | Hands | Track | Kitchen 2 |
|---|---:|---:|---:|---:|
| Tasks solved, of 9 | **4** | 2 | 0 | 2 |
| Tap, of 3 | **3** | 2 | 0 | 1 |
| Falls | 3 | 2 | 11 | 4 |

On the track the merged body matched its parent: 6 of 6 sprints official, best
1.87 s, and walking within 5 s after all 60 test falls. The track life had become
much worse in kitchens without anyone noticing. One run per start, so read this as
a hint. The rows are in [`result.json`](runs/10-merged-body/result.json).

**Kitchen 4.** The merged body then woke in a kitchen it had never practised in.
Before its visitor changed anything it opened the drawer after 19 seconds, closed
it, turned on the tap and started the coffee machine, all within 4 min 14 s. The
guard freed it once from a cupboard door. After that it stuck at the microwave.
The life is still running.

**Next.** `harness/speedrun/` sends one body through a new kitchen after another and
calls a model only when it is stuck or done. It also fixes our own start position,
which laid the robot down inside furniture in 4 of the first 8 kitchens we scanned.

## Read this before quoting it

- Everything is simulated. No real robot was involved.
- Each row is one life with one seed. These are demonstrations, not success
  rates, and the lives differ in more than the model. Time to finish mixes
  inheritance, a better model and new instructions.
- The Fable life was the fourth launch that evening. Three earlier ones were
  stopped within 23 minutes; the best had solved 4 of 8.
- **The floor is too thin.** Kitchens and track stand on a slab 40 mm thick. A hard
  landing can push a foot through it, and the simulator then holds the foot
  underneath with about 2,400 N. No real floor does this. In most of the track's
  live falls a foot was already too low just before. The kitchens have the same
  floor, so some of their falls and slow recoveries probably share this cause.
- The world never restarted for a fall. Solving a task loads the next one with
  the robot on the floor again. A guard did move the robot back to open
  floor when it judged it wedged: 21 times in the Fable life, 4 in
  generation 4, 148 in Kitchen 2 (143 during one task with a spawn bug in our own
  world code), 3 in the last Kitchen 3 life and 3 on the track. The guard also
  counted hard contact with the floor itself, so the three on the track, where
  there is no furniture, were false alarms.
- People and other agents left notes during several lives.
- In Kitchen 1 the last task was solved by raking the object into the sink. The
  RoboCasa check accepts that. It was not a grasp.
- Kitchen 3 was stopped at 30 of 45 minutes. Its layout, in another style, was
  one of about 60 kitchens used to train the camera network, so it is a kitchen
  the body never practised in, not one it had never seen.
- The simulator limits motor torque but not joint speed. In saved frames from
  three kitchen lives, joints were driven past Unitree's published speeds in
  0.07% to 0.27% of frames, almost always while falling or getting up. Knees
  reached about 2.4 times their limit. The get-up moves may not work on
  hardware.
- An official sprint must stay upright and in lane, end in a standing stop and
  keep to those joint speeds. Motors still do not weaken with speed, so expect
  the times to flatter a real G1.
- The live track world stalled for about 4.5 minutes when the computer ran short
  of memory. That is not counted as a fall.

## What is here

- `runs/*/`: the mission given to each visitor, the final body as installed and
  the world's own result file. Kitchen 3 has no body because it used Kitchen
  2's.
- `runs/8-*` and `runs/9-*` also hold the visitors' own findings and the notes we
  sent them while they worked.
- `runs/10-merged-body/` is the merged body and `runs/11-*` the snapshot of its
  first life. Both use a floor 1 m thick, so their falls do not compare with
  earlier lives.
- `runs/6-kitchen2-opus/self_events.jsonl`: the body's memory across the lives,
  including its tools, findings and dead ends.
- `harness/kitchen/`: the launcher, 500 Hz bridge, sandbox and simulator
  brokers. `harness/sprint/` and
  `harness/hands/` hold only what differs. `harness/sprint/kit/clutter.py` is a
  furnished practice room where the robot may use only its own camera. The world
  itself is [`bench/robocasa/world.py`](../robocasa/world.py).
- [`labs/standup`](../../labs/standup): getting up, all-pose recovery and the
  GPU dojo.
- [`labs/play`](../../labs/play) and [`labs/swap_jepa`](../../labs/swap_jepa):
  two preregistered tests from 22 December. Neither improved ordinary
  performance.

The scripts contain paths from the machine they ran on. Raw telemetry, camera
frames and model transcripts are not published.
