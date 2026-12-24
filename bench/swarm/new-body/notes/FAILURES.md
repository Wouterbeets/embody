# Failure Modes and Invariants, Second Edition

Read this before designing a module. It replaces the first edition. Tags: **[KEPT]** the old entry held up; **[CHANGED]** partly right, corrected here; **[NEW]** learned this generation. Evidence is a commit hash from the regrowth (f: K1-K11 log, k: K54 log), the ledger, a K54 receipt, or "body" (read in the final champion). The last section lists old advice that was dropped.

## 1. Scoring and simulation

- **[KEPT] Only a hold of 500 consecutive valid true ticks counts.** The first true tick is recorded separately and proves nothing. Expect the full hold in the task's bet, not the first true tick (f 14b2c92).
- **[CHANGED] Freeze late, not at first success.** The champion stops the arm only after 150 true ticks, and thaws if the state slips, so the motion gains margin first (f b677662). The 3 cm backward shift is still in the body.
- **[KEPT] Every task starts supine,** so getting up is the foundation.
- **[CHANGED] GPU policies transferred to the CPU kitchen without special work.** The first walking policy (4 minutes of GPU) passed the CPU reach suite (f d76fbec). Keep the CPU check, but do not budget for a transfer problem. Furniture mattered more: getup had to be retrained beside counters (f 90c8b9a).
- **[KEPT] No privileged truth in the controller.** Truth belongs in benches and reports.
- **[NEW] A bench with a perfect eye flatters a skill.** Deeper faucet strokes held on the bench and missed with the real eye from the floor in K5, K7 and K8 (f 3d781df). A nearer cabinet push won K9 and lost K5 with the real eye, 1 of 4 against 2 of 2 (f 6942141). Inject measured eye error, then confirm from the floor.
- **[NEW] Benches lie in small ways.** Drawers were tested from inside the neighbouring cabinet (f db3f1b5). The simulator wrapper dropped environment variables, so options never arrived (f 2a98e45). Check what the bench really ran.
- **[NEW] Memory is a shared resource.** Four parallel simulators ended K11 through the out-of-memory killer. Two workers with a 6 GiB free-memory guard had none (README).

## 2. Locomotion, balance and recovery

- **[KEPT] No height dead zones.** One learned policy owns the body from the fall until a stable stand (body).
- **[NEW] Standing is not proven when getup ends.** In K11, 2 of 17 starts collapsed within 2.6 s, with over 1,200 N on each foot, probably pressed into the floor (inferred, champion event log).
- **[NEW] A deterministic getup wedged against furniture repeats itself.** Switching to its mirror image after a while frees it (f b69380c).
- **[KEPT] Key navigation on the whole goal revision, including yaw.** Tolerances come only from the goal. No commit reports the old yaw deadlock again.
- **[NEW] Tipping cannot be saved on planted feet.** End the attempt when the capture point leaves the feet, so the walking policy can step. In 16 paired hand pulls of 29-59 N, falls went from 16 to 1 (f 67f60c6). Leave a hold that is already 200 ticks old alone (f bba80df).
- **[NEW] Sideways hand load spins planted feet.** Limit the hand, not the hips (f c4b2c9b). Feet turning while the hand stands still means it is pushing a post (f eea06f8).
- **[NEW] Reach torque must end with the reach.** A gravity feed-forward stayed on while walking (f edd3b5b). Every command states its own torque.
- **[NEW] Stops short of the goal are normal.** Counters, stools and stoves block stances. Plant when stopped inside the hold band (f dfa313b), let a look count on heading alone (f 3d87457), let the goal give way sideways (f 6b440d2), and rule out stances further in on the blocked side (f 3fa8a71, 2abd5e4).
- **[CHANGED] Fading torque near rated speed is still used, but it does not end invalid ticks.** K11 closed with 96 invalid ticks, of which 19 were rollbacks and only 3 velocity clamps (k11_world_live). The rollbacks the engineers traced came from arms wound up against a torso or panel (section 4).

## 3. Vision and grounding

- **[CHANGED] Pair frames with poses by frame sequence number.** The first state carrying a new number was sampled on the tick the frame was drawn. The champion needs no latency estimate at all (body), which makes the old clock-alignment work unnecessary.
- **[CHANGED] Depth bias is not a constant 14 cm.** The first detector had under 1% depth bias on drawers in held-out layouts (f 3269fbd). Errors depend on the fixture: coffee sightings came 10-14 cm short (f 2abd5e4), a pillar pulled the faucet 10 cm off (f a65aa7d), and in K11 the coffee aim was 18-21 cm too deep because a stray second vote on the machine overruled the first (f 1dbb0a5).
- **[NEW] Most late vision errors were identity errors, not blur.** Two handles fused into a ghost (f 9d71ff6), the neighbour's handles were taken (f 76cde41), twin coffee buttons averaged to a point between them (f 9643d97).
- **[NEW] Views closer than 4 cm share their errors.** Weight evidence by viewpoint. Existence and placement are separate questions (f e46d4ae, c748563).
- **[KEPT] Things above about 1.25 m are invisible from the stance.** Leaning the waist back was needed even for things at camera height, about 1.10 m (f 0f00170).
- **[NEW] Touching a hinged door destroys its anchor.** The handle swings away. Keep the anchor from before the first touch, across restarts too (f 79f1d82). In K54 the eye then took the neighbour's handles and the robot walked to another wall (k 54e77fd, 648bff8).
- **[KEPT] Header offset and sequence lock on the retina file.**

## 4. Manipulation

- **[KEPT] Rotate pelvis angular velocity to world once,** in the core model.
- **[KEPT] Elbow cap 1.28 rad.** **[CHANGED]** The shoulder-roll floor of 0.33 rad is 0.10 in the champion; the log gives no reason.
- **[KEPT] Tuck arms and thumbs near furniture.** Also fold the arm back the way it came after a miss, before walking; otherwise it hooks handles (f 3913bbb).
- **[NEW] A wound-up arm is the common cause of kicks and rollbacks.** Pushing past reach loaded the arm to about 100 N against the torso, and the release tipped the robot (f 0bb431d). A second cabinet door pulled 45 degrees instead of 34 laid the hand flat and blew up the contact solver (f 4cf070d). End a push when the hand falls 11 cm behind (f 0b2a684), and halve the pulling stiffness (f cc49b16).
- **[NEW] The body cannot feel, so it guesses contact from stalls and joint error.** Empty fingers ended within 0.010 rad and the thinnest real grip read 0.021 (f 1be310b), a narrow margin. A probe stopping early may be a handle bar (f a6cd108), a lip, or a hand swinging back in free air (f 3d782e0).
- **[NEW] Capping force in every direction broke other skills.** The drawer pull fell over when a directional cap became the default (f b5192ed). New behaviour in shared motion code should be opt-in.

## 5. Strategy choice and trust

- **[CHANGED] Two strategies help only if they differ in place.** The same motion at the same place meets the same thing (f e9d9534). The two coffee strategies had to stand in different spots (f ef6b0ec). CloseDrawer ended with one strategy.
- **[KEPT] Never bypass trust. [NEW] Trust belongs to a motion, not a name.** A rewritten skill needs a new id, or it inherits old distrust (f 18f986b, 2b8e934).
- **[NEW] Look before the second step.** After a miss at a two-door cabinet, check how the doors stand before choosing a finish (f 1c61829).
- **[NEW] Trust cannot end a hopeless run.** It bottoms out near 0.05, so equal failures take turns: K4 sweeps 108 misses, K7 drawer pushes 62. Ten task starts hold 723 of 966 misses. After two misses that end the same way, change place or look again (champion event log).
- **[KEPT] One settlement event per bet, and symmetric preemption.**

## 6. Restarts and method

- **[NEW] An install in mid-task is a hazard.** The new process forgot where it was laid down (f c4ca24a) and forgot a raised arm; standing pulled that arm down through an open cabinet door and the body fell (k df25ee4). Save the record within half a second, and withdraw first after any restart.
- **[CHANGED] Validate against several kitchens, paired.** Single-kitchen fixes regressed others repeatedly (K5 against K9 above; K4 drawers in f e9ad228).
- **[NEW] Measure the scene before acting on a diagnosis.** In K54 the cabinet arcs were widened for a leaf believed shut. It was open, and the change was reverted (k c5e0aee, 1586991).

## Dropped from the first edition

- **Never wipe the map:** aimed at latency jitter, which no longer exists. Deliberate wiping after a disproved sighting or a missed sweep helped (f a86fdf1, 0373786).
- **Analytic catch-gain leak, open-loop untangle whip:** irrelevant once the gait and getup were learned. The dangers were not retested.
- **Dead predictor threads:** none were built, and nothing in the log misses them.
