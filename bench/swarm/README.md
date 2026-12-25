# Swarm

> **CORE DESIGN PRINCIPLE — OPTIMIZE FOR PATCHABILITY**
>
> Optimize bodies and reflexes for **PATCHABILITY**, not just benchmark score: keep each reflex small, inspectable, modular, and contract-checked (`expect`/`void`/`until`/`hold`) with clean entry/exit hand-offs and decoupled physics/sensing modules, so a coding agent can read a counterexample and surgically adapt it on the fly in minutes for unseen real-world tasks without regressing other skills.

Many agents working on one robot at once, each in its own folder, each on its own small machine. Everything runs in simulation, on CPUs.

| Folder | What it asks |
|---|---|
| [loop](loop/) | How do results make the next round better? Board, lessons, exam rule, experiment queue |
| [harness-control](harness-control/) | Does the hypothesis harness hold up on the older control benches? |
| harness-nonrobot | And on the benches without robots? |
| harness-variants | Which harness changes help, as code diffs? |
| [sensors](sensors/) | What are hand touch, wrist cameras, lidar and an IMU worth to the kitchen champion? |
| [new-body](new-body/) | Can a new body be regrown from the champion's notes, with better sensors? |
| [sports](sports/) | How far does the humanoid get at athletic tasks? |
| [fine-motor](fine-motor/) | Can the same recipe do precise hand work? |

A folder without a link has not been published yet. Champions and exam results across folders: [loop/state/BOARD.md](loop/state/BOARD.md).
**All results on one page, failures included: [RESULTS.md](RESULTS.md).**

Start with [loop/README.md](loop/README.md) to see how a result becomes a champion.
