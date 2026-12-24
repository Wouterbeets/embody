# Q17 plan, written before anything was scored on the new floor

**Question.** Does the ranking of today's G1 controllers survive a floor that closes the ways the first one flatters them? Then: does a merge of Q10's two bodies beat both there?

**Where it lives.** `kit/g1floor2/world.py` builds on version 1 and doesn't change it. It stays in this folder, because a new file in the shared kit would change the fingerprint of the exam that is running.

## Version 2

| Change | How |
|---|---|
| Command times | First command at 6 to 8 s, each lasts 2 to 4 s, drawn from the seed. The body sees only the present command |
| Noise | On gyro, tilt and joint speeds. Size drawn per trial, up to the ranges that published controllers for the real G1 were trained with (below) |
| Delay | The whole sensed state arrives 4 to 20 ms late, drawn per trial. Otherwise a body could get a fresh turn rate from the late positions |
| Torso sway | RMS of the torso's turning, apart from the commanded turn, while upright. Guard `shake` is the part above a ceiling, set from the first champion and Q06's after the ranking runs |
| Family `spot` | Step to a point 0.1 to 0.5 m away, up to 0.5 rad turned, and stand there. The world gives the usual velocity command, computed from the error as a kitchen planner does, and also the error itself |
| Family `hands` | From 1 s before the first command, another controller holds the arms out in front and each hand carries 1 kg. The body is told the arm targets |

A body written for version 1 runs unchanged.

**Numbers for the real G1.** I found no published measurement of the G1's sensor noise, so these are training ranges, which are likely wider than the truth:
turn rate ±0.2 rad/s, tilt ±0.05, joint speed ±1.5 rad/s ([HoST, appendix B](https://arxiv.org/pdf/2502.08378), deployed on a G1;
[Unitree's own training code uses the same](https://deepwiki.com/unitreerobotics/unitree_rl_lab/3.2.1-locomotion-velocity-tracking)).
Delay: [10 ms on observations](https://arxiv.org/pdf/2611.38538) in one simulation study of the G1, [0 to 20 ms on commands](https://arxiv.org/html/2612.09601) in training for another that ran on the robot; HoST trains with up to 100 ms.

## Then

1. **Rank** a limp body, a statue, the first champion, Q05, Q06 (the present champion) and Q10's `candidate` and `candidate-patched` on the same 119 trials, 17 per family. Report old and new order.
2. **Spread.** From the paired differences: how many trials does an exam need to see +0.01 with 80 percent power?
3. **Merge**, starting from the present champion's network, one part at a time: Q10's handover, the waist, the speed loops of the patched body, arm targets in the network's memory, exact stops. A part stays if it gains on 35 or more paired sweep trials. Sweeps use
   seeds 100,000 to 499,999.
4. **Final comparison** on 119 fresh trials from 500,000 to 999,999, drawn after the merged body is finished: merged, both Q10 bodies, the present champion.

**Drop the merge** if three parts in a row bring nothing. **The floor is wrong** if a statue or a limp body scores above 0.35 overall, or if a body's score depends on the noise being filtered in one particular way.

Nothing is frozen, the track isn't started, and all runs that are compared come from this machine.

## Added while the ranking ran

A second search again found no published measurement of the G1's own sensing delay or sensor noise. The nearest is [hand to hand 50 to 64 ms in teleoperation](https://arxiv.org/html/2602.11321v1), filmed on a real G1,
with 32 ms left over when the motor control's own lag is taken out; that still contains the motion capture and the network. So 4 to 20 ms is a careful guess below the ranges used in training, and it was fixed before any body was scored.
