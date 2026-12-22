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
| 10 m track | Claude Opus 5.6 | Kitchen 2 body | 13.74 s, then **3.47 s** | in progress | 0 |

The tasks are RoboCasa's: open and close a drawer, turn on a tap, start a
coffee machine, open and start a microwave, open a cabinet, and move an object
from the counter to the sink.

- **Competence carried over between models.** Generation 4 inherited a body
  that needed 3 h 20 to finish the kitchen and finished it in 39 minutes.
- **It carried over to other kitchens, partly.** Kitchen 2 moves every
  fixture. The visitor removed the fixed coordinates and trained a small camera
  network. In Kitchen 3 the same files, with no model connected, opened and
  closed a drawer, then stayed stuck on the tap.
- **Walking became running in one visit.** On the track, the inherited walker
  recorded an official 10 m time within three minutes. The visitor wrote a GPU
  trainer, and its first live running sprint took 3.62 s.
- **The kernel did not grow.** From the Fable life on, `embody.py` is the same
  95 lines as on `master`. The skills live around it.

## Read this before quoting it

- Everything is simulated. No real robot was involved.
- Each row is one life with one seed. These are demonstrations, not success
  rates, and the lives differ in more than the model. Time to finish mixes
  inheritance, a better model and new instructions.
- The Fable life was the fourth launch that evening. Three earlier ones were
  stopped within 23 minutes; the best had solved 4 of 8.
- The world never restarted for a fall. Solving a task loads the next one with
  the robot on the floor again. A guard did move the robot back to open
  floor when it was wedged in furniture: 21 times in the Fable life, 4 in
  generation 4 and 148 in Kitchen 2, many of those from a spawn bug in our own
  world code.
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
  the times to flatter a real G1. The track result here is a snapshot of a
  life that was still running.

## What is here

- `runs/*/`: the mission given to each visitor, the final body as installed and
  the world's own result file. Kitchen 3 has no body because it used Kitchen
  2's. The track body is the newest at the time of the snapshot.
- `runs/6-kitchen2-opus/self_events.jsonl`: the body's memory across the lives,
  including its tools, findings and dead ends.
- `harness/kitchen/`: the launcher, 500 Hz bridge, sandbox and simulator
  brokers. `harness/sprint/` holds only what differs for the track. The world
  itself is [`bench/robocasa/world.py`](../robocasa/world.py).
- [`labs/standup`](../../labs/standup): getting up, all-pose recovery and the
  GPU dojo.
- [`labs/play`](../../labs/play) and [`labs/swap_jepa`](../../labs/swap_jepa):
  two preregistered tests from 22 December. Neither improved ordinary
  performance.

The scripts contain paths from the machine they ran on. Raw telemetry, camera
frames and model transcripts are not published.
