# Q37 plan: is the kitchen exam sound?

Practice kitchens only. Nothing is frozen, and no kit file is edited: a repair is handed in as a patch with a test.

1. **The judge on the real simulator.** `loop.py`'s own `trial()` plays the champion on the 40 standard practice trials (8 per family). Is each
   trial finished within the limit, and does the jail close? One trial is killed half-way and played again. For a body without luck of its own,
   the same trial twice must give the same world, tick for tick.
2. **The world.** Load every practice kitchen for every task the track uses. Does the task start undone and stay undone with a limp body, and how
   far is it from done? Compare friction, weights, joint springs and motor limits with the same scene as the plain benchmark builds it.
   In a second play of the 40 trials, record the thing itself (door angle, handle angle, button, object) and whether the robot touched it.
3. **Blind bodies**, 30 trials per family each: a *fumbler* that stands up and blunders into things with its arms swinging, and a
   *blindfolded champion*, whose eye is unplugged, so it does the champion's motions at the place where such a thing usually is.
   I expect the fumbler to score on buttons, because a start button counts once touched.
4. **How sure is an exam.** The champion's two plays give the luck of a trial. Simulate exams from it: how often is an equal body promoted, and
   how much better must a body be to win half its exams?

**What would count as unsound:** an equal body promoted more than 1 time in 10 per reign, a trial that can't be repeated, a task that is done
at the start or without touching the thing, or a blind body with more than a third of the champion's score in a family.
