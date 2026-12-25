Final state: body/controller.py is the best of my versions. It passes `practice.py check`. It does not walk well: practice scores are about 0.01 to 0.02 and it falls about 7 times per trial. Budget is spent (60 of 60 trials, 13.1 of 40 minutes).

What it does: standing and lowering from 0.95 m to 0.90 m over about 2 s, then a time-based alternating gait (0.35 s steps). Each swing foot is placed by a Raibert-style rule in the body frame. Joints are PD position control: cmd = 3.5*(q_des - q) - 0.12*dq, with IK for each leg (planar two-link plus hip roll). Pitch is balanced by ankle pitch (gain 2.0), roll by hip roll (gain 1.5) plus a weight shift toward the support foot. Yaw is not controlled. The controller does not handle layouts 2.0 or 3.1 in practice; I wrote a parser, but I only saw layout 1 in these trials.

Practice scores of this version: weak_knee:4 0.010, ice:1 0.011, weak_knee:9 0.009, ice:13 0.020. shove:3 and payload:2 scored 0 on earlier versions, and I did not rerun them on this one. Main failures: lateral collapse just after walking starts, and a slow drift that shows up while the body is still standing.

What I wish I had known: the sign conventions for hip roll and pitch, and that pelvis height 0.80 is the walking height. I lost about 30 trials to sign flips. Logs keep only every 50th tick, so I could not see per-tick events.

Notes:
- Held: the three telemetry layouts and the 500 Hz tick. Pitch = -(hip+knee+ankle) on a flat foot seemed right for ankle balance.
- Wrong or misleading: the 0.80 m height and 0.28 s step as starting values. The IK for 0.95 m was clipped, because the default posture's ankle sits about 0.07 m up, not 0.06 m.
- Useless for me: the QP-per-tick design. It was too heavy for this budget and I did not build it.
