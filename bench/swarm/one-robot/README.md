# One robot

Every skill that fits the 43-motor G1 in one body, in one world: "Could you please shoot five hoops, and then cook some dinner?"

**Scored result (plan in [PLAN.md](PLAN.md), receipts in `results/`, `python3 table.py` draws the full table).** Four kitchens, one outing per body:

| Body | Baskets | Kitchen jobs held | Falls | Whole stories |
|---|---:|---:|---:|---:|
| Skills called one after the other | 20 of 20 throws | 6 of 32 | 0 | 0 of 4 |
| Only the lesson "walk to the job's place first" (added later, see the plan) | 20 of 20 throws | 16 of 32 | 1 | 0 of 4 |
| With all six handover lessons | 20 of 20 throws | 26 of 32 | 5 | 0 of 4 |

What went wrong between skills, in the order the lessons take it away:
1. **Every skill assumes it starts in front of its own furniture.** Called from elsewhere, it works on whatever is in front of it. Walking there first is the
   biggest single lesson, and still a coin toss: 7, 1, 3 and 5 jobs of 8.
2. **A finished job leaves the body in a pose the next one never saw.** In kitchen 4 the walking-only body turned on the tap and then never got away from the
   sink: every later job was blocked three times and failed. Taking the hand back the way it came and stepping straight back before turning is what the
   other body does there (7 of 8).
3. **A failed job is not a reason to stop, nor to insist.** Of the 26 jobs, 5 were held only after they had been put off once.

The six lessons were found by watching practice outings and are written as rules in `body/director.py`; nothing was retrained.

"Dinner" is the kitchen champion's eight jobs in one kitchen, one after the other: food into the sink, tap on, microwave on, coffee on, cabinet open,
drawer open, drawer closed, microwave open. Nothing is cooked or eaten.

**The robot is given** a floor plan (where RoboCasa would stand it for each job, and the shooting spot), where the ball is, the ball placed in its open hand,
and whether each job is done right now. **It is not given** a fresh kitchen or a new starting place for each job, which is how its skills were learned.
One safety net of the kitchen champion's runner is still there: a robot stuck inside furniture for 3 s is put back where it began. `table.py` counts that.

## Better skills under the same lessons

Same director, lessons and throw; only the kitchen body under them changed, from the champion to the one with repaired button, drawer, cabinet and microwave
door ([PLAN2.md](PLAN2.md), receipts in `results2/`, `python3 table.py results2`). Four other kitchens, one outing per body:

| Kitchen body | Baskets | Kitchen jobs held | Cabinet | Drawer opened | Falls | Whole stories |
|---|---:|---:|---:|---:|---:|---:|
| Champion | 20 of 20 throws | 22 of 32 | 1 of 4 | 2 of 4 | 0 | 1 of 4 |
| Repaired | 20 of 20 throws | 28 of 32 | 4 of 4 | 4 of 4 | 0 | 3 of 4 |

The plan calls a gap under about five jobs a tie; this one is six, and five of the six are the cabinet and the drawer's opening, which is what was repaired. In
kitchens 2, 32 and 55 the repaired body did everything: five baskets and all eight jobs, in 336 to 657 s. In kitchen 14 both struggled (4 and 2 jobs) and ran
out of time. On single jobs the two bodies had scored the same (38 of 48 each), so a long story shows a difference that short trials did not.

## The spoken story

`--mind --say "Could you please just shoot 5 hoops and then cook some dinner?"` in kitchen 9, where this body had never been: 5 of 5 baskets and 7 of 8 jobs in 889 s,
one fall. A language model got the sentence and a list of what the body can do, and wrote the plan; it was woken whenever a step failed. It put the microwave
first, came back to the tap, the microwave door and the drawer when they failed, and all three then worked. The cabinet never opened. Letters and answers are in
`results/mind-k9/`. This was one outing, and the mind was the same Claude that built the robot and had watched the practice outings, so it is a demonstration
and not a score. The words came as text; no speech recognition is in the loop. Food is not heated in this simulator, whatever the robot says.

A freer request, with the repaired body in kitchen 26 (`stories/home_hungry.json`, `results/mind-k26/`): "Warm up my leftovers and make me a coffee, and I want a
bowl from the cabinet. While the food is warming, show me three hoops. Food ready to grab when you're done, please." The mind picked the right five of the
nine things the body can do and put the hoops into the waiting time. The body made 3 of 3 baskets, the microwave ran and the coffee came, but the cabinet (put off twice)
and the microwave door (tried twice) stayed shut, both hanging high in this kitchen (1.63 and 1.67 m). So the request was not fulfilled: no food to grab, no bowl. Here the planning was fine and the hands were not.

## Read it with care

One outing per kitchen and body, and the same seed does not replay the same (all first attempts died with their machines after 390 to
600 s and the reruns differ from them; in those halves the count was 21 against 2 of 32). The makers of the kitchen skills had worked in kitchens 3, 4 and 6;
only 48 is a kitchen the skills were not built in. The robot was put back once by the safety net (kitchen 3, handovers).

## Files
- `body/`: what is laid over the unchanged champion body (`bench/kitchen60/runs/2-unknown-k54/body`). `director.py` runs the story and holds the handover
  lessons, each with a switch; `hoops.py` and `swing.py` are the throw; `motor.py` ties them in.
- `house.py`: a RoboCasa kitchen that stays as the robot leaves it. All eight jobs are in it at once, each judged by RoboCasa's own success rule, plus a hoop
  (45 cm ring, hung at 1.5 m) and a tennis ball, the biggest ball a Dex3 hand can close around. `find_site.py` looks for room to shoot.
- `outing.py`: one story in one kitchen. `--lessons ""` strings the skills together, the default uses the handover lessons, `--mind` lets a language model plan.
- `score.sh`, `table.py`: a scored kitchen, and the table over all of them. `film.py` draws an outing afterwards.
- `court.py`, `rehearse.py`, `learn_throw.py`, `chart_throw.py`: learning the throw without furniture (CMA-ES over the champion's own learned balance).
- `test_one_robot.py`: the parts that need no simulator.
