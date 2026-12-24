# Q13: make the kitchens a track

**Why** The kitchens are what this robot is for. The real RoboCasa scenes now run on the cloud machines, without a GPU. Setup: [`bench/swarm/kitchens`](../../kitchens/README.md). The loop needs a kitchen score that is cheap enough to
practise on and honest enough to promote with.

**Hard rule.** Kitchens 6, 12, 18, 24, 30, 36, 42, 48, 54 and 60 are held out. Never load them, not even to look. Practise on the other fifty; 1 to 5 and 7 to 11 were seen by the champion's makers, so report those apart.

**The problem.** A visit is 8 tasks in a chain, takes up to 2 hours, and a task the body can't do ends it. One such number can't tell two bodies apart. A machine runs 2 visits at a time.

**Do.**
1. **Break the chain.** Use `--tasks` and `--task-cap-s` to run one task in one kitchen as one trial. Measure the real cost per task, and how often the same trial gives the same result twice: the eye runs beside the control loop.
2. **Map the champion** (`bench/kitchen60/runs/2-unknown-k54/body`): all 8 tasks in at least 6 unseen practice kitchens. Report held or not, seconds, falls and invalid ticks per task. Save after every trial. Skip nothing silently.
3. **Propose the track:** families = tasks; score = held, plus a little for speed; guards = falls and invalid ticks. Use the measured spread to work out how many trials an exam needs to see +0.05, and what that costs on 1, 4 and 8 machines.
4. **Attack it first** with a body that stands still, one that lies limp, and one that thrashes. CloseDrawer or a task that is true at the start may pay for nothing.
5. **Name the two tasks** where a better body would gain most, with the logged cause of their misses. Those are the next briefs.

**Read** the `kitchen` cards and `rounds/kitchen-logs/`. Hand the proposed `track.json` and kit to the loop's thread; don't start the track yourself. Never commit RoboCasa's own files.
