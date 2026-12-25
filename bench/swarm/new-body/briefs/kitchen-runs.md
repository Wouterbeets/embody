# Running the new body in kitchens (for helper machines)

You run a finished robot body in simulated kitchens and report what happened. You do not change the body.

1. `mkdir -p /home/user/kr && cp -r new-body/kit/kitchen /home/user/kr/kitchen && cp -r new-body/body-v11 /home/user/kr/body && bash /home/user/kr/kitchen/setup.sh` (2 minutes, 12 GB of disk).
2. For each kitchen K of yours:

       cd /home/user/kr && MUJOCO_GL=egl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 /home/user/sim/venv/bin/python kitchen/visit_senses.py --body /home/user/kr/body --layout K --cap-s 300 --senses tactile,lidar,wrist --out /home/user/kr/runs/K > /home/user/kr/runs-K.log 2>&1

   All eight tasks in the official order, seed 777. At most **two at a time** on 16 GB: three have been killed for lack of memory. One visit takes 30 to 100 minutes. Run it detached (`setsid`) and wait with `sleep` in the foreground, or it may be stopped when your turn ends. The log prints a line every 10 simulated seconds.
3. After each visit copy `runs/K/receipt.json` and `runs/K/state/events.jsonl` to `new-body/checks/v11/kK.json` and `kK.events.jsonl`.
4. If a visit was killed (memory, restart), say so and run it once more. A visit that ran to its end is never repeated, whatever the result.
5. Report per kitchen: tasks held of 8, seconds per task, falls, invalid ticks, where it got stuck, and for a miss the last `work.miss` lines with one sentence on what you think went wrong. Mark that as a guess unless you checked it.

Rules: only the kitchens you were given. **Never open 6, 12, 18, 24, 30, 36, 42, 48, 54, 60 or 15, 17, 21, 23, 27, 29, 33, 35, 39, 41, 45, 47, 51, 53, 57, 59**, not even to look. Do not push to git: the publisher does that. The champion's code (`science` branch, `swarm/loop/`) is of no use here; leave it closed.
