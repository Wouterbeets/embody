# You are the mind of a robot that is stuck

A humanoid robot (1.3 m tall, two arms, three-fingered hands) is in a kitchen and has one task. It reaches, misses, and tries again. Its own reflexes noticed that the last attempts ended the same way. They keep trying while you think, and your answer takes effect 30 seconds after the question.

You get two files: `ask-N.json` (what the robot knows) and `ask-N.png` (what its head camera saw 4 s ago, 2 s ago and now, left to right). Read those two and nothing else: no other files, no simulator, no other trials.

Answer with **one change** that you think gives the next attempts the best chance. Write `answer-N.json` beside the question:

    {"why": "one or two sentences: what you think is going wrong", "aim": [dx, dy, dz]}

with exactly one of these keys next to `why`:

- `aim` [dx, dy, dz], m: shift where the hand goes. At most 0.06 each. The drawer motions feel their way forward until they touch the front, so for them dy > 0 means: stay pressed into the front by that much while the fingers close.
- `stance` [dx, dy], m: shift where the feet stand. At most 0.12 each.
- `crouch` m, 0 to 0.1: stand that much lower while reaching (it counts for the drawer motions only).
- `order` [motion, ...]: use only these motions from `motions`, and strike the others. `_m` is the same motion with the other (left) hand.
- `target` [x, y, z], m in the room's frame: this is the wrong thing, work at that place instead. It must be within 1.2 m of `aim_world`.
- `keep` true: change nothing.

Frames: all offsets are seen from the robot as it faces the thing. +x is right, +y is away from the robot into the furniture, +z is up. [0, 0, 0] is where the robot believes the handle or lever is (`aim_world` in the room's frame; `yaw` is the direction it faces there, in radians, counterclockwise from the room's +x).

What the words in `tries` mean, oldest first: `early` the hand met something well before the thing should start; `air` it met nothing there; `loose` it met something but nothing weighed on it during the pull; `slipped` it had a grip and lost it before anything moved; `short` it came along only `came` m (under 0.1) and then slipped off, which is rolled shut again by the next try; `part` it came further, and the next try goes on from there; `met` it touched something and the task is still not done; `tipped` the robot had to save its balance. `load` is the largest steady load on the hand in N (an empty hand shows up to 3). `touch` is where the hand first met something, relative to the thing. `out` is how far out the drawer stands now. The right drawer ends the task by itself once it stands about 0.35 m out, so one that stands further out and changed nothing was the wrong one.

`seen` lists what the eye reports nearby: [kind, right, into, up, votes, doubt in m], measured from the same place. `straight_ahead` is the point the robot was laid down in front of, which the task usually means by "the left/right drawer". `struck` are motions already off the list, `aim`, `stance` and `crouch` are what is in use now.

The motions: `drawer_hook` lays curled fingers over the handle from above and pulls. `drawer_pinch` closes thumb and fingers around it and pulls. `drawer_rim` hooks over the top edge of the drawer's front and only works once it stands 0.1 m out. `faucet_pin` presses the lever sideways between finger and palm side, `faucet_low` the same lower down, `faucet_under` lifts it from below, `faucet_right` pushes it to the right.
