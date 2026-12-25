# Journal: the mind of the tap robot

## Scene 1 (01-l13-s13-977), wake 1, t = 60.0 s
**Seen.** The tap is a pillar with a white ball on its right side and a thin pin standing up from the ball. By triangulating 11 pictures (tools/tri.py),
relative to the anchor the eye gave (2.977,-0.069,0.973): ball (+.004,-.008,-.020), pin top (+.003,-.006,+.033), pillar edge about 2.4 cm left of the pin. So the eye was right to < 1 cm.
- 9.7-26.8 faucet_pin: 1st stroke pushed right at z +.040, i.e. on the very top of the pin: 5 N, then the finger slipped over it. The pin did not move by one pixel.
  2nd stroke came down 2 cm too far left (x -.05), on the pillar, and pushed 21 N into it until the feet had spun .57 rad.
- 35.7-43.7 faucet_low: aimed 2 cm deeper, met the pillar in front (50 N), pushed on it for 3 s, missed on spin.
- 43.7-57 withdraw: 12 cm back, then the arm went down INTO the basin; the hand hung behind the front rim (108 N). The legs marched against it for 12 s, two nav_walk misses, then the next skill tipped at once.
**Concluded.** (1) An upright pin beside a pillar does not answer (or not to 5 N at its tip) to the only direction the body knows, rightward. A pin like this may tilt toward or away from the user. (2) the way home is unsafe over a basin.
**Changed.** New skill faucet_tilt: finger over the top, down behind the pin, pull toward us; then push it away from the front; then push right at mid pin. way_out: a low hand that came down over a worktop goes home through the poses it came by (high, lift) and not straight down.
**Expect.** One of the three strokes moves the pin; hand tracks and forces tell which. No more hanging in the basin.

## Scene 1, wake 2, t = 120.0 s
**Seen.** Withdrawal through the high poses worked (87.4-90.3, 108.9-112.1, no hang-up; walks took 2 s instead of 12). faucet_tilt never got behind the pin: at every point deeper than y = 0 the finger
stood still 4.5 cm short of the reference with almost no force on it. Leaning forward takes the pelvis back from -.70 to -.77 m, and my kinematic check (tools/kin.py), told that, stops at the same place: out of reach, not blocked.
The push from the front touched something at y = 0 (39 N for an instant) and could not follow. The rightward stroke at mid height (z +.012) passed 1 cm in front of the pin (anchor now 1.3 cm shallow): no force.
**Wrong before.** I assumed the pelvis stays at the stance. So wake 1's three strokes tested nothing yet.
**Changed.** faucet_tilt: trunk bowed .22 rad at the hips, twist 1.2, elbow 1.4 (kinematics: +5 cm of reach); order: push away from the front, push right 2 cm deeper, reach behind and pull.
Also: a body that starts with a hand out over a worktop (as after a swap in mid-reach) first takes it home by the high poses.
**Expect.** Finger goes past y = 0 now. If the pin tips away, success within the first stroke.

## Scene 1, wake 3, t = 180.0 s
**Seen.** The hand left out at the swap went home by the high poses (120.0-122.9). faucet_tilt with the bow met the pin at 140.9 s: tip y -.026 = world -.089, pin at -.077 minus a finger's radius, as triangulated.
It pushed 28 N away from us for 0.6 s and the pin gave nothing; instead the push shoved the pelvis back from -.73 to -.85 m, the feet spun .3 rad and the attempt tipped. Later faucet_pin strokes slid over it again (z +.04, no force).
**Concluded.** This pin does not tip away. Left: toward us (from behind), or right at mid height, still not tested. My guess for this kind of side lever is toward us.
**Wrong before.** "Push away first" was the wrong first guess, but it proved the reach and measures the depth to 1 cm.
**Changed.** faucet_tilt: touch the pin from the front (probe, 6 N) only to learn its depth; then over it 3.5 cm to the right, in behind it, pull toward us; then push right 2 cm deeper than before.
**Expect.** log 'touch' at y about -.012 +- .02; then a pull that either opens the tap or stops with > 10 N against the pin.

## Scene 1, wake 4, t = 240.0 s
**Seen.** The probe met the pin at 197.8 s (offset y +.011, so the eye was 1 cm shallow). Push right at mid pin, finger wedged between pillar and pin: 20 N for 2 s at 208-209 s, not a millimetre.
The pull failed because the finger was never behind the pin: at full stretch the arm cannot turn the fingers sideways (asked yaw .5, got .18), so the finger came down ON the pin (z +.033, 5 N upward) and slid off its top (12 N).
Pictures: since the 28-44 N push of wake 3 the pin leans about 6 mm to the right at its top; it has kept that through everything since.
**Concluded.** Away: no. Right: no (at 20 N on 4 cm). Left: pillar. Toward us is what is left.
**Changed.** New hand shape 'crook': index straight, bent only at its middle joint, everything else folded. The finger goes straight in 3 cm to the right of the pin (that is where the arm reaches furthest), closes behind the pin and pulls. Stance 2 cm closer, lean 4 cm.
**Expect.** During the pull either > 15 N with the hand standing still (pin caught and stiff), or the pin comes along and the tap is on.

## Scene 1, wake 5, t = 300.0 s
**Seen.** The hook worked as a hook: at 282.5 s the bent finger held behind the pin and pulled 21 N toward us, then the finger was levered open (1.17 -> 1.10 rad) and slipped off. The pin did not move.
(20 s were lost at the start: the swapped-in body stood too close to see the tap and turned round to look for it.)
**Concluded, and this overturns wakes 1-4.** Rigid away (28 N), rigid toward us (21 N): so the hinge does not lie across, it points at us, and the pin swings left/right. The only motion ever seen is the 6 mm to the right (.11 rad) when the finger
was wedged between pillar and pin with 44 N behind it (wake 3). So rightward WAS the direction; it is stiff, and my hand was weak: at 208.5 s the wrist pitch motor was at its limit, 5.0 Nm; at the fingertip that is 21 N, whatever f_max says.
**Changed.** faucet_tilt pushes right only, but with (a) the pin 4.5 cm behind the fingertip instead of 2, (b) the hand rolled to -.64 instead of flat, so that the pitch and the yaw motor of the wrist share the load: about 40 N by calculation,
(c) f_max 60 and a quick stroke, (d) the weight carried 4 cm to the right first. The hook stays as a last resort (faucet_hook).
**Expect.** 30-40 N sideways at the pin; it turns and the tap is on. If it does not, the feet will spin first.

## Scene 1, wake 6, t = 360.0 s
**Seen.** The two rightward strokes never pushed on the pin sideways: sideways force stayed under 5 N. Asked for x -.011, the finger stood at +.003, centred on the pin, and pressed on its front (45-49 N at 341.3 s, 38 N at 345.9 s), then slid round
it to the right. The pin leans as it has since wake 3 (.11 rad to the right), no more, no less.
**Concluded.** Front push again rigid, now at 45 N. The new hand roll is still untested against the pin's side.
**Wrong before (likely).** "It gave .11 rad to the right, so right is the way and it is stiff" has a simpler reading: .11 rad is the END STOP on that side. It then explains why 20 N did nothing one minute later.
The one direction no wake ever pushed is LEFT; I had ruled it out only because the pillar stands there, but there is about 2 cm of room, about .5 rad at a finger's height above the ball.
**Changed.** New skill faucet_left, first in line: touch the front for depth, in on the pin's right side with the pin 6 cm behind the fingertip, sweep left (up to 60 N). faucet_tilt second, aimed 9 mm further left.
**Expect.** Finger goes in at x +.036 freely; the sweep takes the pin along with little force until it meets the pillar. If instead > 20 N and no motion, left is a stop as well.

## Scene 1, wake 7, t = 420.0 s
**Seen.** faucet_left did push on the pin's right side, 27 N falling to 19 N for 3 s: the pin went from leaning .11 rad right back to exactly upright (pictures 391, 417 s) and stopped there, while the feet slowly spun.
The two faucet_tilt strokes after it left it leaning right again. So sideways it has a small play, 0 to about .11 rad, with a hard end on each side.
**Concluded.** Sideways is the small second movement of a mixer tap (hot/cold), not the one that opens it. Away is an end stop (45 N). What is left is toward us, and I had crossed that off at wake 5.
**Wrong before.** Wake 5's "rigid toward us, 21 N" was not a test of the pin: recomputing the bent finger's end at 281-282.6 s puts it at height .957-.968, i.e. on the BALL (top at .960) or against the pillar's edge, not on the pin (.96-1.004). The hinge line runs through that ball, so no pull there can turn it.
**Changed.** faucet_hook first: same way in, but the hand rolled upright (palm to the left) so that the finger bends level instead of downward, 2-3 cm above the ball; bends further (1.7 instead of 1.25 rad) for a firm grip on the pin. faucet_left removed again, faucet_tilt last.
**Expect.** The bent finger's end at height about .99; on the pull the pin tips toward us and the water runs.

## Scene 1, wake 8, t = 480.0 s
**Seen.** 34 s went on walking and turning after the swap. One attempt, faucet_hook 454.7-471.6: the finger went in level at z .997, and at 463.3 s the whole hand jumped up 1.8 cm: with the palm upright the folded middle finger, 5.7 cm below the index, ran onto the ball.
From there the hook held the pin by its last 6 mm (finger centre 1.010, pin top 1.004) and dropped off over it at 466.4 s after 1.6 s of pulling. Pin upright as before.
**Concluded.** The height was right this time, the hand's other fingers were in the way. Direction "toward us" still not refuted.
**Changed.** Hand rolled halfway (-.45): the folded fingers pass to the right of the ball, and the bent finger slopes down only from about 1.00 to .98.
**Expect.** No jump on the way in; the finger holds the pin about 1 cm below its top.

## Scene 1, wake 9, t = 540.0 s
**Seen.** Hand rolled -.45: at 504.5 s it jumped again, 9 cm up this time, with the finger at the ball's front; the hook then lay above the pin (1.022) and only brushed its top (4-7 N). Also the eye put the tap 1.5 cm higher than before (.985; earlier .963-.974).
**Concluded.** (1) The folded middle finger is what runs onto the ball: folded, its knuckle comes back to the palm side. (2) The pin sticks out 4 cm; the hook has a window of 1 cm in height and the eye wanders by 2 cm. Height has to be felt, not seen.
**Wrong before.** "Rolled halfway the folded fingers pass": they did not.
**Changed.** faucet_hook: after touching the pin's front (depth), the finger comes down on the pin's top (height); then in beside it with index AND middle straight, roll -.7 (the roll that went in cleanly at wake 5), only the index bends, 1 cm below the felt top.
**Expect.** Two touches in the log, the second at about 1.017 in the world. No jump. Then > 10 N on the pin or the pin comes along.

## Scene 1, end (600 s, not solved)
**Seen in the last minute.** The feeling for height worked (touch at 1.016). On the way in the hand jumped again, with the middle finger straight, at the same place as every time: finger end at y about -.01. In every try it stopped there, so that is the WALL, 6 cm behind the pin (I had 8-10);
the finger end runs up the wall. The hook then held the pin 1 cm below its top and pulled 27 N at 562 s: the finger was levered open from 1.70 to 1.42 rad, the robot pulled itself forward (it aborted as "tipping"); no success.
**Tally for this tap.** Away 45 N, toward us 27 N, left 27 N, right 20 N at 3-4 cm above the ball: no opening. Only a lean of 0 to .11 rad to the right that comes and goes. I do not know how this tap opens.
**Open idea.** The pin may turn about its own upright axis or need a push at the ball/stub instead of the pin: not tested.
**Kept for the body.** Safe way out over a basin; hook skill (now last resort again unless other scenes speak for it).

# Scene 2 = 02-l40-s40-977, TurnOnSinkFaucet
## Scene 2, wake 1, t = 60.0 s
**Seen.** A tap of the same family: pillar, a stub going out to the right (4.7 cm), a thin upright pin on its end (4 cm above the stub, top at z 1.028), wall 4.5 cm behind the pin, a spray head hanging 20 cm in front. The eye's point is 1.3 cm left of the pin and (second look) 3 cm short in depth.
- 12.3-30.4 faucet_hook: 1.3 cm too far left, so the finger lay on the pin's left/top and pressed it to the right with only 3-4.5 N; it crept right 2.4 cm in 2.2 s (23.1-25.3 s), then the finger popped over the top. Afterwards the pin leans right by 8 mm at its top (triangulated: 1.921 -> 1.929).
- 39.3-55.8 faucet_pin: all strokes 1-2 cm in front of the pin (< 3 N), because of the depth error.
**Concluded.** The pin gives to the RIGHT and it gives SLOWLY, like something moving in thick oil, and stays where it is left. That also fits scene 1: 44 N for 0.6 s gave .11 rad; 20-27 N to the left took 3 s to bring it back.
**Wrong before (scene 1).** I read "does not move at once" as "blocked". My shoves were too short (0.1-0.6 s) for a joint with heavy damping. What it needs is a long push, and staying on the pin while it leans.
**Changed.** faucet_tilt (first): feels the pin three times, front (depth), top (height), right side (sideways place), goes into the gap between pillar and pin with 3 mm accuracy, then pushes right, low on the pin, for up to 7 s. faucet_hook last.
**Expect.** Three touches in the log; during the push the finger creeps right 2-3 cm in some seconds with 10-30 N; the tap is on at about .4 rad.

## Note from outside, not from the mind
The machine paused during scene 2, wake 2 (t = 120). That wake was never answered. Its log is in 02-l40-s40-977-cut. The body of wake 1 lives on. The next scenes start from the floor: 03 is this same kitchen again. A new mind takes over from this journal.
