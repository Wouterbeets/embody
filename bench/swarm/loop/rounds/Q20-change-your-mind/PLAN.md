# Q20 plan: notice that it isn't working

Written before any trial of this round was scored.

**What stands in the way.** In the held-out visits the body changed the motion after a miss and never the target: Kitchen 12 pulled the neighbour of the right drawer 58 times,
Kitchen 42 missed a small round knob 58 times. Every miss looks the same to it: "failed". It has no word for "touched nothing", "pulled, nothing came" or "something came, and it was the wrong one".

**First, an outcome for every attempt**, from what the body can sense (hand position, joint loads, its own eye, the task's success flag):
air (met nothing), slipped (met it, the hand came back alone), wrong one (something came along and the task still isn't done), short (moved, not far enough), tipped, blocked.

**Then three ways to use it**, against the unchanged champion:
1. *Rule.* Two attempts with the same outcome strike that motion, or that target if the outcome speaks against the target, until something changes.
2. *Mind.* After two such attempts a language model gets the attempt list, the readings and a picture, and answers with one change to aim, hand, stance or order. The body keeps trying meanwhile. The same calls are repeated without the attempt list.
3. *Skip.* Leave the task, do the next, come back. In this world a new task is a new scene and the runner only moves on after a hold, so skipping is worked out from single-task trials and not played as one visit.

**Scenes.** Q13's practice pool only; its exam pool and the ten held-out kitchens are never loaded. `OpenDrawer` and `TurnOnSinkFaucet`; the cabinet belongs to Q18.
A scene counts as stuck when the champion does not hold it within 150 simulated seconds. The stuck set is fixed by champion trials before any other arm runs.
If fewer than 10 turn up, failures are made by shifting the aim by a few centimetres, and reported apart.

**What would make me drop an arm.** No more stuck scenes held than the champion's own repeats, or a scene lost that the champion holds.

**Luck.** The same scene can take 18 or 482 seconds, so a scene picked because the champion failed once will sometimes be held by the same champion the next time. The champion is therefore repeated like every arm, and gains are counted against those repeats, not against the first failure.

**Too soon.** Every motion given up is replayed later where it can be, to count those that would have worked on another try.
