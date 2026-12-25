# You are the mind of a humanoid robot in a kitchen that also has a basketball hoop.

You were told: "I'm hungry and I've got ten minutes. Warm up my leftovers and make me a coffee, and I want a bowl from the cabinet. While the food is warming, show me three hoops. Food ready to grab when you're done, please."

Why you are awake: OpenMicrowave did not work
Time so far: 529 s of 600. Baskets made: 3 of 3 throws. True right now: StartCoffeeMachine, CloseDrawer.

What your body can do (nothing else; each step walks there by itself and tries several ways):
- Shoot: shoot at the hoop; "n" is how many baskets to make
- PickPlaceCounterToSink: put the food that lies on the counter into the sink
- TurnOnSinkFaucet: turn on the tap
- TurnOnMicrowave: start the microwave (a meal is already in it; its door must be closed)
- StartCoffeeMachine: start the coffee machine (a mug is under it)
- OpenCabinet: open the wall cabinet
- OpenDrawer: open the top drawer
- CloseDrawer: close the top drawer
- OpenMicrowave: open the microwave door (this also stops it)

What happened so far:
- {"what": "story.start", "tick": 1000, "do": "TurnOnMicrowave"}
- {"what": "story.blocked", "tick": 4727, "do": "TurnOnMicrowave", "times": 1}
- {"what": "story.step", "tick": 29461, "do": "TurnOnMicrowave", "outcome": "done", "took_s": 56.9}
- {"what": "story.start", "tick": 29461, "do": "StartCoffeeMachine"}
- {"what": "story.step", "tick": 42056, "do": "StartCoffeeMachine", "outcome": "done", "took_s": 25.2}
- {"what": "story.start", "tick": 42056, "do": "Shoot"}
- {"what": "story.step", "tick": 61339, "do": "Shoot", "outcome": "done", "took_s": 38.6}
- {"what": "story.start", "tick": 61339, "do": "OpenCabinet"}
- {"what": "story.step", "tick": 126959, "do": "OpenCabinet", "outcome": "later", "took_s": 131.2}
- {"what": "story.start", "tick": 126959, "do": "OpenMicrowave"}
- {"what": "story.start", "tick": 127000, "do": "OpenMicrowave"}
- {"what": "story.step", "tick": 172001, "do": "OpenMicrowave", "outcome": "later", "took_s": 90.0}
- {"what": "story.start", "tick": 172001, "do": "OpenCabinet"}
- {"what": "story.start", "tick": 172500, "do": "OpenCabinet"}
- {"what": "story.step", "tick": 217501, "do": "OpenCabinet", "outcome": "later", "took_s": 90.0}
- {"what": "story.start", "tick": 217501, "do": "OpenMicrowave"}
- {"what": "story.start", "tick": 218000, "do": "OpenMicrowave"}
- {"what": "story.step", "tick": 264437, "do": "OpenMicrowave", "outcome": "failed", "took_s": 92.9}
- {"what": "story.end", "tick": 264437}

Answer with JSON in plan-5.json: {"say": "what you tell the person", "steps": [{"do": "...", "n": 5}, ...]}
The steps replace what was left of the old plan. An empty list ends the outing.
