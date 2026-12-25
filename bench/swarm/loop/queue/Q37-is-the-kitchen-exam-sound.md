# Q37: is the kitchen exam sound?

**Track** `kitchen`, needs the real kitchen files. **Why** The judge was repaired against a stand-in, and the kitchen itself was never measured or attacked (Q32, sections 2 and 5).

**Do**, in practice kitchens only, never an exam or held-out one (`state/kitchen/SEEN.md`).
1. **One real trial per task with today's judge code.** Import `loop.py`, call its `trial()` on the champion. Does the cage close, does the scene fingerprint match when the same trial is played twice, is the time for one trial within the limit? Then kill one half-way and resume.
2. **Is the world what it says?** Play each task and measure in the simulator: does success need the thing really moved, or can it be true at the start? Are friction, weights and the hand's strength the same as in the plain benchmark? Kitchen 46 starts in a faulty state, another thread is looking at it; are there more?
3. **The fumbling body.** Build one that never perceives anything: waves its arms, drives into things, presses everywhere. What does it score per task, over 30 trials each? A task it can pass needs a guard or a stricter check. Propose it, with a test.
4. **How sure is an exam?** Champion against itself in 40 practice trials per pair of seeds: how often would our rule promote a body that is no better, and how much better must one be to win half its exams?

**Hand in** report, tests, a patch if something needs repair, cards. Don't open or freeze an exam.
