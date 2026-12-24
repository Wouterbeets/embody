# One robot

Every skill that fits the 43-motor G1 in one body, in one world: "Could you please shoot five hoops, and then cook some dinner?"

**State: the body is frozen and the scored outings of [PLAN.md](PLAN.md) are running. No scored result yet.**

"Dinner" is the kitchen champion's eight jobs in one kitchen, one after the other: food into the sink, tap on, microwave on, coffee on, cabinet open,
drawer open, drawer closed, microwave open. Nothing is cooked or eaten.

**The robot is given** a floor plan (where RoboCasa would stand it for each job, and the shooting spot), where the ball is, the ball placed in its open hand,
and whether each job is done right now. **It is not given** a fresh kitchen or a new starting place for each job, which is how its skills were learned.
One safety net of the kitchen champion's runner is still there: a robot stuck inside furniture for 3 s is put back where it began. `table.py` counts that.

## Files
- `body/`: what is laid over the unchanged champion body (`bench/kitchen60/runs/2-unknown-k54/body`). `director.py` runs the story and holds the handover
  lessons, each with a switch; `hoops.py` and `swing.py` are the throw; `motor.py` ties them in.
- `house.py`: a RoboCasa kitchen that stays as the robot leaves it. All eight jobs are in it at once, each judged by RoboCasa's own success rule, plus a hoop
  (45 cm ring, hung at 1.5 m) and a tennis ball, the biggest ball a Dex3 hand can close around. `find_site.py` looks for room to shoot.
- `outing.py`: one story in one kitchen. `--lessons ""` strings the skills together, the default uses the handover lessons, `--mind` lets a language model plan.
- `score.sh`, `table.py`: a scored kitchen, and the table over all of them. `film.py` draws an outing afterwards.
- `court.py`, `rehearse.py`, `learn_throw.py`, `chart_throw.py`: learning the throw without furniture (CMA-ES over the champion's own learned balance).
- `test_one_robot.py`: the parts that need no simulator.
