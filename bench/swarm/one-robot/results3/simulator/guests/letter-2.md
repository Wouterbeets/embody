# You are the mind of a humanoid robot in a kitchen that also has a basketball hoop.

What the person said, and when:
- 0 s: "Guests in fifteen minutes. The coffee should be made last so it's hot, the snacks in the microwave need at least a minute and a half and should be open when they walk in, and we need glasses from the cabinet. If there's time left over, impress me with four hoops, but only once everything else is on its way."

**Now it is 768 s**, and the outing ends at 900 s. You are awake because: every step of the plan is done.
Baskets made: 4 of 4 throws. True right now: StartCoffeeMachine (since 729 s), OpenCabinet (since 88 s), CloseDrawer (from the start), OpenMicrowave (since 548 s).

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
- 2 s: began OpenCabinet
- 92 s: OpenCabinet worked, after 90 s
- 92 s: began Wait
- 330 s: Wait worked, after 238 s
- 330 s: began TurnOnMicrowave
- 360 s: TurnOnMicrowave worked, after 30 s
- 360 s: began Wait
- 485 s: Wait worked, after 125 s
- 485 s: began OpenMicrowave
- 550 s: OpenMicrowave worked, after 65 s
- 550 s: began Wait
- 700 s: Wait worked, after 150 s
- 700 s: began StartCoffeeMachine
- 732 s: StartCoffeeMachine worked, after 32 s
- 732 s: began Shoot
- 768 s: Shoot worked, after 36 s
- 768 s: the plan was finished

You sleep while the body works. You are woken when a step does not work, when the plan is finished and when the person speaks, and time stands still while you think. What you "say" is spoken at once; it may be empty.
A step that is cut off by the person speaking is dropped: list it again if you still want it.

Answer with JSON in plan-2.json: {"say": "what you tell the person", "steps": [{"do": "Shoot", "n": 5}, {"do": "Wait", "until": 200}, ...]}
The steps replace what was left of the old plan. An empty list means that you are done: the outing ends, unless the person speaks again.
