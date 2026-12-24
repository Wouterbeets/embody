# Brief: faucet lever and coffee button (`grow/fixtures-3/`)

Read `0-COMMON.md` in this folder first: its rules on what stays closed to you hold here too.

**Job.** Two skills for the new body, faucet first: `TurnOnSinkFaucet`, then `StartCoffeeMachine`. From the floor to the task's own success test held for 500 ticks.

**Why faucet first.** The final comparison runs eight tasks in a fixed order (OpenDrawer, CloseDrawer, TurnOnSinkFaucet, StartCoffeeMachine, OpenMicrowave, TurnOnMicrowave, OpenCabinet, PickPlaceCounterToSink) with 900 s per kitchen. A task not done blocks all later ones. The previous body held the faucet in every kitchen it reached it in, but took up to 551 s.

**Start from**
- `grow/fixtures/HANDOVER-coffee-faucet.md`: what the drawer grower left. With a stand-in eye in frozen kitchens: faucet 4 of 10, coffee 10 of 10 twice.
- `grow/fixtures/work/`: frozen kitchens (`frozen.py`) and the trial scripts. `body-lever-press/` is the matching body.
- `body-v5/`: the body the skills go into. Its `bets.py` and `tasks.py` show the form to deliver them in.
- `grow/hands/` for reaching, `grow/eye/` for the trained eye. That eye puts the lever about 21 mm off and found the coffee button in only 6 of 18 views. Longer training is under way.
- `kit/kitchen/` for the scoring runner. At most two visits at once on a 16 GB machine.

**Kitchens.** Practise in 1-5 and 7-11. Never open 6, 12, 18, 24, 30, 36, 42, 48, 54 or 60. Leave 55-59 unused as well.

**Bar.** For each task, 8 of 10 practice kitchens you did not tune on, no falls. Say for each number whether the eye was the stand-in or the trained one, and whether it was the frozen kitchen or the scoring runner. Retries that keep going matter more than speed.

**Form.** One class in the shape of `grow/fixtures/work/body-real/fixtures.py`: `start(what, spot, yaw, success)`, `tick(state)`, `status`, `why`, and a `STANCE` entry per task. The nav-tasks thread merges it into the body.

**Deliver** in `grow/fixtures-3/`: code, per-visit receipts, and `REPORT.md` with UTC times taken from the clock. Message the thread "Grow a new body with better sensors" when the faucet first works in the scoring runner, and again at the bar.
