# Before you patch a body

From 52 repairs in Q25 and 8 in Q35. Simulated walkers only.

**Before**
1. Copy the body. That copy is the parent of your patch.
2. List what must keep working: every family of the track and every fault in the parent's `cases.json`.
3. Read which detectors exist already. Yours will meet their faults, and theirs will meet yours.

**While you patch**
4. Measure the fault with physics (torque asked against motion seen, force balance over a stride), then act on the measurement. Bodies that held a model of masses and torques were repaired better than one with unnamed numbers.
5. Do nothing until the detector is sure. A patch that stays silent in an old case leaves its trials identical to the last digit, and that is the best evidence of safety there is.
6. Ask for evidence that only your fault can give. A sagging battery looks like a bald foot; a side load looks like wind.
7. Don't reset or replace what an earlier repair learned. Read its verdict instead.

**After the last edit**
8. Add your fault to `cases.json` in the body: `{"name": {"family": "...", "run": ["{python}", "{kit}/...", "{body}", "{family}", "{seed}", "{log}"]}}`. Leave out `run` if the track has the family.
9. Run `loop.py regress TRACK BODY --parent PARENT`. Give it a long time limit, or run it in the background and wait: it takes minutes. Start it with a third of your time left. Don't start it twice.
10. **broken**: read the log of the worst seed, repair, run it again. The second run uses more trials on that case.
    **not sure**: treat it as broken if you can't explain the losing trial.
    **held**: a steady loss of 0.1 would have shown. A disaster in one trial out of three to five slips through about one time in four.
11. Any edit after that, however small, needs a new run.

**What does not count as a check**
- One trial per old case. The patch that cost a battery repair 0.28 had scored 0.86 in its author's only trial.
- The seeds you tuned on.
- A mean over all cases: it hides the one that broke.
