# Coffee button and faucet lever: what I have, for whoever takes them on

Written 24 Dec 16:10 UTC. Everything here was measured with a STAND-IN EYE (true place + 2 cm error) in my frozen copies of the kitchens. Nothing here has run in the judged runner.

## Where things are
- `work/body-lever-press/`: a whole body folder (get up, walk, act, hold). `body.py` runs the task, `fixtures.py` has the plans `_press`, `_lever`, `_open_drawer`, `_close_drawer`. `arms.py` is grow/hands' file plus `press` (force feed-forward at the hand), `give` (softer trunk and shoulder while pressing) and `rest` (null-space posture).
- `work/export_scene.py` freezes a kitchen (I used 1-5, 7-11, seed 777; 23 GB for all four tasks, so not copied here). `work/frozen.py` steps it. `work/trial.py TASK SKILL LAYOUTS --side l|r --seeds n --first k --cap s --v`, e.g. `trial.py TurnOnSinkFaucet lever 1,2,3 --side l`, `trial.py StartCoffeeMachine press 1,2 --side r`.
- `work/diag/`: `ct.py` who touches what, `tq2.py` lever force and joints over time, `cem.py` search for a posture free of collisions, `rise.py` search for the way up past the worktop edge. They have my paths (/root/w) in them.

## Coffee button: 10 of 10, and 10 of 10 again on a fresh seed (median 13.9 s, 6 falls while rising)
Index finger only, middle finger curled away; three dabs at heights 0, +24, -24 mm, then 19 cm back and look at the success flag; then sideways +-26 mm. Rubbing along the front does not slide, so dabs are separate.
What is missing is the eye: 6 of 18 views at the time of writing.

## Faucet: 4 of 10 (goal 7)
Held: 1, 2, 7, 11. The left index-side edge pushes the lever to the right.
| Variant (seed 0, ten kitchens, 27-30 s) | Held |
|---|---|
| position push, then feed-forward force up to 28 N | 2 to 4 |
| trunk and shoulder softened to 0.2 while pressing, command 10 cm ahead | 3 |
| command never further than 5.5 cm past where it met the lever | 3 |
| **hand turned 0.4 rad inward during the push, like a hook** (current code) | **4** |
The variants differ by about one kitchen, which is within chance.
- The lever needs about 16 N at 6 cm above its foot. The lost cases slip: the hand drifts 2 to 5 cm toward the robot during the push, off the end of the lever, as the trunk turns past its command (to -1.2 rad) and the arm is stretched (elbow 1.40).
- 9 and 10 are at the end of the reach (tip barely past the lever). 5 hits the pillar when the eye is 2.7 cm off. 8 has a low spout in front that the hand meets on the way in.
- Pelvis 0.71 m before the lever. At 0.68 the arm meets the worktop edge while rising and tips the robot.
- Not tried: standing further to the side so the arm is less stretched, pushing with the flat of the palm, pulling with the right hand from the other side, a second push from where the lever stopped.

## Shared findings
- Walking up to a cabinet: hands hang tucked beside the hips (`TUCK` in body.py). Held forward they meet the doors and keep the body 10 cm away.
- Do not wait for the walk to stop: it steps on the spot and drifts 5 to 15 cm. Steer to the end and let the planted legs take over in the first double support near the goal (`Goto`). Arrival is then 1 to 3 cm off.
- Hand over from the getup after 15 calm ticks.
- `RISE` in fixtures.py lifts a hand from beside the hip to above the worktop without catching on its edge.
