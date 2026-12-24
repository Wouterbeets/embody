# Next brief: open both cabinet doors and keep them open

**Why.** OpenCabinet is the weakest kitchen task: 3 of 12 trials held (kitchens 13 and 20). The eye is not the problem, the pull is.

**What goes wrong** (door angles logged by `tools/watch.py`; both doors must pass 1.41 rad)
- The door is let go at 0.1 to 0.5 rad and swings shut (kitchens 28, 40, 50).
- The second door snaps inward through its stop while the robot falls (kitchen 34). After that nothing can win the scene.
- One try takes 30 to 50 s, so only two or three fit in a trial.

**Try, one at a time.** Hold the first door until it is past 0.6 rad. Hook deeper, or pull from the door's edge once it is ajar. Open the second door
from outside the first one's swing. Give up at once on a door that stands inward, and say so in the log.

**Target.** Half of the practice trials held, with no more falls than the champion. Practise on OpenCabinet in kitchens 20, 28, 34, 40 and 50 first,
then on ten kitchens you haven't tuned on.

This is the same work as queue item Q18, which has leads on door width and repeated pushes. Treat the numbers above as an addition to it.
