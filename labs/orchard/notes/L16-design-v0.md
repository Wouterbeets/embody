# L16 design, written before any code or score exists

Question: when does combining two improvements make a worse body?

## World
One-dimensional hand follows a moving target through a delayed, noisy sensor while holding a load.
Controller = six named settings ("lines of a file"): kp, kd, smooth (sensor filter), lead (prediction),
cap (command limit), grip. Physics: first-order actuator lag, inertia, and a load that slips when
inertial force exceeds friction x grip. A firm grip stiffens the arm and adds actuator lag by a drawn
coefficient (`couple`). That path is in the body, not in the controller's code.

A common ancestor is practised separately by two parents, on real rollouts, by the same hill-climb:
parent 1 on fast targets with light loads, parent 2 on slow targets with heavy, slippery loads
(sometimes a noisy sensor). Each keeps only changes that earn their place, giving a small patch.
Nothing says which settings they will change or whether the patches will get on.

Test, identical for all arms: specialty 1, specialty 2, and a composition never practised
(fast target AND heavy slippery load), in equal shares.
Regimes only change draw ranges: compatible (couple near 0), hidden dependency (couple large),
shifting environment (couple intermediate; delay, noise and load drift between practice and test,
direction drawn per seed).

## Arms (same 96 practice episodes on the two specialties for each)
base: all 96 to pick the better parent. A: union of the patches; a setting both changed goes to the
better parent. B: as A, but if both patches touch settings that the code reads in the same expression,
that group comes whole from the better parent. C: nearest-centroid gate on 12 warm-up readings picks a
parent per episode. D: ridge regression of return on those readings picks among parent 1, parent 2,
merge. E: start at the better parent, practise how much of the other's patch to add, per setting.
F: run the merge, switch once to the gated parent on slip or oscillation felt on the wire. G: test the
merge against the matching specialist on each specialty; drop offending settings, else keep the better
parent. H: accept the merge only if it loses on neither specialty, else the better parent.

## Causal prediction
A beats base when couple is small and loses when it is large, although the patches overlap in no line.
B does not fix that, since the code does not show the path; G, H do, since they look at behaviour.
Gates (C) keep specialties but cannot do the composition better than the better parent.

## Metrics
Primary: mean over the three case types of the fraction of scored steps on target with load held.
Guards: worst-specialty score, drop rate; also composition score and settings overlap.
Resources reported: practice episodes (96 for all), inherited episodes (parents' training).

## Disproof
A not worse than base in "hidden dependency", or B repairing it as well as G/H, disproves the story.
Neutral learner that could beat this: spend the 96 episodes practising the better parent further, with
no second parent. Off-ledger control. No-signal control: merge with a patch whose values are moved to
the wrong settings. If either does as well, combining lineages explains nothing.
