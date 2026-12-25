# bimanual_hanoi: 150 of 150 in all four sensor setups, told where the discs are

The last two moves of a three-disc tower: the right hand carries the medium disc from the middle post to the right one,
then the left hand carries the small disc over from the left post. A disc has to clear an 18 cm post both times.
`body.py` was committed frozen, then run once on the 3 x 50 confirmation seeds.

| success % (150 episodes each) | no touch | touch |
|---|---:|---:|
| exact object poses | 100 | 100 |
| camera-like poses (15 Hz, 66 ms late, 3 mm / 2 deg bias, jitter) | 100 | 100 |

No errors, no missed bets. The median win takes 13 s of the 30 s allowed. The best published score is 99.3 (PyRUA-Dex); the best policy trained on demonstrations gets 24.7 (DP-T).
**This is not a like-for-like win.** The published policies work from camera images. This body is handed object poses.
The four columns share seeds, so they are not 600 independent scenes; 150 of 150 puts the true rate above about 97.5% (95% confidence).
The benchmark varies little here: the board moves up to 5 cm towards the robot and up to 5 cm in height, never sideways, and never turns.

**The camera tier flatters this body.** It knows how the board is laid out and that the discs start centred on their posts. Averaging the four
objects before the first touch therefore cancels most of the tracker's constant bias. Without that knowledge it wins 21 of 24.

## How it holds a disc

Index and middle finger on one side, thumb on the other, hand tilted 45 degrees so the post runs up past the edge of the palm.
A hand pointing straight down cannot do it: the Allegro thumb reaches only 2 cm past the palm and the post is in the way.
The finger angles come from solving that geometry offline from the hand's own link sizes, mirrored for the left hand.

## What each part was worth

24 practice seeds, camera tier, no touch. One part removed or one difficulty added at a time.

| body | won | note |
|---|---:|---|
| final | 24 | |
| no correction for how the disc sits in the hand | 11 | carries on, but never gets the disc over the post |
| no use of the known starting layout | 21 | 21 with touch as well |
| arm commands do not lead by the arm's lag | 24 | 1140 steps instead of 672, of 1500 |
| left hand does not turn over post A | 24 | worth nothing once commands led the lag |
| earlier grip, thumb lower than the fingers | 24 | but 37 of 40 against 48 of 48 when disc weight varies 25% (different practice seeds) |
| camera bias and jitter x 2 / x 3 | 24 / 24 | x 3 with touch: 24 |
| **`covered`: a disc near the hand cannot be seen** | **0** | 0 with touch as well |

**Touch was worth nothing here.** Finger lag says the same thing: a finger that stops short of its target is pressing on something.

## What remains

- **It cannot work with the disc hidden by its own hand.** With `covered`, the disc seems to stay on its post while the hand rises, so the body decides
  it has dropped it and lets go. `history/06-trust-the-grip.py` and the later `body_pixels.py` fix this by trusting the grip while the disc is out of sight (practice seeds only). The real cameras did not need it: [PIXELS.md](PIXELS.md).
- A disc that lands flat on the board ends the episode, so there is no recovery from a real drop.
- The second ways of doing each stage (harder pinch, circling down onto the post) were almost never called on.

## Development

`history/01` right hand only. `02` first full solves: aim once before closing, because following a disc you are pushing drags it into the post.
`03` hover straight above the post: 7 of 8. `04` steer the grip point instead of the flange, lead the lag: 37 of 40, camera tier with varied weights.
`05` fingers and thumb press at the same height, and one bad frame no longer opens the hand: 48 of 48, same setting. That is the frozen body.

## For another hand

1. Solve the grasp on paper first, with the obstacle and the open pose in it. The first body then worked on its first run.
2. Lead commands by 0.4 s of travel for position and 0.55 s for rotation. This nearly halved the episode.
3. Fix the aim before closing. Chasing the object while pushing it never settles.
4. Fingers and thumb must press at the same height, or the object tilts until they do.
5. Learn where the object sits in the hand after closing, and place the object, not the hand.
6. If the arm stalls with no contact and no joint limit, it is near a singularity. Turn about whatever axis the task leaves free.

`clip.mp4` is the first confirmation seed, camera tier, no touch.
