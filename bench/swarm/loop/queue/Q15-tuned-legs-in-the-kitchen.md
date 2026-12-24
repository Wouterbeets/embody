# Q15: do the tuned legs help in a kitchen?

**Why** The loop improves a walking network on a bare floor. That only counts if it carries over to the kitchens. Q06's network walks with its arms 0.19 rad further out, on Menagerie's G1, and a kitchen has counters, handles and RoboCasa's own robot model.

**Compare** the kitchen champion (`bench/kitchen60/runs/2-unknown-k54/body`) with the same body whose `loco_policy.bin` and `loco_policy.json` come from `rounds/Q06-g1-tune-the-net/candidate`. First check that both use the network the same way (inputs, order, gains, rates).

**Never load** the held-out kitchens 6, 12, 18, 24, 30, 36, 42, 48, 54 and 60. Setup is in `bench/swarm/kitchens`. A visit needs about 6 GB and 1 to 2 cores, so run two at once.

**Do.** Single tasks, paired by kitchen, seed and task: at least 6 practice kitchens and the tasks with the most walking. Run both bodies on one machine. Run a few trials twice with the same body first, to see how much a repeat differs.

**Measure.** Task held or not, simulated seconds until the stance is reached, blocked walks, contacts of arms and hands with furniture while walking, falls, invalid ticks.

**If it is worse,** find out which change does it (arm offset, leg gains), and try the network without it. Hand in the best version, or say plainly that floor gains don't carry over.
