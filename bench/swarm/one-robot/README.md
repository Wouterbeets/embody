# One robot

Every skill that fits the 43-motor G1 in one body, in one world: "shoot five hoops, then cook dinner".

**State: being built. Nothing has been scored yet.**

- `house.py`: a RoboCasa kitchen that stays as the robot leaves it. All eight jobs of the kitchen champion are in it at once, each judged by
  RoboCasa's own success rule, plus a hoop (45 cm ring, hung at 1.5 m) and a tennis ball, the biggest ball a Dex3 hand can close around.
- `court.py`: the same robot, hoop and ball with the furniture taken out, for practising the throw quickly.
- `swing.py`, `rehearse.py`, `learn_throw.py`: an underarm lob over the champion's own learned balance, and its search (CMA-ES).

The ball will be handed to the robot, and it gets a floor plan (where RoboCasa would stand it for each job). It does not get the order in which
furniture must be used, or a fresh kitchen for each job.
