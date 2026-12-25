# Journal (learner A)
Tools I wrote: tools/replay.py (feeds the logged states to a body offline and prints its inner view), tools/sheet.py (camera contact sheets).

## Wake 1, scene 01 (t=60)
Saw: red cabinet, column of drawers with small round KNOBS (about 3 cm), target the top one. Four attempts:
- 4.97-15.2 drawer_hook: the hooked fingers were stopped at tool z .083 above the anchor, resting on the knob (10 N down); the pull (from 9.8 s) brought the drawer ~13 cm out, then at about 11 s (hand y -.19) the fingers slipped off. Pictures from 11 s on show the drawer ajar; it did not count as success.
- 18.2-31.5 drawer_pinch: body still aimed at the old, shut position (new sighting had doubt .06 > .045, so refused), probe pushed the drawer SHUT again (pictures 20.1 vs 22.1), fingers closed fully (-.55/-.6/.6/.7 = clamp shape): empty. The knob goes through the 3-4 cm gap between the two fingers.
- 35.5-46.8 drawer_hook_m: slipped off at once (hand z .08 -> .007 at y -.10). 50.2-60 drawer_pinch_m: empty again.
Concluded: knob is narrower than the gap between fingers; hook only catches by luck (index finger 1.8 cm off the knob's centre); a drawer that has come ajar is not recognised.
Changed: (a) pinch: hand 2.85 cm aside so the index finger is over the handle, thumb0 swung .36 rad to oppose that finger (shapes claw1/clamp1); (b) new skill drawer_rim: only when the handle has moved > 6 cm toward us since the first reach: fingers hooked behind the front's top edge; (c) after each OpenDrawer miss forget the handle's track and look again, only accept the same handle (12 cm sideways/up); (d) give up 0.3 s after a finished pull instead of 1.5 s.
Expect: hook opens partly -> rim finishes; or pinch closes on the knob with fingers NOT reaching the full clamp shape.
Unsure: sign of thumb0 (I believe the axis is the palm normal for both hands).

## Wake 2, scene 01 (t=120)
Saw: 70.3 hook gave up early ("lip" .072 > .06). 79-85 right pinch: index finger, bent, ran into the knob's face (stopped 3.6 cm early twice), closing there threw the robot over (physics fault at 85.2). 93-102 left hook found nothing. 110-119 left pinch with thumb+index: DID take the drawer ~13 cm out (pictures 117-118.6), slipped at 117.4.
Numbers of that grip (114.6-117.4): on closing, the index finger pushed the hand UP 4 cm (z .804->.845), thumb closed on air; so the fist only sat on the knob (8 N up on the hand), and slid off when the pull reached .12 m/s.
Wrong before: "fingers fully closed = nothing held" is not the whole story; and bent index blocks the knob's own place. thumb0 sign: hand opened/closed without the thumb hitting the index wrongly, but not proven yet.
Changed: index stays straight at its joint stop above the knob, thumb closes first from below, then index squeezes; pull slower (4.5 s). Ajar = stands 7 cm proud of the median neighbour handle (replay showed a false alarm from depth noise with my first rule).
Expect: world stands with drawer ajar -> drawer_rim is tried first. Later pinch: hand z should stay, thumb joints stop short of (1.0,.9).

## No wakes in scenes 01 (rest), 02, 03: held
Scene 01 held at 154.7 s, 02 at 27.0 s, 03 at 49.3 s. Each time: drawer_hook drags the drawer partly out and slips off the knob, the eye sees it stand proud, drawer_rim pulls it open from behind its front. (03: rim missed once with the right hand, held with the left.) So the "ajar -> rim" idea was right; the hook on knobs is only a starter.

## Scenes 04, 05, 06: held without another wake; practice over (all_done)
- 04 (knob), 44.3 s: hook opened nothing useful -> pinch dragged it partly out and slipped (~29 s) -> rim held it.
- 05 (knob), 26.7 s: hook gave up early -> pinch pulled the drawer all the way by itself.
- 06 (long bar handles), 14.2 s: the unchanged hook held at the first try.
Corrections: my picture of the pinch is still wrong. In 04 and 05 the thumb ran to its full close (1.0/.9) and the hand still rose 3-4 cm: the thumb holds nothing. What pulls is the index finger bent over the knob from above, pressed down with 8-13 N. The slower pull probably helps; it held in 05 and slipped in 04.
Rim, scene 03: the arm never got as deep as asked (hand y .02 instead of .10), and the finger tips stood ON the front's top edge (hand z .171) for the first pull; the first try slipped off, the second (other hand) held.
Would try next: stand ~4 cm nearer for the rim; thumb lower/further forward in the pinch; pinch before hook only if bars stay as good.
Not tested: the pinch and the rim on bar handles, any other task (doors, taps, buttons, food). Shared code that changed: thumb0 sign in Hand.command (all older shapes have thumb0 = 0, so no effect), doors_moved got a class argument (default unchanged), 'patience' (default 750 as before).
