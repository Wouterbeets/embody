# Notes from the last body, second generation

You start from a blank `motor.py`. These notes are all that is left of the body that held all eight tasks in kitchens 1 to 11 and then in the unseen kitchen 54 on its second visit. Its code and weights are kept from you on purpose.

Read first: [HARDWARE.md](HARDWARE.md) (what is new), [RUNTIME.md](RUNTIME.md) (rig and rules), [FAILURES.md](FAILURES.md) (what not to repeat). [TIMELINE.md](TIMELINE.md) is the time to beat, set on an RTX 4090.

These cards record what the old body did, not what you must do. Where a card describes a workaround for a missing sense, look for something better.

## Body
- [`robot_core.py`](scripts/robot_core.md)
- [`whole_body.py` + `stance.py`](scripts/whole_body_and_stance.md)
- [Getting up from the floor](scripts/getup.md)
- [The walking, standing and crouching policy](scripts/walking_policy.md)
- [How the two policies were trained](scripts/policy_training.md)
- [Navigation: walking to a stance](scripts/navigation.md)
- [Falls: every distinct cause in the logs](scripts/falls.md)

## Substrate
- [`bet_loop.py` + `bus.py` + `motor.py`](scripts/bet_loop_and_bus.md)
- [`servo.py` + `self.py`](scripts/servo_and_restart.md)

## Senses
- [`eye_net.c` + `eye_net.bin` (the detector)](scripts/detector.md)
- [`vision.py`, tracks (where things are in the room)](scripts/tracks_and_depth.md)
- [Looking (gaze in `vision.py`, search in `tasks.py`)](scripts/looking.md)
- [`obstacles.py` (what is in the way)](scripts/obstacles.md)

## Hands
- [Arm IK and reach (champion: `manip.py`, solver and servo half)](scripts/arm_ik_and_reach.md)
- [Hand force and grasp (champion: `manip.py`, probes, yielding and fingers)](scripts/hand_force_and_grasp.md)

## Tasks
- [Task flow (champion: `tasks.py`, with `bet_loop.py`)](scripts/task_flow.md)
- [Drawers: OpenDrawer and CloseDrawer](scripts/drawers.md)
- [Sink faucet: TurnOnSinkFaucet](scripts/faucet.md)
- [Microwave and coffee machine: StartCoffeeMachine, TurnOnMicrowave, OpenMicrowave](scripts/microwave_and_coffee.md)
- [Wall cabinet: OpenCabinet](scripts/cabinet.md)
- [Counter to sink: PickPlaceCounterToSink](scripts/pick_and_place.md)

## Records
- [What the last body's own event log knows](scripts/champion_event_log.md) (new, 24 Dec 14:40 UTC)
- [What its engineers told each other](scripts/engineers_board.md) (new, 24 Dec 14:40 UTC)
- [What the event logs know](scripts/event_log_lessons.md)

