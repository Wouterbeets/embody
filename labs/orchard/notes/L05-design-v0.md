# L05 design v0 (written before any code was run or any score seen)

Question: can touch teach distance without teaching the wrong thing?

**World.** An episode is one camera session. Half the episodes are clean (depth estimate has per-target noise only), half have a
session bias (offset 2 to 4.5 cm, either sign, plus a small depth-dependent slope). The hand does 8 practice pushes at different
depths, then 4 held-out targets at new, deeper depths are aimed at blind, with no touch and no learning between them.
Each push is an impedance-controlled advance along the approach axis, to 3 cm past the corrected estimate or 20 N. Signals on the
wire: commanded and measured tip position, seven joint-torque residuals, one noisy look at the tip-target gap when the push ends.
Torque signatures come from the public G1 arm Jacobian for a tip, palm or forearm contact. Friction bumps, torque offset and drift exist.
**Regimes.** rigid handle: stiff target; compliant target: soft target, so contact force builds slowly; wrong link hits first: a counter
edge often stops the palm or forearm before the tip arrives. The other two regimes have a rare (5%) wrong-link hit.
**Primary.** Fraction of held-out blind aims within 1.5 cm of the true surface. **Guards.** success on clean episodes; share of accepted
labels wrong by over 1.5 cm; blind aims over 2.5 cm too deep (would push hard).

**Baseline.** Retains one offset. After each push whose stall AND load both pass conservative thresholds, move the offset a fraction of
the way to the touched position, step clipped. Forgets nothing; no contact means no update. Gain tuned on scratch seeds.
Reading chosen: "per-attempt" = one small bounded correction after every attempt (not "forget after every attempt", which would
make every retained arm win trivially on new depths).

**Arms: one swap each.** A detect by stall only. B by load residual only, zeroed on the start of the push. C by CUSUM change point on
load, label read at the change onset. D baseline + veto when joint torques fit a palm/forearm contact better than a tip contact.
E baseline + accept only if the gap look agrees the tip is at the target. F baseline detection, but touch position re-read from the whole
trace afterwards (fitted onset). G baseline + a no-contact push counts as "at least this far". H baseline labels, but robust shrunken
median over all retained labels instead of small steps.

**Predictions.** rigid: G gains (it unsticks far misses), H small gain. compliant: F and C gain because the baseline reads the surface too
deep; G is harmed because soft contacts look like misses. wrong link: E and D gain; A, B, H, F do not; H may be worse than
baseline as the counter is a consistent liar. Disproof: detector/filter arms do not beat the clipped baseline, or gains
come with loss on clean episodes. A neutral learner wins if clean harm dominates: never learning scores near ceiling on the clean half.
**Controls outside the ranking:** never learn; same learner with contact removed from the signals; perfect labels; known bias.
