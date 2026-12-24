"""Start a batch of runs that wait for real minds, and write one brief per run.
Usage: launch.py PREFIX RNGSEED VERSIONS WORLDS SEEDS"""
import json, os, random, subprocess, sys
prefix, rs, versions, worlds, seeds = sys.argv[1], sys.argv[2], *[a.split(",") for a in sys.argv[3:6]]
TASK = {
"room": 'a room for 300 steps. Actions "heat" and "cool" (or null to do nothing) each move `temp` by 1 degree a step. Every now and then the room loses a degree by itself, whatever you do in that step. The wiring can swap "heat" and "cool" at any time, more than once. Goal: keep temp within 1 of 20 for as many steps as possible.',
"fog": 'a room for 300 steps with a noisy thermometer (`temp` is a float). Actions "heat" and "cool" (or null to do nothing) each move the true temperature by about 1 degree a step. The room also cools slowly by itself. The equipment can change its behaviour during the run. Goal: keep the true temperature within 1.5 of 20 for as many steps as possible.',
"balance-flip": 'a cart-pole of 600 steps (20 ms each) with random shoves and slightly noisy readings. The action is a number, the force from -10 to 10 N. The motor can change its behaviour during the run. Goal: never let the pole fall (|th| > 0.6) or the cart leave |x| > 3. It restarts after a fall, and the score counts falls.',
}
jobs = [(v, w, s) for w in worlds for v in versions for s in seeds]
random.Random(rs).shuffle(jobs)
for i, (v, w, s) in enumerate(jobs, 1):
    rid = f"{prefix}{i:02d}"
    root = f"/tmp/play/{rid}"
    os.makedirs(root)
    subprocess.Popen([sys.executable, "play.py", "serve", rid, v, w, s], stdout=open(f"{root}/log", "w"),
                     stderr=subprocess.STDOUT, start_new_session=True)
    open(f"/tmp/play/briefs/{rid}.md", "w").write(f'''You are the "mind" of one hypothesis-harness run, id {rid}. A fast reflex, `propose(state)` in propose.py, acts in a simulated world and bets on what will happen. You are woken when it has no bet or a bet fails. The world is paused while you work. You get at most 10 wakes; after that your last body runs on alone to the end.

World: {TASK[w]} Using fewer wakes is also better, but don't lie low by staking bets that can't fail when a meaningful one is possible.

Loop: run `python3 /home/user/bench/play.py next {rid}` to get the wake prompt. Read propose.py in the workspace it names (its docstring lists what a bet can hold), embody.py (the rules of betting) and the trace. Edit propose.py there. Then run `python3 /home/user/bench/play.py done {rid}`, which prints the next wake or FINISHED. Repeat until FINISHED.

Rules: read nothing else in /home/user/bench or /tmp/play, only your own run's workspace, state and history. The reflex runs in a jail with its own /tmp, which is emptied at each promotion. Don't edit embody.py or self.py. No subagents.

When finished, answer in at most 100 words: what your reflex bets on, whether those bets could really fail, which harness rule got in your way most, and any harness feature you missed.
''')
    print(rid, v, w, s, file=open("assignments.txt", "a"))
