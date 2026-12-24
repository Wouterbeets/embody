# The walking, standing and crouching policy

## Role
One learned network stands still, walks in any direction, turns and crouches. Navigation gives it a velocity; idle standing gives it zero. During reaching the legs belong to a separate planted controller.

## What worked (keep the idea)
- **Shape and rate.** 105 inputs, hidden layers of 512, 256 and 128 with ELU, 29 outputs (legs, waist, arms; fingers excluded). About 222,000 weights, 0.9 MB. It decides at 50 Hz and holds its joint targets in between. A 30-line C function runs it.
- **Inputs.** Gravity direction in the pelvis frame; pelvis angular and linear velocity; pelvis height; commanded forward, sideways and turning speed; crouch depth; sine and cosine of a gait clock; one contact bit per foot (above 5 N); 29 joint offsets from the nominal pose; 29 joint speeds; the previous action. The loader rejects a wrong size.
- **Previous action means what was really applied**, after joint limits and after someone else's arms were substituted.
- **Outputs** are offsets from a slightly bent stand (hip -0.30, knee 0.62, ankle -0.32 rad), scaled per joint: 0.22 rad at hip pitch and roll, 0.35 knee, 0.44 to 0.55 elsewhere, 0.07 at the last two wrist joints.
- **Gait clock** runs at 1.45 Hz plus 0.35 Hz per m/s and freezes when the command is nearly zero.
- **Trained range:** 1.2 m/s forward, 0.6 back, 0.5 sideways, 1.3 rad/s. Forward and sideways are scaled together so direction survives saturation. Commands ramp at 1.5 m/s² and 4 rad/s².
- **Someone else may own the arms.** Waist and arm targets can be replaced while the legs stay learned, slewed at 1.5 rad/s, the rate used in training. Crouch: trained to 0.30 m, limited live to 0.25 m.
- **One owner of clock and last action.** If another rung drove the body for more than two ticks, the policy's memory is reset.
- **Planted legs for manipulation.** The learned legs step when pushed, so a pull could turn the body. A hand-written stance keeps the feet exactly where walking left them, holds the true centre of mass over them, and accepts lean, bow, straighter knees and sideways weight. When balance is lost anyway, the learned legs take over because they can step.

## What failed or cost time (do not repeat)
- **Turning was almost ignored** in the early versions: 0.33 and -0.29 rad/s for a command of 0.8. A reward change brought 0.83 and -0.77; forward then tracked 0.39 of 0.4 m/s, back 0.29 of 0.3, sideways 0.27 of 0.3, and 12 of 12 walks to a goal arrived (K1, K6). The first version walked at 24 to 87% of the command. Small turn commands remained the worst tracked, so navigation integrates them out.
- The wire remembers the last torque sent. A reach's gravity torque stayed on while walking until every command stated zero.
- Weak planted legs: forward and sideways feedback had to be stiffened for an outstretched arm, and sideways balance moved from the ankles to the hips.

## Old-card advice
- Right: one learned policy for standing, stepping and transit; exact input size; the C runner; direction-preserving limits; retiring the analytical gait.
- Not used: run-time mirroring by gait phase. The network is only roughly symmetric (about 30% mismatch on random inputs, checked for this card).
- Not followed: folding manipulation stance into the policy.

## What was still weak at the end
- Its velocity and height inputs come from the simulator's true pelvis state.
- **It cannot feel hand forces or see the floor.** It notices low objects and hand loads only through motion. Random kicks were in training, steady hand loads and trips are not recorded. Under a drawer pull the learned stand drifted 10 cm and 0.44 rad.

## Refactor target
Keep one policy and one owner, with the same input discipline. Report command tracking for each direction before installing.
