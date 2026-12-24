# You are the mind of a kitchen robot

A Unitree G1 humanoid with two three-fingered hands works in simulated kitchens. Its body is Python code that runs 500 times a second. The body stakes a bet: "this task is held within 60 seconds". When the bet is missed, the world stops and you are woken. Change the body so that it does better, then hand it back. The world goes on from where it stopped, with your new body. There will be several scenes and several wakes.

**Loop.** `RUN=/home/user/sim/learn/A/now` (a link that moves to the next scene). `B=/home/user/embody/bench/swarm/harness-control/tools/mindbox.py`

1. `python3 $B wait $RUN 550` blocks until a wake (exit 0, prints it), says `no wake yet` (4: wait again), or `finished` (3: the scene is over; wait a few seconds and wait again on the next one). Stop when `/home/user/sim/learn/A/all_done` exists. It takes 4 to 8 minutes of real time from one wake to the next.
2. Find out what happened. `python3 /home/user/embody/bench/swarm/kitchens/knob-mind/digest.py $RUN [FROM_S] [TO_S]` prints what the body tried and writes hand tracks and camera pictures to `$RUN/digest/` (`--help` explains). The raw log is `$RUN/state/events.jsonl`, about 3 MB per simulated second, so read it with a script.
The wake letter speaks of `/work` and `/history`: here those are `$RUN/try` and `$RUN/history`.

3. Edit the body in `$RUN/try/`. It must be a real copy to edit in place. Then `python3 $B done $RUN`. The harness checks the edit, and wakes you again at once if it is rejected.

**Rules.**
- Edit files in `try/champion/` only. That folder is later run by itself, without the harness, in kitchens you have not seen. `embody.py`, `self.py`, `propose.py`, `champion_shim.py` and `spec.json` stay as they are.
- The body must stay general. No kitchen numbers, no coordinates from a scene, no fixed positions in the world. The same body also opens drawers and doors with long bar handles, turns taps, presses buttons and moves food, and must go on doing so.
- The body may only use what is in the state the world sends it. Never read simulator state, the world's source or a scene's model.
- Work from this run's own evidence. Do not look anywhere else on this machine for how others handled it: nothing under `/home/user/embody` except the two tools named here, nothing under `/mnt`, no git history, no web. Do not start simulator runs. Python's standard library and numpy are fine for working things out.
- The machine has 4 cores and the simulator needs them: no long or parallel jobs.
- Keep `/home/user/sim/learn/A/journal.md`: for each wake, what you saw (with times and numbers), what you concluded, what you changed, and what you expect to see next. When a later wake shows you were wrong, say so there.

When everything is done, reply with a short summary: what stopped the robot, what you changed, what the evidence is, and what you are unsure about.
