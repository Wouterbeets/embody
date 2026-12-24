# Brief: microwave door and start button (`grow/fixtures-4/`)

Read `0-COMMON.md` in this folder first: its rules on what stays closed to you hold here too.

**Job.** Two skills for the new body, door first: `OpenMicrowave`, then `TurnOnMicrowave`. From the floor to the task's own success test held for 500 ticks.

**Why.** The final comparison runs eight tasks in a fixed order (OpenDrawer, CloseDrawer, TurnOnSinkFaucet, StartCoffeeMachine, OpenMicrowave, TurnOnMicrowave, OpenCabinet, PickPlaceCounterToSink) with 900 s per kitchen. A task not done blocks all later ones. Nobody has started on these two.

**Start from**
- `grow/fixtures/`: the drawer grower's work. `work/frozen.py` turns a kitchen into a plain MuJoCo model with its own success test. It also has a gripping skill for bars and a button skill for the coffee machine (10 of 10 twice with a stand-in eye; see `HANDOVER-coffee-faucet.md`).
- `grow/fixtures-2/`: the wall-cabinet grower's work on hinged doors, and what failed there. `microwave/NOTES.md` has handle and door measurements for the ten tuning kitchens. None of the 32 postures tried there brought the pinching hand onto the handle, so test other grips (a hook, or a push from behind the edge) before that one.
- `body-v5/`: the body the skills go into. Its `bets.py` and `tasks.py` show the form to deliver them in.
- `grow/hands/` for reaching, `grow/eye/` for the trained eye. That eye puts the microwave handle and start button about 3.5 cm off, so begin with a stand-in eye. Longer training is under way.
- `kit/kitchen/` for the scoring runner. At most two visits at once on a 16 GB machine.

**Kitchens.** Practise in 1-5 and 7-11. Never open 6, 12, 18, 24, 30, 36, 42, 48, 54 or 60. Leave 55-59 unused as well.

**Bar.** For each task, 8 of 10 practice kitchens you did not tune on, no falls. Say for each number whether the eye was the stand-in or the trained one, and whether it was the frozen kitchen or the scoring runner. Retries that keep going and change the move matter more than speed.

**Form.** One class in the shape of `grow/fixtures/work/body-real/fixtures.py`: `start(what, spot, yaw, success)`, `tick(state)`, `status`, `why`, and a `STANCE` entry per task. The nav-tasks thread merges it into the body.

**Deliver** in `grow/fixtures-4/`: code, per-visit receipts, and `REPORT.md` with UTC times taken from the clock. Message the thread "Grow a new body with better sensors" when the door first opens in the scoring runner, and again at the bar.
