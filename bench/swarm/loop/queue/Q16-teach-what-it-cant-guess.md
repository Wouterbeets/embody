# Q16: teach what the model can't guess

**Why** The idea to test: a person shows the robot and talks to it ("shift your weight back, squat"), the model in the slow loop turns that into code, and training gets out of its hole. Q04 showed half of it. Words got the search
out of the locked-knee bend (34 successes in 100 against 4), but a model with no teacher proposed the same squat and did as well (36). It already knew. A teacher matters when they know something the model doesn't.

**World.** Build on `rounds/Q04-show-and-tell/kit/lowrack`. Pay for the best full second near the target, not the closest moment. Then add facts that the state doesn't name and that make the obvious plan fail:
- a left knee that gives way when it is bent past 60 degrees;
- a rack that rolls away when it is touched from the front, but not from the side;
- a handle that must be pushed down before it is pulled.

Check for each one that a search without help gets stuck, and that a hand-made solution exists.

**Arms,** at least 5 searches each, same budget: alone; the model with no teacher; the model with no teacher but with the event logs of its own failures, woken twice; told in one plain sentence; shown the whole body, legs included,
with a teacher's noise; shown and told; told something false. And one start from a random far pose, which Q04 could not rule out as the whole effect.

**Two questions.** Does the person beat the model alone? And does the person beat the model *with its own logs*? The second is the honest rival: a mind in the slow loop may find the hidden fact by itself. Report how many episodes a sentence is worth.

**Readers** are fresh Opus 5.6 subagents at medium effort. They never see the world's code. Write the plan, the tests and the expected result down before running, as Q04 did.
