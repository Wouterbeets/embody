# G1 football

Unitree G1 (menagerie, with hands) takes penalties, kicks for distance and keeps goal. Simulated; no published score exists for any of this.
**No human motion data.** The legs start from our own running policy (`bench/kitchen42/runs/10-merged-body/body/run_policy.bin`, trained
without demonstrations) and are retrained here with a ball.

## Pitch
Lengths that depend on a player's height are scaled by 1.32 / 1.80 = 0.733: goal 5.37 m wide and 1.79 m high, penalty spot 8.07 m out.
The ball is a full size 5 (radius 11 cm, 430 g) with air drag and no swerve from spin. On the turf it bounces 0.7 to 0.8 m from a 2 m
drop and rolls 6 m from a 1 m ramp, inside FIFA's tests for artificial turf (0.6 to 0.85 m, 4 to 8 m).

## Robot
Torque limits per joint are Unitree's (hips 88, knee 139, ankle 50, arms 25 and 5 N m). Driving torque fades from 77% of the rated joint
speed and is gone at 88% (hip pitch and yaw 32 rad/s, hip roll and knee 20, ankle 30), so no motor can push a joint past its rating.
The judge runs 1 ms physics with all of the menagerie's collision hulls, self-collision and loose finger joints. The menagerie's sole is
four points, so the ball meets the hull of the real foot mesh instead. The floor is a plane, which MuJoCo treats as solid all the way down.
The controller reads the simulator's own robot and ball state, decides every 20 ms, and is told the target.

## Rules (written before training)
Development uses seeds 0 to 999, the final score seeds 1000 to 1009.

1. **Penalties.** Each seed is five kicks. The robot starts standing 1.2 to 3.2 m behind the ball, up to 0.5 m to the side, turned up to
   17 degrees, with small joint noise. The target is drawn from four: 0.7 m inside a post, on the ground or 1.1 m high. A goal needs the
   whole ball over the line, one kick with the foot, and no second touch. Reported: goals in an empty goal, *on target* (the ball crosses the
   goal plane within 0.5 m of the target), mean miss, ball speed, and falls within 2 s of the kick.
2. **Longest kick.** Each seed is three kicks from the same kind of start, any run-up. Reported: carry (spot to first landing), distance when
   the ball stops or after 12 s, ball speed, falls. A kick after which the robot is not standing 2 s later counts but is marked.
3. **Keeper.** Each seed is ten shots from the spot, all on target, uniform over the goal mouth, 6 to 12 m/s. The keeper stands on its line in
   the middle and must stay on its line until the shot. A save means the ball does not cross. Baselines: a robot that only stands there, and
   an empty goal. Diving is allowed; every save is also marked as standing or fallen.
4. **Shoot-out.** The striker of event 1 against the keeper of event 3, both in one world, five kicks per seed.
