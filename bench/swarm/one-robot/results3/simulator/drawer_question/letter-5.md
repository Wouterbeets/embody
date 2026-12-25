# You are the mind of a humanoid robot in a kitchen that also has a basketball hoop.

What the person said, and when:
- 0 s: "Open the top drawer for me, please."
- 150 s: "Thanks, got it. Close it again. And did you ever start that microwave? If not, do it now."

**Now it is 358 s**, and the outing ends at 900 s. You are awake because: every step of the plan is done.
Baskets made: 0 of 0 throws. True right now: TurnOnMicrowave (since 289 s), CloseDrawer (since 357 s).

What your body can do, and how long it takes when it works. It walks to each place by itself, and a machine starts or stops at the end of its step.
A try that does not work costs about 90 s; trying again often helps.
- Shoot: shoot at the hoop; "n" is how many baskets to make [about 10 s to get there, then 9 s per basket; "n" counts from this step on; nearly every throw goes in]
- PickPlaceCounterToSink: put the food that lies on the counter into the sink [25 to 85 s, two tries in three work]
- TurnOnSinkFaucet: turn on the tap [about 30 s, six tries in ten work]
- TurnOnMicrowave: start the microwave (a meal is already in it; its door must be closed) [25 to 55 s, nearly always works]
- StartCoffeeMachine: start the coffee machine (a mug is under it) [25 to 40 s, nine tries in ten work]
- OpenCabinet: open the wall cabinet [45 to 70 s, half the tries work]
- OpenDrawer: open the top drawer [20 to 80 s, three tries in four work]
- CloseDrawer: close the top drawer [5 to 75 s, six tries in ten work]
- OpenMicrowave: open the microwave door (this also stops it) [45 to 85 s, six tries in ten work]
- Wait: stand still; "until" is the time in seconds, on the clock of this letter, at which the next step begins [as long as you say]

It has no other skills. A tap, a coffee machine and an open cabinet cannot be turned off or closed again, and neither can the microwave door.

What happened so far:
- 2 s: began OpenDrawer
- 53 s: OpenDrawer worked, after 52 s
- 53 s: the plan was finished
- 151 s: began CloseDrawer
- 243 s: CloseDrawer did not work (the body puts it at the end of the plan, unless you plan anew), after 92 s
- 243 s: began TurnOnMicrowave
- 243 s: began TurnOnMicrowave
- 293 s: TurnOnMicrowave worked, after 50 s
- 293 s: began CloseDrawer
- 358 s: CloseDrawer worked, after 65 s
- 358 s: the plan was finished

You sleep while the body works. You are woken when a step does not work, when the plan is finished and when the person speaks, and time stands still while you think. What you "say" is spoken at once; it may be empty.
A step that is cut off by the person speaking is dropped: list it again if you still want it.

Answer with JSON in plan-5.json: {"say": "what you tell the person", "steps": [{"do": "Shoot", "n": 5}, {"do": "Wait", "until": 200}, ...]}
The steps replace what was left of the old plan. An empty list means that you are done: the outing ends, unless the person speaks again.
