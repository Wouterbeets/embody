# Growing the new body: rules for every grower

Copy `new-body/kit/` to your own disk and work there. Read `notes/INDEX.md`, `HARDWARE.md`, `RUNTIME.md`, `FAILURES.md`, then the cards your brief names.

**Stay sealed.** The point is to regrow from notes. Don't fetch or read the `science` branch of the embody repository (it holds the old body), nor `loop/`, `kitchen-setup/`, `sensors/hands/`, `sensors/wrist/`. Don't download G1 policies or motion data. If you see the old code by accident, say so in your report.

Setup: `uv venv -p 3.11 venv && uv pip install mujoco==3.3.1 numpy scipy torch` (torch from PyPI works on CPU). Your machine has 4 cores and no GPU. Save checkpoints often; long runs go in the background with a log.

Runtime code may use numpy. Keep a tick under 1 ms on average. `embody.py` stays unchanged.

Write to `new-body/grow/<your brief's name>/` only: your modules, weights, trainer, bench JSON and `REPORT.md`. Update `REPORT.md` at every milestone with the clock time: what works, numbers with trial counts, what failed, what you'd do next. Don't push to GitHub; the "Grow a new body with better sensors" thread publishes everything.

Finish when your bar is met, or when three different ideas in a row bring nothing. A negative result with numbers is a finished result.

## Build for patching, not only for the score (added 24 December, 20:30 UTC)

The project's core design principle, word for word:

> Optimize bodies and reflexes for **PATCHABILITY**, not just benchmark score: keep each reflex small, inspectable, modular, and contract-checked (`expect`/`void`/`until`/`hold`) with clean entry/exit hand-offs and decoupled physics/sensing modules, so a coding agent can read a counterexample and surgically adapt it on the fly in minutes for unseen real-world tasks without regressing other skills.

What that asks of a skill you deliver:

1. **A contract per phase, written as data near the top of the file.** `expect`: what must be true when the phase works. `void`: what makes the attempt not count (a fall, a new scene). `until`: when it ends, with a time limit. `hold`: how long the result must stay true.
2. **Clean ends.** Say what pose, stance and hand state the skill needs at the start, and leave the body standing, balanced and with folded arms at every exit, failed ones included.
3. **Sensing apart from moving.** The skill gets a place and a doubt. It does not call the eye, read the scene or know which kitchen it is in.
4. **Every failure names its phase and the measured numbers** in one log line, so that the cause can be read without a replay.
5. **Numbers with names and reasons** in one block, not spread through the code. No special case for a kitchen.
6. **A test of the skill alone that runs in about a minute**, and a list of saved failures (kitchen, seed) that it replays. A fix counts when its failure passes and the others still do.
7. Small files. If a part cannot be explained in a few lines, split it.

Learned networks stay for getting up and walking. Give each one a plain entry and exit rule and limits around it that can be changed without training.
