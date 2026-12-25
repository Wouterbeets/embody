# Board

Rebuilt 2026-12-25T09:44:14Z from the records by `loop.py board`. Don't edit it by hand.

## g1-floor

43-motor G1 on a bare floor: get up from a random lying pose in 7 s, then follow five random walking commands. Families change what the controller is never told: a shove, 4 to 9 kg on the torso, a slippery floor, one weak leg.

**Champion:** reign 2, `f26afe8cd6d6e8a0`, Q10: controller regrown from notes around the first champion's networks

| Exam | Candidate | Champion score | Candidate score | Gain | Verdict |
|---|---|---:|---:|---|---|
| 001 | Q06: last layer and motor gains of the walking network, tuned on a CPU | 0.883 | 0.913 | +0.031 (p 0.0001, bar 0.0500) | replay +0.030; **promoted** |
| 002 | Q10: controller regrown from notes around the first champion's networks | 0.895 | 0.923 | +0.029 (p 0.0001, bar 0.0500) | replay +0.020; **promoted** |

Practice runs: 6. Best five, on practice trials only:

- 0.887 `e499b5b6` Q05 final: early handover with momentum, push when stuck, faster steps on ice (gate .12-.20)
- 0.884 `0ac02bfa` Q05: early handover with momentum, push when stuck, faster steps on ice
- 0.875 `37c10200` champion reference
- 0.869 `37c10200` champion, 6 per family
- 0.857 `1123e4c8` integral trim on the velocity command

## g1-floor-v2

Version 2 of g1-floor. 43-motor G1: get up from a random lying pose, then follow walking commands that start at 6 to 8 s and last 2 to 4 s each. Its senses are 4 to 20 ms late and noisy. Families change what the controller is never told: a shove, 4 to 9 kg on the torso, a slippery floor, one weak leg. Two new ones ask for more: spot (step to an exact place and stand there), hands (walk while another controller holds 1 kg in each hand).

**Champion:** reign 1, `5a081edf9a38977d`, Q17: Q06's network merged with regrown reflexes, waist damping that allows for late senses

| Exam | Candidate | Champion score | Candidate score | Gain | Verdict |
|---|---|---:|---:|---|---|
| 001 | Q17: Q06's network merged with regrown reflexes, waist damping that allows for late senses | 0.849 | 0.867 | +0.018 (p 0.0003, bar 0.0500) | replay +0.031; **promoted** |

## kitchen

RoboCasa kitchens with the 43-motor G1: one task in one kitchen per trial, starting on the floor. A task held for a second pays 0.8, plus up to 0.2 for speed within 150 simulated seconds; anything else pays nothing. Practice and exam use different kitchens. Easy mixes the three tasks that the first champion hardly ever misses. CloseDrawer is left out, because blind bodies close the drawer too.

**Champion:** reign 0, `3e9b927f891aec3f`, the kitchen champion, unchanged (bench/kitchen60/runs/2-unknown-k54)

## robo12

bench/robo's 12-motor walker following its route for 40 s, one unannounced fault per family. Half the score is time upright, half is progress along the route.

**Champion:** reign 0, `06ce0d7573303047`, bench/robo's hand-tuned reference walker

| Exam | Candidate | Champion score | Candidate score | Gain | Verdict |
|---|---|---:|---:|---|---|
| 001 | steer by rotating the walker's frame, 0.5 rad/s | 0.439 | 0.596 | +0.157 (p 0.0001, bar 0.0500) | rejected: guard falls rose by 0.6528 (limit 0.5) |

Practice runs: 2. Best five, on practice trials only:

- 0.558 `06e323f1` steer by rotating the walker's frame, 0.5 rad/s
- 0.428 `06ce0d75` champion reference

## robo12-v2

bench/robo's 12-motor walker following its route for 40 s, one unannounced fault per family. The score is time upright times progress along the route at 2 m/s, so standing still earns nothing.

**Champion:** reign 1, `ac3e413a8a66fcec`, Q01 + Q02: steers through corners, reads renamed telemetry, removes a false tilt

| Exam | Candidate | Champion score | Candidate score | Gain | Verdict |
|---|---|---:|---:|---|---|
| 001 | Q01 + Q02: steers through corners, reads renamed telemetry, removes a false tilt | 0.256 | 0.639 | +0.382 (p 0.0001, bar 0.0500) | replay +0.349; **promoted** |

Practice runs: 4. Best five, on practice trials only:

- 0.652 `ac3e413a` Q02 turning merged with Q01 senses
- 0.507 `f7fb5c06` Q02: slower, slower still in long turns, turning at 0.8 rad/s
- 0.355 `1bc3c693` Q01: steering walker that reads renamed telemetry and removes a false tilt
- 0.288 `06e323f1` champion 0

## robo12-v3

bench/robo's 12-motor walker following its route for 40 s, one unannounced fault per family. The score is time upright times progress along the route at 2 m/s, so standing still earns nothing. Progress made while the loaded feet slide faster than 0.8 m/s (mean of half a second) doesn't count: version 2 paid full marks for skating.

**Champion:** reign 1, `c8f87b54f2d58f4d`, Q12: gait and steering numbers evolved on whole trials, with limits on sliding and effort

| Exam | Candidate | Champion score | Candidate score | Gain | Verdict |
|---|---|---:|---:|---|---|
| 001 | Q12: gait and steering numbers evolved on whole trials, with limits on sliding and effort | 0.639 | 0.952 | +0.313 (p 0.0001, bar 0.0500) | replay +0.326; **promoted** |

Practice runs: 2. Best five, on practice trials only:

- 0.962 `c8f87b54` Q12: gait and steering numbers evolved on whole trials, limits on sliding and effort
- 0.649 `ac3e413a` champion 0

## robo12-v4

robo12-v3 with a real robot's delays: torque follows a command with a time constant of 2 to 8 ms and every reading is 2 to 8 ms old. Each trial draws both, and the body isn't told. Full marks need 2.5 m/s instead of 2. Ice now reaches the feet, with a friction of 0.4 to 0.6; in versions 1 to 3 it changed nothing. The other families, the guards and the ceilings are version 3's.

**Champion:** reign 1, `78a31f52640d3ddb`, Q22: the planner's numbers searched, with a measured delay

| Exam | Candidate | Champion score | Candidate score | Gain | Verdict |
|---|---|---:|---:|---|---|
| 001 | Q22: the planner's numbers searched, with a measured delay | 0.760 | 0.952 | +0.192 (p 0.0001, bar 0.0500) | replay +0.196; **promoted** |

Practice runs: 1. Best five, on practice trials only:

- 0.758 `2355f919` champion 0

## robo12-v5

robo12-v4 on ground that isn't level (slopes up to 8 degrees, bumps up to 3 cm, an edge of 5 cm on half of the routes; gentle ground more often than rough), with delays of 0 to 20 ms that come and go, a family with two troubles at once, and a family of strange ones. Full marks need 3.5 m/s. Exams also draw three strange troubles that practice never shows. They are in kit/robo12rough/unlisted.py and tests/test_unlisted.py: whoever builds, tunes or grows bodies must not read those two files, nor play trials with seeds of 1000000 or more, nor quote either in a card, brief or report.

**Champion:** reign 0, `78a31f52640d3ddb`, version 4's champion: the planner grown from notes, tuned, with a measured delay

## Lessons

| Track | Status | Claim | Breaks when |
|---|---|---|---|
| all | practice | Adding up what each promotion's replay measured does not stop small losses from piling up; playing the first champion again does. | candidates differ at random instead of always selling the same family; then both rules let at most 0.1% through |
| all | refuted | An agent that is offered a regression check will use it after every repair. | one agent only; the check took up to 9 of its 25 minutes |
| all | practice | Compare pictures and states byte for byte before trusting a faster simulator | never |
| all | practice | A walk that is blocked must count as a miss, or the body repeats it forever and never tries anything else | when the block is short, such as a door still swinging; allow one retry |
| all | refuted | A body that shares a process with its world can win any exam without moving | with kit/cage.py, where the same bodies score 0 and champion scores stay identical on 52 of 52 trials |
| all | refuted | A champion that breaks the world in some trials can never be examined again | with kit/cage.py from Q11 on, where hangs, floods and malformed replies end as the body's own error or a bad command |
| all | confirmed | A perfect score can hide a body that is not doing the task; replay the wins and check the thing you meant | never |
| all | practice | A policy practised with the robot's self-collision switched off learns limb paths that trip it on the real model | slow gaits. Walk and stand were trained without self-contact and never fell in 20 exam runs each |
| all | practice | After a missed reach, bring the arm back along its own path on planted feet before walking | not seen to fail; in the logs of kitchens 1 to 11 the withdraw step was kept 171 of 171 times |
| all | practice | On a MuJoCo height field a box foot loses its heel contact as soon as the sole tilts by a third of a degree, unless the older contact solver is chosen | a flat sole on a flat field keeps every contact, so a standing robot doesn't show it; other versions weren't tried |
| all | practice | Before trying again, check that the scene can still be solved | scenes that no action can break for good |
| all | practice | An empty file system and no network do not stop a body from remembering earlier trials | from Q11 on every trial has its own user and session key ring, and trials run in random order |
| all | practice | A world process killed for lack of memory must fail the trial, never count as a scene that can't be built | machines that hide the kernel's kill counter |
| all | practice | A goal that is measured again on every tick can flip between two readings and never be reached | goals that really move; then follow them with a filter and a limit on how far they may jump |
| all | inherited | Look again late in a reach | with 0.30 s of camera delay it is worse than no look, and it stops paying when body errors fall below about 0.6 of those assumed |
| all | practice | When a policy falls on one body and not on its twin, print the first contact between limbs before proposing a cause | falls with no unusual contact, where balance or motor limits are the place to look |
| all | practice | With known frame times, using every camera frame during a reach hits as often as a late look and takes 0.4 s less. | when the frame times are wrong and the camera is slow (29 of 60 at 0.3 s, no better than one early look) |
| all | practice | On long exams the judge must tell a machine's failure from a body's, by letting the other body try the same trial on the same machine. | both bodies fail the same trial for different reasons |
| all | practice | Without frame stamps, estimate the camera delay from the moving hand; assuming a wrong one throws the late look away. | when frames are already stamped (nothing left to estimate), and on small errors for an eye that looks all the way (45 to 45) |
| all | inherited | The model belongs in the slow loop: it writes the reflex, it does not drive | in a single stationary task with no surprises, a plain agent did as well or better (pendulum ladder: 7 links against 5) |
| all | practice | Showing the policy a mirrored body in the second half of each stride about halves the practice needed to run at 5 m/s | tasks with no stride (stand) or with a handed action (throwing, catching). One seed per arm, and neither run went to the end, so the final level may be equal |
| all | practice | Misses pile up in a few scenes: most tasks are won within two misses, and one that has missed five times usually needs new code rather than another try | when the scene changes between tries: the pan in kitchen 54 was won on the 26th sweep and the steak in kitchen 6 on the 9th, on unchanged or slightly changed code |
| all | practice | Sending many near-copies to exams dethrones a champion in fewer than one reign in ten | for lopsided differences, see rare-disasters-pass; the sign-flip test without the minimum gain and family limits reached 22.6% |
| all | practice | Swapping a body's code while a hand is behind or inside something throws the robot | swaps between attempts, with no hand out: none of the later ones caused a fall |
| all | practice | A fresh builder with good notes builds a much better body than one with nothing, and notes distilled again from better bodies help again | the size is unsure, 0.11 to 0.26, because this round's control bodies were worse than Q03's; Q03's thin first notes (11 cards) did not help; never tested on a changed robot |
| all | practice | Notes help a fresh builder once they say how the thing works and in what format its data comes, not when they only list warnings | not settled; it needs about 12 bodies per arm |
| all | practice | When the best body is what you want, hand over the notes and the code | patched bodies are 97% the same code, so they explore nothing new; prose alone reached 0.977 with the third notes |
| all | practice | Notes written about one robot help a fresh strong builder a lot on a clearly different robot, too; the ideas carry over, the numbers do not | one changed robot only, with the same joints, troubles and message layouts; walking height, speed setting and "ice has no effect" were wrong there |
| all | practice | Before trusting a noisy tier, list which readings are still perfect in it | never |
| all | inherited | Two ideas that each work can lose together | when the ideas touch different parts of the body and different moments |
| all | practice | With thin notes, patching the old body beats regrowing it, and it costs half the time | when the notes are rich: regrown bodies then reached 0.97, and patching with those notes was not tried |
| all | inherited | Judge on trials drawn after the body is sealed | when the world itself is wrong: fresh seeds repeat its mistakes |
| all | practice | A test bench has to reproduce the failure on the old body before its verdict on the new one means anything | when the failure can't be reproduced at all; then say so and call the fix unproven, as was done with the raised hand in kitchen 54 |
| all | practice | The same body on the same seed can score differently on another machine, so compare only runs from one machine | an exam is safe if one machine plays both bodies; resuming it on another machine mixes them |
| all | practice | With the same notes and budget, a body regrown from prose scores as well as one patched from the champion's code, and it leaves the old habits behind | when something essential and rare is missing from both notes and practice: three of four bodies with neither never learned to turn over when stuck, and lost 0.12 on payload |
| all | practice | A walk blocked twice at the same stance suggests the target was seen wrong, so drop it and search afresh instead of walking there again | seen in one trial, and the fix was not tried; a door still swinging also blocks a walk for a moment |
| all | practice | The same body on the same kitchen task and scene often changes between held and not held | easy tasks: StartCoffeeMachine was held in all 14 trials |
| all | practice | An exam of 60 trials can't tell a small steady gain from a small gain paid for by rare disasters | when disasters are common; at 5% of trials it wins the first exam 4.9% of the time |
| all | practice | A check of 6 to 24 paired trials that stops early catches a steady loss of 0.1 nearly always, and a rare disaster of the same mean only three times in four. | disasters rarer than about one trial in four are missed more often |
| all | inherited | Take numbers from receipts, not from summaries | when the receipt itself is written by the body being judged |
| all | inherited | A fresh body grown from prose notes can beat the patched one it came from | never compared with patching under equal budgets, so it may be the second attempt that helped: that is Q03 |
| all | practice | If the wire keeps the last value of a channel, a skill that stops sending it leaves it on | worlds that reset missing fields to zero; test which kind yours is by sending a value once and reading it 200 ticks later |
| all | practice | Compile the same source file into the search loop and into the body, and practice gains survive the move to the real kit | for parts the loop leaves out; here the reader of new telemetry formats, whose family scored lowest in the kit |
| all | refuted | A late look with 0.3 s camera delay is worse than none. | a shorter reach, where frames from 60% of the way can no longer arrive before the touch |
| all | practice | Good notes do not let a small model do what a strong one does without them | no small-model arm without notes or with code was run |
| all | inherited | Compare with the strongest simple rival, not with the weakest champion | when no rival exists yet: then say the gain is against a weak baseline |
| all | practice | A hidden test stays hidden only if whoever writes new briefs checks them against it. | hidden troubles are redrawn for every exam |
| all | practice | The first explanation of a rare failure is usually wrong, and only a test that could refute it settles the matter | failures that repeat on demand; there one trace is often enough |
| dishwasher | practice | Advice gives a fast start and can keep the search from a better way | seen after the fact on one stage; in the whole job the gap was gone, because the grip had changed |
| dishwasher | practice | When one side of the hand lands on a rim, back up and move toward that side | does harm with bowls (12 to 4 of 12 at 1 cm) and does not help when the hand is 3 cm too far in |
| dishwasher | practice | A failure in one stage may be the fault of the grip handed over by the stage before | no test changed only the grip |
| dishwasher | refuted | Moving the closing hand until thumb and fingers both touch makes takes safer | one version of the reflex, plates only, 24 trials |
| dishwasher | practice | A grip found with exact places can fail at an error of 1 cm | one grip, 2 cm below the top of a 12 cm glass |
| dishwasher | practice | Of two plates that stand close together, take the one on the thumb's side first | rack with 4 cm between plates and one hand shape; seen while looking for a fault, not in a planned test |
| dishwasher | practice | Carry a heavy plate hanging from the hand, not level | five trials, chosen because they failed |
| dishwasher | refuted | One sentence per stage beats the model's own advice on a job the model already understands | after 96 tries the whole job stood at 70 against 36, p = 0.045, not a question asked first |
| g1-floor | practice | The kitchen champion's get-up and walking networks run on the Menagerie G1 and a bare floor without any change | on slippery floors: 0.80, and most of the falls |
| g1-floor | refuted | Limiting how fast velocity commands may change makes command following worse | nowhere it was tried; the kitchen may still want it, since there the commands come from a planner |
| g1-floor | refuted | Adding an integral correction to the velocity command makes it worse | it helped the weak leg by 0.01, so a correction that switches off when feet slide might pay |
| g1-floor | practice | On a slippery floor most falls happen while getting up, and handing over to the walking network early, with the body's own speed as its first command, removes nearly all of them | without the speed carry-over: an early handover alone gave 19 falls against 10 on 20 trials |
| g1-floor | refuted | Lower hips, braking while slip rises, stepping toward the lean, or giving the body to the get-up network early make slippery walking worse | settings were tried once each, so a much gentler version is not excluded |
| g1-floor | practice | A reflex threshold must be read off the body's own signal on good floors, not taken from another implementation of the same idea | the two gains come from different seeds and the second gate also had a stronger reflex, so only part of the difference is the gate |
| g1-floor | refuted | Overdriving a new velocity command for a moment does not make the robot follow it faster | not tried on slippery floors, where it was switched off by design |
| g1-floor | practice | Running the gait clock up to 40 percent faster while loaded feet slide improves walking on slippery floors | on good floor, where it costs about 0.015 if always on |
| g1-floor | practice | Raising the motor gains the longer the robot is stuck on the floor frees it under a heavy load at little cost to normal get-ups | when it is applied from the start: 1.3 times stiffer gave 17 slippery falls against 1; the ramp itself gave 3 against 1 |
| g1-floor | practice | Holding the upper arms about 0.19 rad further out makes the G1 follow walking commands better | never tried on its own, only together with 61 other changes; in a kitchen, wider arms may touch counters |
| g1-floor | practice | Adding Q05's reflexes to the tuned walking network cuts falls but does not raise the score | under a heavy load it can stand up far too late, 12.5 s instead of 3.5 s on payload 920004 |
| g1-floor | practice | Tuning 62 numbers of the trained walking network on 4 CPU cores for 30 minutes beats the champion in every family | falls stay at 16 in 100 trials, because all of them happen while the get-up network is in charge |
| g1-floor | confirmed | Half an hour of search over 62 numbers on 4 CPU cores makes a GPU-trained walking network better at every family it was tested on | falls during the get-up stay, because another network is in charge there; not tried in a kitchen |
| g1-floor | confirmed | The controller regrown in Q10 wins on version 1 of the floor but fails when its senses arrive 8 ms late | the win holds only where sensing is instant, as in version 1; the delay test is small, but the gap is far larger than the spread |
| g1-floor | practice | Speed feedback that helps on dry floor causes falls on ice, so a body should remember that its feet have slid and switch to gentle speed changes | when the detector fires on dry floor (one body lost 0.04 on a plain trial that way), and a shove also makes the feet slide |
| g1-floor | practice | The track's fixed timetable (commands at 7 s and then every 3 s) can be exploited by a body that knows it | the gain was never measured on its own, and it would vanish with random change times |
| g1-floor | practice | Notes that turn a few failed settings into a general ban keep the next builders from the best ideas | on ice and under a payload the same notes helped: +0.017 (p 0.03) and +0.045 (p 0.09) |
| g1-floor | refuted | Q05's reflexes make the first champion fall less but don't raise its score | slippery trials with many falls before 7 s, where it still helps the fall count |
| g1-floor | practice | 60 practice trials are too few to choose between two good bodies, because one icy trial in ten or twenty decides | when bodies differ in every trial, as with the waist damper, 60 are plenty (standard error 0.003) |
| g1-floor | practice | A waist torque of 40 Nm per rad/s of turn-rate error, added while the walking network is in charge, improves command following in every family | during the handover from getting up, where it winds up the waist (8 falls in one practice trial); measured with a noise-free gyro only |
| g1-floor | practice | 100 trials are too few to compare falls, because they come in clumps on a few icy seeds | scores are fine on 100 trials, since they are paired and nearly every trial moves |
| g1-floor | practice | Hand over to the walking network 0.3 s after the body first stands, even if it is not calm yet | at 0.7 s nearly all of the gain is gone (16 falls to 14 in 500) |
| g1-floor | refuted | Foot slip does not tell ice from good floor while getting up, so it cannot switch the early handover on | while walking the same signal works (q05-patter-on-ice) |
| g1-floor | practice | After its last layer is tuned, rescaling the inputs of the walking network gains about as much again as a third of the first tuning | it was still climbing at the end, so the limit is not known |
| g1-floor | practice | Tuning 62 numbers of the get-up network on 4 CPU cores removes about three quarters of the falls while getting up | a second search from there, with a fall priced at 3 s instead of 1 s, gained nothing in 40 generations |
| g1-floor | refuted | Q06's tuned walking network does not make the kitchen body reach its stance sooner or hold more tasks | effects under about 2.7 s or 6 tasks in 24 could not be seen; the network is harmless, not harmful |
| g1-floor | practice | A faster gait clock on sliding feet adds about 0.02 on slippery floors, not clearly more than luck | the first figure, +0.032 on 16 trials, was against a weaker version of the same reflex, so the two gains are not the same thing |
| g1-floor | refuted | Slowing the commands down when loaded feet slide does not halve the falls, and it costs score | the brake was rebuilt from the card's text in Q05's sweep tool; the first version's code was not kept, so another gate may do better |
| g1-floor | practice | The same G1 body scores differently on another kind of processor | the walkers, which compile without -march=native, are identical everywhere tried (48 of 48) |
| g1-floor | practice | Slowing down when loaded feet slide halves the falls but does not raise the score | a trial where the robot lies helpless for most of the time scored 0.04 unbraked and 0.27 braked, so the mean hides rescues |
| g1-floor | practice | The G1's slippery family is too noisy for its own limit: 43 trials can't see a loss of 0.02. | about 200 slippery trials, which bring the error to 0.01 |
| g1-floor | practice | Swaying with planted feet earns up to 0.58 on a walking command, because the score looks at the pelvis' speed at each moment | against the champion, which gets 0.88 to 0.96 on the same runs, so no exam is in danger |
| g1-floor-v2 | practice | A fast loop survives late senses if the body measures the delay and counts its own torque that is still on the way | at gain 40 when the delay is misjudged by 6 ms (0.3 to 0.5 lost); at gain 12 a 10 ms error cost about 0.01; a delay that jitters is untested |
| g1-floor-v2 | practice | Fast damping on the measured turn rate rings as soon as the senses are 8 ms late | with instant senses, where the same loop is worth +0.025 |
| g1-floor-v2 | refuted | Predicting the network's inputs forward, learning the wobble along the stride, or an own controller for exact spots improves on simple following | small practice sets; a retrained network could use the prediction |
| g1-floor-v2 | practice | A walking network tuned without the loaded hands in its trials loses there | a separate set of 30 practice trials showed only -0.006 against the champion's walking with the same get-up |
| g1-floor-v2 | practice | Let walking take over 0.08 s after the body first stands | chosen on those same get-ups; 0.06 to 0.12 s is flat |
| g1-floor-v2 | practice | A sensing delay that wobbles by up to 6 ms around its mean costs nothing, even for a loop that counts its own torque in flight | a waist gain well above 14, or a wrong mean: at gain 40 a constant error of 6 ms cost 0.3 to 0.5 |
| g1-floor-v2 | refuted | Relaxing and starting again after 3 to 4 s helps a get-up that is stuck | a get-up network that gets stuck more often than this one |
| g1-floor-v2 | practice | A get-up network tuned with instant senses has to be tuned again with late, noisy ones | the track's score does not notice: +0.001 on 140 trials, because commands start at 6 s or later |
| g1-floor-v2 | practice | Input gains alone help little; the last layer's motor numbers on top bring most of the gain | searching both sets together from there brought nothing in 15 generations |
| g1-floor-v2 | practice | Searching 120 numbers of the walking network with the track's own delay, noise and all its families gives +0.020 at no extra run-time cost | falls are not shown to be fewer than the start body's (6 against 4 in 280) |
| g1-floor-v2 | practice | About 140 paired trials see a gain of 0.01 on the second G1 floor, unless one body has a rare failure | for bodies that fail in different places |
| g1-floor-v2 | practice | When something else holds the arms, writing the true arm targets into the walking network's memory of its last action keeps it walking well | the 0.094 includes the merge's other parts; only one arm pose was tested |
| hands | practice | Letting go is the expensive mistake, so ask for repeated proof before believing the object was dropped | when a real drop must be answered at once, such as an object rolling off the table |
| hands | practice | When a reach fails for no clear reason, look at the joint limits before touching any gain | when the score fixes every angle and there is no freedom to spend |
| hands | practice | Compare a late camera with where the hand was when the picture was taken, never with where it is now | when nothing moves, where it makes no difference |
| hands | practice | An eye that reads pictures will report a covered part with confidence, so let touch or finger lag overrule it for whatever is under a finger | when the hand can lose the object without the fingers noticing |
| hands | practice | A finished grasp measures the camera's bias, so grasp loosely by eye and place precisely by hand | when the object slips in the hand, or its shape is unknown |
| hands | confirmed | With perfect joint readings fingertip sensors added nothing, because a finger that stops short of its command already says contact | when joints read imperfectly and the press is light. With finger angles wandering by 0.01 rad the iPad body won 31 of 60 without touch and 60 of 60 with it. Four other bodies gained nothing from touch even then: two because of what they used the joints for, two because they hardly suffered Also when the skill is practised, not written: the Shadow Hand's turning reflexes gained 21 points on Block, 4 on Egg and 2 on BlockRotateXYZ from touch |
| hands | practice | Measure the arm's lag once and command ahead by lag times speed | near a joint limit or a folded arm, where the arm stops short for another reason; change the hand's slope there instead of pushing harder |
| hands | practice | The first look from far away is the worst one, so keep updating the grasp target while the hand approaches | when the hand covers the object on the way in, so that later looks are worse than earlier ones |
| hands | practice | Before trusting a camera, work out from your own joint readings whether your arm blocks its view, and lean on the last good look when it does | when the hidden thing really moves while nobody can see it |
| kitchen | practice | After a drawer has given way once and rolled shut, reaching again from the first aim and staying with it opens more drawers than trusting the eye's new sighting or moving to a neighbour. | a wrong drawer that gives way; it has to stand open with the task still running before it is left |
| kitchen | practice | If a drawer is open past 36 cm and the task still runs, the body pulled the wrong one, and the next nearest drawer to where it first stood is a good second guess. | kitchen 28, where the second guess was the drawer below the right one |
| kitchen | practice | On a drawer that rolls freely, feeling for the front with a 5 N push closes a drawer that was already part open, so repeated careful attempts undo each other's progress. | drawers with friction or a latch |
| kitchen | practice | A guard on the mean of an unbounded count lets a single accident decide an exam | when the accident never happens; 0 of 179 trials of champion-like bodies sank |
| kitchen | practice | A mind that gets the picture without the list of failed attempts keeps prescribing the motion that has already failed, but in these scenes it opens as many drawers as a mind with the list. | scenes where the picture alone shows the mistake |
| kitchen | practice | A judge that copies files from a folder the body can write to will copy whatever the body links there | tracks whose body has no writable folder outside its cage are not affected |
| kitchen | practice | On repeated drawer pulls, a rule written beforehand from watched failures opens more stuck scenes than a mind asked during the task. | failures the rule has no entry for, such as standing at the wrong cupboard; the mind recognised that from the picture in both trials. The rule was tuned on these same scenes and the mind was not, so the gap will shrink in new ones |
| kitchen | practice | With the eye's estimate moved 3 cm to the side on purpose, a finger that remembers where it touched in vain finds the button in the same attempt | very small buttons (10 mm high) more than 1 cm from the estimate need about ten touches, more than one attempt has |
| kitchen | practice | A spare motion that never wins is not free, because its way back can throw the robot | when a spare does win somewhere; keep it, and only offer it there |
| kitchen | practice | Beside a fridge, the cure found for the microwave's button (stand further left, bring the arm up folded) also opens its door | it does not stop the falls; one play with it fell nine times |
| kitchen | practice | A sweep must touch down behind the middle of an object, or the object squeezes out sideways | things against a wall, where no hand fits behind; for an open pot, go inside and drag by the wall |
| kitchen | practice | When a hand meets something more than 4 cm before a microwave's front should be there, that is a fingertip on the handle, not the front; believing it spoils the next aim | a front the eye really has 4 cm wrong would be probed twice |
| kitchen | practice | The microwave's start button is hit when the eye is within 1 cm sideways, and missed at 2 cm or more | high microwaves: at 1.51 m the reach tips the robot within 3 seconds, whatever the eye says |
| kitchen | practice | A cabinet door let go early swings shut, and past a tipping point it opens by itself | measured on two kitchens' doors only |
| kitchen | practice | Before testing perception, compare the body's camera and fingertip positions with the simulator's in the same posture. | never costs more than a minute |
| kitchen | practice | When a knob sits at about 0.74 m and the standing hook gets nothing, crouching 6 cm turns pulls of 0 to 1.5 cm into pulls of 2 to 7 cm. | knobs at .76 m and above, which work standing |
| kitchen | practice | Damping the hand against its wanted speed, not against zero, cuts its sway about the path | much more damping than this chatters; the other tasks were tuned with the old gains, so only skills marked steady use it |
| kitchen | practice | The cabinet task is lost in the pull, not in the eye: doors are let go too early and swing shut, or the second one snaps inward through its stop | kitchen 50, where the first look was once 5 cm short in depth, and its second try ended with the doors at 1.16 and 1.36 rad when 1.41 was needed |
| kitchen | practice | For a wall cabinet, set the pulling hand by the handle and close to it, not by a fixed height at the door's lower edge | doors with no gap below them (tall stacks), and an arm that catches on a tall neighbour |
| kitchen | practice | The eye's direction to a microwave button is right to about 1 cm; its distance is wrong, and seen from an angle a wrong distance comes out as a sideways error | buttons within 20 px of the picture's edge; there the net swaps start and stop (kitchen 16, seven pictures in a row) |
| kitchen | practice | A hook that rests on a round drawer knob carries 8 to 11 N downward, and that load falls to about zero at the moment the knob slips out, so the hand's own force tells the body how far the drawer came to within about 1 cm. | a pinch grip and a tap lever, whose load does not vanish on failure; pulls that never took any load read as 0 |
| kitchen | practice | Once a drawer stands 10 cm or more out, hooking the fingers over the top edge of its front opens it fully, where taking the small knob a second time does not. | less than 10 cm of gap, where the hand does not fit; a worktop overhang close above the front |
| kitchen | practice | Closing a drawer needs no skill; a body that kicks blindly does it in 4 of 9 tries | a body that lies still never closes one, unless the scene starts with it shut |
| kitchen | practice | A task can be done before the robot moves, so a scene that starts solved must be void | tasks that become true a moment later by themselves; the check only looks at the first tenth of a second |
| kitchen | practice | In kitchen 13 the "ghost button" 64 cm to the side was the body's own first guess; the real button was seen and refused for being 1.5 cm too low | not seen to break; a second oven in the room would test it |
| kitchen | practice | Above about 1.4 m the finger ends 2 cm low unless the knees straighten and the weight moves forward before the reach | not tried above 1.54 m |
| kitchen | practice | Three repairs of one body, made apart, join in minutes when each keeps to its own skills and its own state; what costs time is checking and the last repair still moving | two repairs of the same skill do not add up; two threads both wrote a grip over the drawer's edge, and one had to be chosen |
| kitchen | practice | Looking again from 60% of the way raises the kitchen champion's score. | not shown either way; the stroke starts 8.5 cm behind the object, so aim errors of 15 mm rarely matter |
| kitchen | practice | A door with a low round knob ends only 12 cm below it, so a limit set on bar handles (19 cm, give or take 6.5) turns it away | when something else really stands that close under the handle; below the expected edge the limit is still 6.5 cm |
| kitchen | practice | Remember which door of a pair a hand has pushed wide, and work on the other one with single-door motions | if the door swings back by itself; then the memory is cleared after both are marked and it starts over |
| kitchen | practice | A rule that gives up when the hand strays must measure only along the direction the hand was sent | when the hand hits something beside its path; the slack that lets a door push the hand aside also lets a pan do it |
| kitchen | refuted | When the hook slips off a round drawer knob without a neck, a pinch grip opens the drawer. | bar handles and knobs with a neck |
| kitchen | refuted | Pinching or hooking the handle opens these doors better than the edge does | round knobs and bars that stand far off the door were not tried |
| kitchen | refuted | Pressing harder under the door keeps the finger on it longer | not tried with a rubber or wider fingertip |
| kitchen | practice | Pulling the door to 24 degrees before letting go, not 19, gives the hand time to get behind wide doors | on doors where the finger slides off the front before it gets there (kitchens 22 and 52, at 9 to 16 degrees); pulling nearer the handle is the lead for those |
| kitchen | practice | A wall cabinet door opens by friction on its free lower edge: press up with about 15 N and pull half as hard | when something closes the gap under the door (a built-in microwave in kitchen 28, a coffee machine 7 cm below in kitchen 56) |
| kitchen | practice | Repairs that win nearly every scene they were built on can add no held task in fresh kitchens; there they show up as time | one play per pair; a gain of a few tasks in 48 would not be seen |
| kitchen | practice | The same kitchen trial played twice ends the same way 19 times out of 20, but the seconds can differ by a factor of five | a body with any change in it: one early difference gives another run, so two bodies differ by more luck than two copies do |
| kitchen | practice | A late look only helps a reach if the eye also sees the robot's own fingertip. | with body errors a fifth of the usual size, where the hand-blind late look did as well as the seeing one (47 against 49 of 60) |
| kitchen | practice | Giving each attempt an outcome the body can feel solves more stuck scenes than any way of choosing the next approach adds on top. | scenes where the first motion never moves anything: there the sense alone repeats the same failure up to 13 times in 150 s |
| kitchen | refuted | A grasp that clearly wins in a simplified kitchen also wins in the real RoboCasa kitchens | not shown to be worse either; in 24 free kitchens its first try missed in 18 |
| kitchen | refuted | Pulling more slowly, pressing 2 cm further down or tilting the hand by 0.3 rad makes the hook hold a small round knob better. | not tried together with crouching |
| kitchen | practice | Some of the falls at the cabinet are not lost balance: the contact force jumps from under 200 N to over 100,000 N within four ticks and the robot is thrown a metre | the cause is open. Two spikes came with no listed contact at all, two while a hand was squeezed against something, so better balance would not have saved these |
| kitchen | practice | With perfect sight and a perfectly known body, the champion's arm servo still misses a 15 mm touch at least one time in six. | slower reaches, where the servo has time to settle |
| kitchen | practice | A door let go below about 25 degrees swings shut again, so the hook must follow the pull within half a second | on doors that stay where they are left; there the slow hook works too |
| kitchen | practice | Two rules stop the robot from working on the next cabinet: a lone handle over 37 cm off its start line is not its own, and a partner handle beats the start position | a single door whose handle really sits further off than that is only looked for in the second search |
| kitchen | practice | Once one door of a pair stands open, the other opens from the inside, without its handle or edge | in whole visits it missed 8 of 8, so it is not in the candidate: the reach is at the arm's limit and the hand sags onto the cabinet floor |
| kitchen | practice | In kitchen 40 the robot tips at the microwave because its right arm is caught by the fridge beside it, not because the button is high | the finger still needs about 2 cm between the button and the neighbour's side |
| kitchen | practice | A repair scored on the scenes it was tuned on does much better there than on new scenes with the same handle. | a repair of a cause that is the same everywhere |
| kitchen | practice | On a drawer, a motion that failed twice without moving anything will not work on a later try, while one that moved the drawer a little usually works when repeated unchanged. | other kinds of handle; what counts as empty needs a hand that feels when the knob slips |
| kitchen | practice | Two similar parts seen from different places can fuse into one that isn't there | parts that stand alone |
| kitchen | practice | A flat hand can push with only about 21 N at the fingertip, because one wrist motor carries it all | pushes that need sideways force: above 18 N the soles pivot on the floor, and at 25 to 30 N the robot falls |
| lowrack | refuted | Telling the robot to come in from the side fixes the rolling rack | a hand-tuned motion does work (16 of 30), and starting from it averaged 24 |
| lowrack | practice | Showing only the arm does not get the legs out of a bad posture | one of five reached 46 of 100, still with straight knees |
| lowrack | practice | Partial credit for the closest approach rewards swinging past the target instead of holding it | matters less once a search starts near a pose that can hold |
| lowrack | practice | A search over hand positions, solved by the whole body, can follow a spoken sentence that a search over joint angles could not | on the easier rack the untaught search also ends at 86; the joint-angle body was not run again side by side |
| lowrack | practice | The G1 can reach a low rack with locked knees and a 90-degree bend, without tipping over | needs the ankle balance reflex; a plain PD stand falls within a second even upright |
| lowrack | practice | One sentence naming a hidden body limit beats the model's own advice | the pooled test over rack and handle did not pass (+11.5, p = 0.072) |
| lowrack | practice | A model that reads its own logs can find a hidden rule by itself | told against logs was not called: +10.5, p = 0.036 where 0.025 was needed |
| lowrack | refuted | A lesson card with the taught motion beats the sentence alone when the rack has moved | a head start at 240 episodes is possible, but was not the question asked first |
| lowrack | practice | Turning leg advice into a start, limits and rewards gets a key-pose search out of the locked-knee bend | the advice need not come from a teacher; a model given only the task did as well (36) |
| method | practice | A false sentence is worse than silence | 43 against 0 successes gives p = 0.077, so this is a lead and not a call |
| method | practice | A push of the same size without meaning does not replace the sentence | no difference on the rack, where the sentence itself did not help |
| method | refuted | Two more corrections make a taught robot better | the tip that hurt was ours; other corrections may help |
| method | practice | Test a tip on 48 paired tries and look at the score, not only at falls | four robots per tip; the falls rule may do more where the robot falls often |
| robo12 | practice | A reader that pairs every quantity with some number fills a missing sense with a wrong one | when the remaining numbers and the missing quantities are easy to tell apart, for example when the names are kept |
| robo12 | practice | When telemetry is unknown from the first message, a mind can't repair it for other vendors from logs of a limp robot | untested: with a log of small test moves, or with a description of the vendor's format |
| robo12 | practice | For quaternions and silent units, a rule that searches layouts and units matches the minds on sealed forms at no tokens | where a sense is missing (-0.09 to -0.40) or names mean nothing from the start; the rule's author knew the families and had the simulator, and it lost 0.129 on imu_bias through one trial of four |
| robo12 | practice | An offset in one joint encoder is repaired completely in minutes when the body already removes another sensor's offset in a file of its own. | the offset is below the detector's jump size, or grows slowly |
| robo12 | practice | A walker that carries a model of its masses and torques is easier to repair than an evolved rhythm of the same score. | the rhythm's repairer finds the right trick (bald foot: 0.93, better than any planner) |
| robo12 | practice | Fast gaits can be found from nothing in 8 minutes on one core | under payload (0.45 against 0.71) and with a weak knee (0.38 against 0.67), because no fault was in the search |
| robo12 | practice | Measuring the delay gains the planning walker nothing inside the range it was built for, and a lot outside it | a body whose gait was tuned against a fixed guess can fall apart at no delay (0.58 to 0.16), so there the measurement may matter inside the range too |
| robo12 | practice | One 2 ms Runge-Kutta step per tick is good enough to search with, and an Euler step is not | always rescore finalists in the exact physics; falls under payload were rarer in the cheap one |
| robo12 | practice | Walking straight for a second after circling a waypoint doesn't cure circling | a walker that circles without having fallen, seen once in 120 trials in Q12, may still be helped |
| robo12 | practice | After a slip or a fall a fast walker can circle one waypoint for more than ten seconds; slowing down only once a waypoint takes too long repairs that at no cost | the limit of 2.5 s fits waypoints 3 to 6 m apart at 2.5 m/s; it was found on four trials of the standard practice set |
| robo12 | practice | A builder who has met only one of the two new telemetry layouts ships a body that fails on the other | a body that matches unknown fields by name and by closeness to the last known state read both |
| robo12 | practice | Eight trials per family can show a family loss of 0.1 that isn't there | in families where nobody falls, such as payload for the plain walker: there 8 trials agree to three digits |
| robo12 | practice | Two cheap signals give a walker the slope under it to about a degree: the lie of a loaded flat sole, and the height between two footprints | footprint heights taken at touchdown are useless (error 2.4 degrees), because the sole isn't flat yet; a tilted sensor biases the sole's lie until it is corrected |
| robo12 | practice | With a weak knee, whether the walker survives standing up depends on which leg carries the first step | under a payload or a tilt bias the first leg makes no difference |
| robo12 | practice | On slopes up to 8 degrees, putting the foot down at the right height is what pays; tilting the sole or the friction limits with the ground doesn't | tested at 2.3 m/s with friction mostly near 1; on steeper or icier slopes the friction limits may start to matter |
| robo12 | refuted | The fourth repair in a row on one body costs more than the first. | with other authors in between, or after many more patches |
| robo12 | practice | Letting every gait number depend on the measured delay is no better than one set of gait numbers | the search had twice as many numbers and the same number of trials, so it may only be unfinished |
| robo12 | practice | The reference gait can reach 2 m/s without a new form, if its gait and steering numbers are evolved together on whole trials | with 5 ms of motor lag it scores 0.48 (the old gait 0.26), and with 10 ms 0.05 |
| robo12 | practice | Under robo12-v3 the score alone still pays for tapping and sliding, and only the guards on sliding and effort stop it | guards compare with the reigning champion, so ten promotions could add ten times the limit |
| robo12 | practice | A sudden false tilt can be removed by comparing the tilt sensor with the integrated gyro | when the bias creeps in slowly, begins while the robot is down, or the gyro is biased too |
| robo12 | practice | Lowering only the floor's friction changes nothing in MuJoCo, so the ice of versions 1 to 3 was ordinary floor | a floor geom with a higher priority than the feet decides alone; then lowering it is enough |
| robo12 | practice | A repair that waits for a sure detection leaves the trials of other cases identical to the last digit. | a fault that only sometimes looks like yours; six identical trials can still hide a disaster in one of five |
| robo12 | practice | A walker can measure its own total delay to 0.4 ms within one second, from how a lifted foot answers its ankle motors | readings taken while the ankle leans on its stop must be left out, or the fit explains 20% of the motion instead of 99%. The ankle alone is not enough on every gait: on the planner it heard 4 to 5 ms too little until the swinging shank was counted (full row of the mass matrix), then 0.4 ms off on 120 trials |
| robo12 | practice | A predictor needs the measured delay to be safe where the delay is smaller than it guesses | beyond 16 ms in total nothing walks: at 10 + 10 ms every body scored under 0.1 |
| robo12 | confirmed | Repaired senses and tighter, slower turns add up: merged they gain as much as both did alone, and a little more | senses matter in two families only, new_firmware and imu_bias; in the other four the whole gain is turning |
| robo12 | practice | One wake mends the telemetry form that caused it, and sealed forms of quaternions, units or one missing sense often but not always | for telemetry unknown from the first message, and for senses missing inside a renamed format |
| robo12 | practice | A model-based walker built from the interface alone reaches 1.6 m/s with few falls in 60 trials | payload: 6 falls in 12 trials, most after 25 s |
| robo12 | practice | A new fault detector must be tested on every fault that already has one, because they answer to each other's symptoms. | the detectors use separate evidence, as a joint encoder and a gyro do |
| robo12 | refuted | One trial of an earlier case is enough to see that a patch did not break it. | the harm shows in every trial |
| robo12 | practice | At 2 m/s the walker's worst trials are endless circles around a waypoint, not falls | no cure was tried in this round |
| robo12 | practice | A phase-driven gait with short quick steps walks at 1.6 to 1.9 m/s without any model of the robot | launching or turning hard in the first 1.5 s after standing up |
| robo12 | practice | With slow motors and late senses a walker that plans with a model of its mass beats a rhythm with tuned gains, before and after tuning | the rhythm was ahead on version 3, without delays (0.962 against 0.940), and the planner needs its mass matrix and a solver (under 1 ms a tick) |
| robo12 | practice | The numbers of a walker that plans, chosen by hand from notes, leave a fifth of the score on the table; an evolution strategy over whole trials finds it | most of the gain is pace (2.0 to 2.5 m/s of progress), so on a track that pays less for pace the gain is smaller; the weak knee gained least (0.72 to 0.82) |
| robo12 | practice | Moving the seen state forward through the commands already under way lets an untouched gait walk with 4 to 16 ms of delay | without measuring the delay it falls apart where the guess is wrong: with no delay at all 0.22 instead of 0.77 |
| robo12 | practice | Price a guard against the reigning body's own value plus the allowed rise, not only against the ceiling | only tested for sliding, starting from an already fast gait |
| robo12 | practice | A search that only climbs the score drifts into sliding feet, and a price on sliding brings the same speed without it | the two runs also differ in length and trial count, so not all of the difference is the price |
| robo12 | practice | For searching, a sole tested against a height field at 12 points replaces the engine's contact solver and is about six times faster, with the same scores | single trials differ a lot, only means agree; other body parts pass through the ground |
| robo12 | practice | Renamed, nested, reordered and rescaled telemetry can be read by a rule that never looks at a name | when a field is missing (12 of 12 fell), angles come as a quaternion (6 of 12), or units change under the same names |
| robo12 | practice | Four plausible fixes made walking worse | each was tried on one gait only |
| robo12 | practice | A planner that lets go of the ground early, so that both feet fly for part of a step, runs faster than its walk can, with less effort | above about 3.5 m/s asked, the hips saturate again and the foot lands 0.2 m short; the first run fell when asked for 3 m/s until its numbers were searched |
| robo12 | practice | Telling the steered walker it is 0.3 m/s faster removes most falls and also raises the score | not tested on the other three families |
| robo12 | practice | Removing a sudden false tilt with the gyro is worth more than first measured | as in gyro-finds-tilt-bias: slow bias, bias that begins while down, a biased gyro; none of these was tested |
| robo12 | practice | After an unknown telemetry format the reference walker is limp to the end of the trial, every time | with any reader for the new format |
| robo12 | practice | Searching the gait numbers again with the delays in the search finds a slow walker, not a fast one that copes | one search of 12,800 short trials from one starting point; a longer one, or one that starts from a slower gait, may do better |
| robo12 | practice | The ice family of robo12, versions 1 to 3, changes nothing: no walker has ever met a slippery floor | in g1-floor, where the friction of all geoms is lowered; there slippery really is slippery |
| robo12 | practice | Under robo12-v5 no body found on the score without walking comes near the champion. | longer searches on the rough ground itself; these had 8 minutes each on level ground |
| robo12 | practice | A walker that only knows one direction can be steered by rotating the frame it sees | turning faster than 0.5 rad/s at 1.6 m/s: more falls. Slower than 0.3: it misses waypoints |
| robo12 | practice | A new gait is found faster on level ground without troubles than on the full test, and carries over to hills | one run of each, from related starts; without the cut the level gait scored 0.729 with twice the falls |
| robo12 | practice | A trouble that reaches the robot can still be no trouble, so size it with two different walkers before it enters a test | a trouble that costs one kind of walker nothing can still be useful, if it costs another kind a lot |
| robo12 | refuted | On robo12-v2 a body that skates on fast, sliding taps beats every walker | under robo12-v3, where progress made while sliding faster than 0.8 m/s doesn't count: the skater drops to 0.01 on an ice trial |
| robo12 | practice | A search on robo12-v2 finds skating, not walking | when progress on sliding feet doesn't count, which robo12-v3 is meant to ensure |
| robo12 | practice | A reflex that slows down on ice pays on very slippery ice and costs score on mild ice | 18 s trials, 40 or fewer per number; the search kept the detector but removed the slowing (pace 1.1 of normal on ice) and kept a lower trusted friction (0.31 instead of 0.49) |
| robo12 | practice | On uneven ground slope is what costs the tuned planner most, not bumps and not delay | all of these vary together in the trials, so the split is not a controlled test; the rhythm walker loses most to delay (0.41 to 0.19) |
| robo12 | practice | Slowing further while the waypoint is more than 0.5 rad off to the side cuts the falls left in turns without costing progress | it does nothing for falls caused by a biased tilt sensor |
| robo12 | practice | Giving the walker's motors a lag of 5 ms hurts the champion more than the skaters | at 20 ms, where nothing found so far stays up |
| robo12 | practice | Making the steered walker believe it is 0.3 m/s faster than it is slows it down and removes most falls at the same score | correcting in proportion to speed above 1.3 m/s, at gain 1.0, makes it fall all the time (76 falls), because it fights the gait's own rhythm |
| robo12 | practice | Walking 0.2 to 0.3 m/s slower lets the steered walker turn at 0.8 rad/s without extra falls, and that ends the circling | at full speed or with no more than 0.1 m/s of slowing, falls rise again (0.67 per trial against 0.12, 24 trials without sensor faults); at 1.2 rad/s payload falls return |
| robo12 | refuted | Cutting a 287-line walker into ten small files with contracts makes it easier for a fresh agent to repair. | untested on bodies too long to read in one go |
| robo12 | practice | Clean walking at 1.6 m/s scores 0.87 and at 1.9 m/s 0.93, but one fall costs the fast body 0.20 and the careful one 0.06 | a body that recovers its pace and its route quickly after a fall loses less |
| robo12 | practice | Sixty trials are enough if none is wasted on crashes, repeats or lucky seeds | never seen to fail |
| robo12 | refuted | The stance foot and leg angles are too poor a level to find a pitch bias in this gait | roll is usable (sd 0.01), and standing still was not tried |
| robo12 | practice | The first speed limit of a new walker is the standing foot twisting on the floor, not leg strength | 0.12 was right for one gait and 0.085 too tight for it, so read the foot's yaw in the log before changing it |
| robo12 | confirmed | The first robo12 score pays a body for standing still | under the replacement score, uptime times progress, standing earns nothing |
| robo12 | refuted | A body that only stands still beats the reference walker under the first robo12 score | under robo12-v2, where score is time upright times progress and a statue earns 0 |
| robo12 | refuted | Steering at full speed follows the route much better but falls more | practice did not warn of it: on 12 practice trials falls had gone down by 0.17 |
| robo12 | practice | Steering is worth more than any other change to the champion's gait, and missed waypoints cost more than slow corners | a waypoint inside the turning circle: aiming at it makes the robot orbit it for good |
| robo12 | practice | When senses change in mid-stride, an imperfect reading now beats a perfect one 30 ms later | when the first reading invents a jump; doubt a number only in the ticks after it was newly paired |
| robo12 | practice | The telemetry changes its layout once, mid-trial, and two new layouts cover everything seen | a fourth layout turns up: none was seen in 120 practice trials |
| robo12 | practice | A jump in reported tilt that the gyros did not feel is sensor error and can be removed within 0.1 s | a foot that is not flat (heel up, on its edge) reads as an offset |
| robo12 | practice | When the walking frame turns, its turning rate must be taken off the gyro reading, or the gait brakes the turn it was asked for | untested alone at 0.5 rad/s, where the error is smaller |
| robo12 | practice | An unknown telemetry format makes the reference walker go limp for the rest of the trial | never: it has no reader for formats 2 and 3 |
| robo12 | practice | The right walking height follows from leg lengths and the ankle's stop: the lowest pelvis height at which the flat-footed shin leans 3 to 5 degrees less than the ankle allows | bodies that lift the heel early walk lower; never used to design a body for a third robot |
| robo12 | practice | A knee that gives too little can be found and compensated within a few steps | the knee cannot give more than its limit: above 1.2 m/s the boosted knee saturates |
| robo12 | refuted | Turning less when the body lags, a speed governor, and new gait settings all failed to improve the steered walker | the gait search was one generation of 28 settings and was stopped, so a longer one may still find something |
| robo12 | practice | Each family is one change that can be recognised from the state | sizes at the edge of the range; they were estimated, not told |
| robo12 | practice | A model-based walker can hold 2 m/s in all six families if it controls the height of its centre of mass and keeps the pelvis near 0.80 m | weak_knee is its weakest family (0.88 on robo12-v3), then shove (0.91) |
| robo12-v3 | practice | The whole-body walker holds 2.2 m/s with three small changes: a cap on how fast the pelvis rises, feet that pass 0.20 m apart, and a pace that eases off once 80 m is safe | a push from behind at full speed; a speed setting of 2.55 with faster turns fell six times in eight trials |
