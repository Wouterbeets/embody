# Arm IK and reach (champion: `manip.py`, solver and servo half)

## Role
Takes the working hand to a place and an angle given in the fixture frame (origin at the seen anchor, x to the right when facing it, y into the fixture, z up), at 500 Hz in plain Python. It owns waist, arms and hands. The legs belong to the planted stance.

## What worked (keep the idea)
- **One solver for everything.** Damped least squares over ten joints (three waist, seven arm), position and rotation together, with a weight for each of the six axes. Most contact motions keep position at full weight and turn rotation down from 0.16 to about 0.05, so the wrist gives way first.
- **Exact rotation error** through the quaternion logarithm, sound up to 180 degrees. Error per tick is capped at 5 cm and 0.3 rad. Joints at a limit are frozen and the rest solved again.
- **A rest posture in the null space** (elbow about 0.6 rad, shoulder rolled out 0.35 rad, gain 0.02) keeps the elbow out.
- **Selectable contact point:** fingertip 20 cm from the wrist-yaw frame, knuckles and pinch 16.5 cm, palm 11 cm.
- **Limits that mattered:** elbow no straighter than 1.28 rad, waist yaw 0.9, waist pitch 0.48; beyond that the shoulder lies on the worktop.
- **Raise the arm beside the body first, then fold it high, then go forward.** Every overhead or worktop motion starts this way.
- **Minimum-jerk straight lines,** a joint slew of 2 rad/s, gravity feed-forward on arms and waist, and a small position integral (6 cm at most) that stops along a probed direction. Waist feed-forward ended a rocking hand.
- **Way home.** After a miss the hand returns on planted legs before walking: above 1.05 m it retraces its remembered path, below that it backs out 12 cm. Before this the arm swept the kitchen and hooked handles.

## What failed or cost time (do not repeat)
- Letting the arm fall far behind its reference. It winds up against the torso (one microwave push reached 100 N) and the release tips the robot. Pushes there now end once the hand is 11 cm behind.
- Leaving a reach's feed-forward torque on while walking. Every command must state its torque, zero included.
- Restarting the process in mid-reach (kitchen 54). The new process did not know the arm was raised, pulled it down through an open door, and the body fell. The path is now saved in the checkpoint.
- Judging stances by IK alone. A microwave stance had to be restored because its replacement fell.

## Old-card advice
- Right: waist inside the solver, exact rotation error, per-axis weights, tool offsets, the 1.28 rad elbow cap, the 0.16 rotation weight, elbow-out entry, shifting weight back 3 cm on success.
- Too strict: the shoulder-roll floor of 0.33 rad; the champion used 0.10.
- Not adopted: damping based on manipulability.

## What was still weak at the end
- Reach is short. A stretched arm ends 5 to 7 cm before its target, and an object 58 cm behind the counter front could not be reached behind at all.
- The solver has no collision model, only joint limits. The arm cannot sense a forearm or elbow resting on something except as unexplained joint torque.
- Fingertip error against the real target is unknown to the body: the head camera cannot see overhead anchors (above 1.25 m) from the stance.

## Refactor target
Keep the ten-joint weighted solver and the fixture frame. Make reachability and body clearance explicit, so a stance is refused before walking to it.
