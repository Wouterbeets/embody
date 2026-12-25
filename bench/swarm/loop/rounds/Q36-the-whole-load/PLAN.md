# Q36 plan: the whole load, seen with doubt

**Question.** Can the robot empty a full rack of six things, plates, bowls and cups, when every place it is told is up to 2 cm wrong?

**The world** (`load.py`). Q28's kitchen with a wider rack. On each side: a plate or a bowl on the outside, a plate 4 to 5 cm further in, a glass ("cup" in the code) near the middle, upside down. Plates are 20 to 28 cm across and weigh 0.3 to 1.2 kg,
heavier when larger; bowls 14 to 17 cm, 0.25 to 0.6 kg; glasses 5 to 6 cm across and 12 cm tall, 0.15 to 0.35 kg (9 cm tall at first: the fingertips met the rack before the thumb was below the top, so this hand could not take them). Friction 0.6 to 1.0. Only friction holds a thing. The left hand takes the left side and the right hand the right.
`wrong(seed, cm)` gives every place a fixed error the body isn't told: rack (ahead, height), counter (edge, height) and each thing (ahead, sideways) by itself, uniform within `cm` either way. Kind and size are told, weight is not.

**Success.** A thing counts when it stands still on the counter on its base (a cup upside down, a plate flat), with no hand on it. A load is good when five of six arrive and the robot has not fallen. Broken = it ends anywhere but on the counter, in the rack or in the hand.
Target: 8 of 10 loads good with 2 cm of doubt. Final exam: 40 loads, seeds 9700000 to 9700039, which nothing else uses, played once with the final skill, and once more with its senses switched off.

**Steps.**
1. `doubt.py`: Q28's one-plate skill with wrong places (done first, see `doubt.txt`).
2. Motions by hand, then searched one at a time (`search.py`), each from the state the motion before really leaves. A fifth of the tries come from far away in the first part of a search.
3. Small reflexes on touch and joint torque, each with an off switch, kept only if it helps on paired practice trials with 2 cm of doubt.
4. The whole load.
5. Teaching: the motion that the model's own advice gets wrong most often, raced with advice, one sentence and silence, eight searches each. Its rule is written before that race starts, in `RACE.md`.

**What would make me drop it.** If heavy plates can't be held by one hand at all in these physics (no grip found in several searches), the weight limit is reported as the finding and the load is scored with what can be held.
