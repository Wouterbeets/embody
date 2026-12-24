# What earlier rounds learned about robo12

`confirmed` passed an exam on fresh trials. `practice` is a lead, not a fact. `refuted` was tried and failed: don't repeat it unchanged.

## [practice] A walker that only knows one direction can be steered by rotating the frame it sees

Evidence: 0.43 to 0.56 on 12 practice trials against the same trials, falls no higher

Breaks when: turning faster than 0.5 rad/s at 1.6 m/s: more falls. Slower than 0.3: it misses waypoints

Leave the gait alone and turn its x axis slowly towards the goal. Feed it position as a path unrolled in that frame. The first version rotated positions about the world origin: far from
the origin a small turn then moved the robot by metres in its own eyes, its foot targets jumped, and it fell 8 to 10 times per trial.

## [practice] Making the steered walker believe it is 0.3 m/s faster than it is slows it down and removes most falls at the same score

Evidence: 12 trials per variant (payload, weak knee, shove): falls 8 to 3, score 0.76 to 0.74, with a 0.3 m/s offset on the reported forward speed; turning less when tilted gave the same

Breaks when: correcting in proportion to speed above 1.3 m/s, at gain 1.0, makes it fall all the time (76 falls), because it fights the gait's own rhythm

In exam 001 the extra falls came mostly under payload (26 against 0), usually above 2 m/s and with the waypoint far off to one side: heavier bodies run faster, then turn. Sweep only, 12 trials each, so the
difference between the two milder variants means nothing yet. Combining them is untested.

## [practice] An unknown telemetry format makes the reference walker go limp for the rest of the trial

Evidence: new_firmware scores 0.24, the worst family, with 11 falls in both trials looked at

Breaks when: never: it has no reader for formats 2 and 3

Format 2 nests the fields, format 3 also switches to degrees and per-joint objects. Everything the gait needs is still there.

## [refuted] Steering at full speed follows the route much better but falls more

Evidence: exam robo12/001 on 72 fresh trials: score 0.44 to 0.60 (p < 0.001), but 0.65 more falls per trial against a limit of 0.5, so it was rejected

Breaks when: practice did not warn of it: on 12 practice trials falls had gone down by 0.17

The idea of turning the frame holds in every family. The price shows only with enough trials, because falls come in bunches: most trials have none and a few have many. Use at least 48 practice
trials before asking for an exam on a track that guards falls. Next: turn more gently when tilted or just shoved, or slow down for corners.

## [inherited] Look again late in a reach

Evidence: +0.151 (0.131 to 0.172) in a toy world, on fresh seeds

Breaks when: with 0.30 s of camera delay it is worse than no look, and it stops paying when body errors fall below about 0.6 of those assumed

Six frames from 60 percent of the way beat six frames before starting. No contact physics yet: that is Q08.

## [inherited] The model belongs in the slow loop: it writes the reflex, it does not drive

Evidence: bench/kitchen60, Kitchen 10: 8 of 8 tasks in 6 min 38 s with no wake at all

Breaks when: in a single stationary task with no surprises, a plain agent did as well or better (pendulum ladder: 7 links against 5)

Being slow is fine there, because its product is code that runs at 500 Hz without it. It can also take advice from a person in words or by being shown, which a search can't: that is Q04.

## [inherited] Two ideas that each work can lose together

Evidence: late look and sensor clock combined scored 0.697 against 0.721 for the strong control; in the merge lab, testing the merged body came within 0.006 of the best selector

Breaks when: when the ideas touch different parts of the body and different moments

Merge candidates only as a new candidate with its own practice run and its own exam. Never promote a sum of separate gains.

## [inherited] Judge on trials drawn after the body is sealed

Evidence: earlier campaign of 16 labs: 8 went to one confirmation on fresh seeds, 7 held and 1 broke a guard it had passed in discovery

Breaks when: when the world itself is wrong: fresh seeds repeat its mistakes

Also ask an outsider to review before the exam. The reviewers there found stronger rivals that cut a claimed gain from 0.071 to about 0.03, and one that matched the winner outright.

## [inherited] Take numbers from receipts, not from summaries

Evidence: Kitchen 54, visit 1: the write-up says 0 falls, 0 invalid ticks and 1027 s, the receipt says 2 falls, 6 invalid ticks and 1243 s; visit 2: 61 invalid ticks, not 0

Breaks when: when the receipt itself is written by the body being judged

The tasks held are the same in both. But a champion's guards are part of its score, so later bodies must be compared with the receipt.

## [inherited] A fresh body grown from prose notes can beat the patched one it came from

Evidence: bench/kitchen60: 42 scripts became 43 cards, then 16 modules that cleared 11 kitchens in a row

Breaks when: never compared with patching under equal budgets, so it may be the second attempt that helped: that is Q03

The cards kept three things: the idea that worked, the hack not to repeat, and a target for the rewrite. No code and no weights were passed on.

## [inherited] Compare with the strongest simple rival, not with the weakest champion

Evidence: earlier campaign: a sensor clock gained +0.071 over its baseline and +0.028 over a better one; a planner did no better than a one-line last-resort rule

Breaks when: when no rival exists yet: then say the gain is against a weak baseline

Before claiming that an idea works, spend ten minutes making the old way better by tuning alone. If tuning closes the gap, the idea was not needed.

