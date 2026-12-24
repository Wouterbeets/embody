# How the two policies were trained

## Role
A record of how the getup and walking networks came to be. The trainer (about 380 lines, called train_loco.py) is not in the saved body, so this is pieced together from commits, comments, policy files and the engineers' message board ([engineers_board.md](engineers_board.md)).

## What worked (keep the idea)
- **Method:** PPO, in Warp-accelerated MuJoCo on one RTX 4090. The rig is rated at about 1 million steps per second with 4096 worlds. Training geometry was simplified (hull or capsule model); walk v1 and v3 are recorded as checked in the CPU kitchens.
- **One trainer for both policies**, same input layout and network shape. It ran in slices with a stop file, because one GPU served four engineers one job at a time and jobs were capped at 20 minutes.
- **Timeline, from a blank body at 20:02 (commit times):**
  - 20:17 trainer, C runner and navigation committed.
  - 20:25 **walk v1**, 4 minutes of GPU. Stands, crouches, walks and passes the reach suite in the CPU kitchen.
  - 20:39 **getup v1** (supine to standing in 1.1 s, "no assist") and **walk v2**. What v2 changed is not stated. It learned with a helping force that was then withdrawn: 65 to 70% stood with help, 49% when the help first reached zero, 100% in the trainer one 4-minute slice later, then 4 of 4 in kitchens 1 and 4.
  - 20:47 reward changed to pay for turning.
  - 20:56 **walk v3**. Turning reached 0.83 and -0.77 rad/s for 0.8 commanded, up from 0.33 and -0.29. Checked on the CPU in kitchens 1, 6, 7 and 9. This is the final walking policy.
  - 21:03 trainer gains counters beside the fallen robot.
  - 21:09 **getup v2**, the final getup policy, after a slice of about 6 minutes. On the same 42 shoved-over falls in kitchens 2 to 9 it stood up 40 times, v1 34.
- **About 67 minutes from nothing to final weights.** Neither network changed again through eleven kitchens and the unseen twelfth. Later gains came from navigation, planted legs and guards.
- **Train what the runtime will do.** Arms and waist driven from outside at 1.5 rad/s, random kicks and crouching to 0.30 m were part of training, and live limits were set at or inside them.
- **Command mix, read from the stored normalisation (inferred):** a clock running in roughly five samples of six, forward speed averaging 0.13 m/s with spread 0.36, sideways spread 0.19, turning spread 0.49 rad/s.
- **Action scale** looks like a quarter of the torque limit divided by joint stiffness (inferred).

## What failed or cost time (do not repeat)
- **Searching scripted launches** for getup, on cloud CPUs and the GPU. The saved cloud results show no success, and the scripts were deleted.
- **Not rewarding turning enough** at first.
- **A sweep that tested nothing.** One saved cloud evaluation covers three tasks in twelve kitchens, and all 36 runs crashed on a missing module.

## Unknown
The board does not settle these either: reward terms and weights (only that turning was rewarded more; that term rose from 0.41 to 0.83 during walk v3), learning rate, batch and rollout sizes, number of worlds used, step sizes of the assist curriculum, kick strength, randomisation of friction, mass or delay, termination rules, any symmetry term, critic inputs. GPU time is known only as slices: about 4 minutes for walk v1, about 6 to 8 for walk v3, about 6 for getup v2; the first getup shared its slices with walking.

## Old-card advice
- Right: train on the GPU, verify on the CPU, use exact input sizes.
- Not recorded as done: mirror symmetry, torque inputs, trips over obstacles, steady pushes of 0 to 25 N at the hand (asked for by the manipulation engineer).

## What was still weak at the end
- Success rates were posted on the board, not kept with the weights.
- Training saw only posture, speeds and foot contact. **Hand contact, nearby depth and what stands behind the robot were never inputs.**

## Refactor target
Budget an hour. Store beside each weight file its reward terms, curriculum, minutes and a fixed evaluation, so the next generation does not have to guess.
