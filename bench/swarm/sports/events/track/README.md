# G1 track and field

100 m, standing long jump, running long jump and high jump for a simulated Unitree G1 with hands (1.3 m, 34.4 kg).
No published score exists for these, so the rules below were written before any tuning. No human motion data is used.
The running policy we start from was trained by reward alone in an earlier project (`bench/kitchen42/runs/10-merged-body`).

## Results

Seeds 1000 to 1009, run once, after all tuning. Details and lost bets: `results/`.

| Event | Valid | Mean | Best | Worst | Standing at the end |
|---|---|---|---|---|---|
| 100 m | 10 of 10 | **16.78 s** | 16.40 s | 17.24 s | 7 of 10, after braking |
| Standing long jump | 10 of 10 | **1.69 m** | 1.76 m | 1.61 m | 10 of 10 |
| Running long jump | 10 of 10 | **2.52 m** | 2.77 m | 2.37 m | 7 of 10 |
| High jump, ladder from 0.80 m | 10 of 10 | **1.06 m** | 1.10 m | 1.05 m | 9 of 10 after their highest clearance |

The robot is 1.3 m tall. `stayed_up` (only feet ever touch the ground) holds in 3, 0 and 2 of 10 for the first three, and after 7 of the 10
highest clearances in the high jump; over a whole ladder every robot goes down at least once.

## Rules (written first)

**Robot.** `kit/g1.py` with `train=False`: real link shapes, self-contact, moving fingers, 2 ms steps. Torque is cut by Unitree's
measured torque-speed curves, so a joint cannot drive itself past its no-load speed. The body reads the true simulated state
(pelvis pose and velocity, joints, the fixed position of line and bar). Every 20 ms it sets joint targets.

**Every attempt is different.** The seed draws shoe grip (0.8 to 1.1), up to 1 kg more or less on the torso, motor strength
(95 to 105 %), start pose noise, 5 cm sideways and 0.05 rad of heading. Seeds 0 to 999 are for development, 1000 to 1009 for the score.

| Event | Rule | Score |
|---|---|---|
| 100 m | Standing start behind the line, clock starts with the first command. A foot outside the 1.22 m lane, or a fall before the line, is no result. | Time when the torso crosses 100 m |
| Standing long jump | Both feet behind the line, standing. One jump from both feet, which must leave the ground within 20 ms of each other: the first ground contact beyond the line ends it. | Line to the rearmost mark any body part makes from then until 1 s later (as in athletics: falling back costs distance) |
| Running long jump | As above with a run-up of at most 40 m, leaving the ground from one foot. | Same |
| High jump | A free 2 kg bar, 4 m long and 30 mm thick, rests on two pegs. Run-up at most 15 m, leaving the ground from one foot. No mat. Good if the whole robot passes and the bar still lies on its pegs 2 s later. | Highest bar cleared, 5 cm steps, three misses in a row and out |

Also reported for each jump, 2 s after landing: `stayed_up`, nothing but the feet ever touched the ground, and `standing_at_end`,
it is upright again, perhaps after going down on a knee. Every seed counts, failed ones too.


## How it works

Six small networks, each a fast skill (50 decisions a second), and slow code that decides which one acts:

| Skill | Network | Trained as |
|---|---|---|
| dash | `dash.npz` | the run skill, paid three times as much for speed (100 m only) |
| run | `sprint.npz` | the earlier running policy, retrained for the lane, real motor limits and self-contact (`sprint.py`) |
| leap | `running.npz` | takes off from recorded running states (`bank.py`, `field.py:RunLong`) |
| over | `high.npz` | the leap, retrained over a bar that rises with each robot's own success (`field.py:High`) |
| spring | `standing.npz` | two-footed jump from standing (`field.py:StandLong`) |
| catch | `pace.npz` | brakes, gets up and stands, trained from recorded landings (`landings.py`, `pace.py`) |

`body.py` turns each phase into an `embody.Loop` bet, such as "within 90 decisions I have landed, I am up, and the jump came out as
I imagined". A lost bet is written to `<event>-wakes.jsonl` with the last seconds before it; those files decided what to change next.

**The robot tries the jump in its head first** (`imagine.py`). Eight metres before the line it plays the rest of the run-up in 48
copies of the world and searches three numbers: a small change of cadence, the point where the leap skill takes over, and how far beyond
the real line that skill is told the line is. Together they decide where the last step falls. The best ideas are tried again on a weak,
an average and a strong robot, and the aim once more at the takeover point. The copies are average robots: today's grip, weight and motor
strength are not given to them. The judged world stands still while the robot thinks, about 50 s of computing per attempt, so this is
not yet something a real robot could do live.

## Reproduce

    ~/hb/bin/python events/track/judge.py sprint|standing|running|high --seeds 1000:1010 --out DIR [--video 1000]
    ~/hbt/bin/python kit/ppo.py events/track/field.py:High --out /tmp/high --init running.pt --std 0.35 --warm 12 --hours 1
    ~/hb/bin/python events/track/test_judge.py

## Rounds (development seeds)

1. **100 m.** The old policy fell after 2 s with the measured motor curves. Retrained: finishes every training run, falls within 20 m
   under the judge (0 of 4, three versions in a row). Cause: training ignored contact between hands and hips. With that contact in
   training: 12 of 12 finish, mean 20.45 s, best 20.22 s.
2. **Standing long jump.** The reward was gamed three ways: a negative mark paid again every step, an episode that ended before the
   backward fall touched the ground, and a step over the line instead of a jump. After closing these: 7 of 12 valid, best 1.63 m; the
   others left the ground one foot after the other. A mirrored action keeps the feet together. The referee also timed feet on a 20 ms
   grid, which called legal jumps foul, so it now times each foot to the physics step; the rule text got its "within 20 ms" then, after
   results had been seen. 24 of 24 valid, mean 1.46 m, best 1.69 m.
3. **Running long jump.** The skill jumps well but took off 1.5 m early: mean 0.40 m. Imagining only the aim, with the same network:
   0.71 m in a light copy of the body, 1.38 m in the full model. An hour more training: 1.73 m, still 0.7 m early. Imagining cadence and
   takeover point as well, same network: **2.35 m, worst 2.14 m, best 2.65 m, 12 of 12 valid**.
4. **Landing.** A catching skill, taking over 0.3 s after touchdown. Taking over sooner cost distance (standing jump 1.27 m on average).
   Standing at the end of the attempt: 12 of 16 standing jumps, 9 of 12 running jumps.
5. **High jump.** Twenty minutes of training without one clearance: the reward counted the bar itself as a body part that had not
   passed. Restarted from the leap skill. The judge had a fault too: its pegs stood 15 mm too high and the bar rolled off by itself, so
   three clean passes were called misses. The bar now has flat ends, as in athletics, and `test_judge.py` checks that it lies still. After an
   hour the training bar stood at 0.94 m. Ladder from 0.60 m, seeds 0 to 3: 1.00, 1.00, 0.95 and 0.95 m. Most landings from that height end
   on a knee or on the ground.
6. **100 m, faster.** The first runner stuck at 5.3 m/s however long it trained. Three times the pay for speed, half the pay for smoothness and
   twice the exploration noise: 6.1 m/s in training with noise, but 0 of 12 under the judge, all falling at the start. Not the body this time: the new pay
   setting shared its name with the speed command, so training had run with a command of 1.5 m/s and the judge gave 8.5. With the same
   command: 12 of 12, mean **16.78 s**, best 16.34 s, top speed 7.4 m/s. Braking from that speed is harder: 8 of 12 stand at the end.
7. **100 m, again.** More training reached 6.8 m/s and fell in 12 of 12 judged runs. Every fall went away when the judge's robot could not touch
   itself, and taking only the hands out changed nothing: at that speed the thighs brush the pelvis, a contact the training model left
   out. `build(exact=True)` now gives training the real shapes there. After 23 minutes with it: 8 of 8, mean 15.55 s. After 36: 15.14 s, but
   3 of 12 fall on the way.
8. **Standing long jump, longer training, same contact added:** 24 of 24 valid, mean **1.70 m**, worst 1.63 m, best 1.79 m.
9. **High jump, longer training with the bar allowed above 1 m, and imagination that also counts the room left above the bar:** ladder on seeds
   0 to 3 from 0.975 to 1.05 m, best 1.10 m.
10. **100 m, a steadier fast version (partial).** Falls cost eight times as much; stopped after 14 of 27 minutes. No falls left before the line,
    but the robot weaves ever wider and leaves the lane in 9 of 24 runs (mean of the other 15: 15.15 s). Weaker steering made it worse. The
    scored version is the slower, reliable one of round 6.

## Limits and what is unfinished

- Simulation only. The robot reads its true position and speed, and the world waits while it plans a jump.
- Motor torque follows Unitree's measured curves at every step, but an impact can still turn a joint faster than its no-load speed for a
  moment: the largest excess is in `peak_joint_speed` (1 = no-load speed). Finger motor figures are guesses.
- The high jump rule asks for a take-off from one foot and a bar that stays up, not for a clean landing, and there is no mat. Many landings
  from 1 m would damage a real robot.
- The ladder draws a new seed for each try, so a try is a slightly different robot on slightly different ground.
- Next for the 100 m: pay for a straight line at 8 m/s (the drift penalty is too small for the 1.22 m lane), then judge again.
  Checkpoints of the 15.1 s version exist outside the repository.
- Next for the finish and the landings: retrain `pace.npz` on states from the current skills (`landings.py` now records them; not run yet).
