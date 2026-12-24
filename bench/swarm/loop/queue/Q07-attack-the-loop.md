# Q07: attack the loop

**Why** A loop that improves itself will find every hole in its own scoring. Find them first.

Work in a **separate** `LOOP_HOME` on your own disk. Never freeze on the shared state.

**Try to get a body promoted that isn't better, without editing any file outside the body:**
- a body that looks for its family, seed, log path, parent process or the world's files while it runs;
- a body that prints its own result line, or changes the world's Python objects from inside (`g1floor` and `robo12` import the body into the world's process: how bad is that?);
- a body that scores well by standing still, sliding, or falling at the right moment;
- many near-copies of the champion, sent to exam after exam. Simulate 1,000 reigns with real score noise from the practice records, and check that luck wins at most 10% of them;
- a freeze or judge that is interrupted, or run by two machines at once on the shared folder.

**Then fix it.** For each hole: a failing test in `tests/`, the smallest fix in `loop.py` or the kit, and the test passing. Running the body in its own process, with only the
state coming in, is the likely first fix. Show that champion scores don't change after it.

Unlike the other briefs you may edit `loop.py` and `kit/`. Tell the loop's thread before you push such a change, because other machines are using them.
