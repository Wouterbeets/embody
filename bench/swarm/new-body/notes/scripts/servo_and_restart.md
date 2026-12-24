# `servo.py` + `self.py`

## Role
The process that reads one state line and writes one command line every 2 ms, keeps the append-only event log, and brings a freshly installed body back into a running scene. `self.py` is the generic event memory underneath, unchanged from the starter kit.

## What worked (keep the idea)
- **One settlement event.** Only the bet result carries credit; the wake event never repeats it. This ended the old double-counting.
- **Cheap logging on the hot path:** a single writer, 64 KiB buffer flushed at 1 Hz, exact UTF-8 byte counts, rotation at 512 KiB by rename, compression in a background thread. Repeated wakes are logged at most every 100 ticks.
- **Checkpoint plus tail:** trust and the body record are restored, then only results after the saved offset are replayed. Written by atomic rename every 20 s, at rotation, and on change.
- **Save the body record when it changes.** Compared every 250 ticks, so it reaches the disk within half a second.
- **An inbox of whole files** for messages from the engineers, drained at 1 Hz; bad files are set aside. One message restores a lost spawn pose.

## Restart lessons (the expensive part)
A hot install replaces the process mid-scene. Anything learned but not saved may never be observable again.
- **Where the scene laid the robot down** is the main clue to which fixture is meant, and is visible only at the start. With 20 s checkpoints an early install lost it. Fixed at 05:03 by three commits from two engineers in the same minute: agree who fixes shared plumbing.
- **A held door's anchor** from before the first touch must survive, since the handle has since swung away. Try count, last skill and door state are kept too.
- **A raised arm.** On K54 an install in mid-reach left the new process unaware of the arm; the stance pulled it down through an open cabinet door and the robot fell. The record now holds the hand's path while it is out, and the first act after a restart is to withdraw along it.
- What is not saved: any open bet, the vision memory (inferred: no snapshot hook found), and the stance's lean and integral state.

## What failed or cost time (do not repeat)
- A latency spike was blamed on garbage collection in the servo, and a heap freeze added. The spike was the test client's own collector. Measure both ends.
- The pre-install smoke test runs only 2 ticks from an empty state directory, so it cannot catch a bad restore.

## Old cards
`servo` was right on every count: single settlement, byte offsets, rename rotation, no domain code in the plumbing. `self` was right in its criticism, but most of its refactor list was not done: event numbers are counted yet never written, and views and commands have no executor. `live_question` played no part.

## What was still weak at the end
- Checkpoints are written inside the control loop; no measured harm is recorded.
- If the checkpoint's log identity does not match, trust is restored and the whole hot log is replayed as well, which could count results twice (inferred).
- K11 averaged 442 Hz of wall time, not 500.
- After a restart the body cannot feel whether the hand is touching or caught on something; it knows only the recorded path.

## Refactor target
Keep the servo nearly as it is. Make "what must survive an install" an explicit, tested list for each module, with an install test in mid-reach, mid-walk and lying down.
