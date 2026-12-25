# Map of the body

`python servo.py` reads one JSON state per line (500 Hz) and answers each with one JSON line; `bet.act` in it is the command for 43 motors.
Every file starts with its contract: inputs, outputs, start, end, failure signs, who relies on it, numbers with units.
All modules lie flat in this folder. `skills.json` holds the motions as data.

## From camera to motor command

    state line -> servo.py -> motor.py (Body: asks every rung, once per tick)
      core_senses.py    state -> derived features (balance, heading, fall)
      vision.py         camera frame -> eye_detector.py (net) -> eye_sightings.py -> tracks -> eye_answers.py
      obstacles.py      range ring and feet -> map, routes
      tasks.py          anchor from tracks (task_sight.py) -> phases and walking goals (task_approach.py)
                        -> skill (task_choice.py) -> attempt (task_act.py)
      nav.py            walking goal -> velocity -> whole_body.py -> loco_policy.py (learned legs)
      manip.py          skill steps (hand_steps.py, hand_probe.py) -> hand reference -> hand_ik.py -> hand_command.py
      stance.py         legs that stay put under a working hand
    -> bet_loop.py picks one proposal (tier, then want * trust) -> robot_core.py limits it -> answer line

## Where to look for a skill

| Task | Code and anchor | Motion in `skills.json` | What the eye does for it |
|---|---|---|---|
| OpenDrawer, CloseDrawer | `skill_drawer.py` | drawer_hook, drawer_pinch; drawer_push | class drawer |
| OpenCabinet | `skill_cabinet.py` | cab_* | class door; `leaves` in `eye_answers.py` |
| OpenMicrowave | `skill_microwave_door.py` | mw_open, mw_far, mw_in, mw_finish | class mw_handle, and the buttons |
| TurnOnMicrowave | `skill_microwave_button.py` | mw_poke, mw_scan | class mw_start |
| TurnOnSinkFaucet | `skill_faucet.py` | faucet_* | class faucet; vote in `eye_tap.py` |
| StartCoffeeMachine | `skill_coffee.py` | coffee_* | class coffee; vote in `eye_tap.py` |
| PickPlaceCounterToSink | `skill_sink.py`, `pickplace_find.py`, `pickplace_stroke.py` | sweep_*, rim_sweep | class object: `eye_things.py` |

What the step keys in `skills.json` mean: the class text in `manip.py`. Which keys are allowed: `task_book.py`.

## All files

- **Process**: `servo.py` (main loop), `servo_log.py` (event log), `servo_store.py` (inbox, checkpoint), `self.py` (history), `motor.py` (the body and its rungs),
  `bus.py` (navigation goals, shared context, call for help), `embody.py`, `bet_loop.py` (bets and trust).
- **Task** (`tasks.py` assembles `TaskRung`): `task_shared.py` (shared numbers), `task_book.py` (skill and anchor tables), `task_memory.py` (state, restart),
  `task_tick.py` (watch, end and failure flags), `task_verdict.py` (after a miss), `task_prior.py` (anchor without eyes), `task_sight.py` (anchor from tracks),
  `task_approach.py` (search, look, walk), `task_choice.py` (which skill), `task_act.py` (attempt, withdrawal), and `skill_*.py` as above.
- **Counter to sink**: `pickplace.py` (old name), `pickplace_find.py` (what and where), `pickplace_stroke.py` (how far).
- **Eye** (`vision.py` assembles `Eye`): `eye_detector.py` (net), `eye_camera.py` (pixel to ray), `eye_sightings.py` (frame to tracks), `eye_track.py` (one point),
  `eye_tap.py` (vote for lever and button), `eye_things.py` (loose objects), `eye_front.py` (counter front), `eye_gaze.py` (waist gaze), `eye_answers.py` (questions).
- **Hands** (`manip.py` assembles `ManipServo`): `hand_steps.py` (sequencer), `hand_probe.py` (touch), `hand_command.py` (reference to motors), `hand_retreat.py`
  (way back, hold still), `hand_ik.py`, `hand_shapes.py` (fingers, contact points), `hand_poses.py` (postures, mirroring), `hand_math.py`, `hand_joints.py`.
- **Core** (`robot_core.py`: limits, gains, final command): `core_tables.py` (links, joints), `core_math.py`, `core_kin.py`, `core_frame.py` (fixture frame), `core_senses.py`.
- **Legs**: `nav.py`, `whole_body.py`, `loco_policy.py` (learned gait and get-up), `stance.py`, `obstacles.py`.
- **Data**: `skills.json`, `loco_policy.*`, `getup_policy.*`, `eye_net.bin`; C sources `eye_net.c`, `loco_net.c`, built beside them as `lib<name>.so`. `gcp*.json`, `sg_a.json`: no module
  reads them.

`tasks.py`, `vision.py`, `manip.py`, `robot_core.py` and `pickplace.py` pass on the names of their parts, so `from robot_core import Kin` works as well as `from core_kin import Kin`.
