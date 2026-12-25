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

# Second mind takes over. Scene 2 (cut), t = 60-120 s, and Scene 3 = 03-l40-s40-977 (same kitchen), wake 1, t = 60 s
**Seen, cut scene.** 60-99 s went on walking and gazing. faucet_tilt from 99.2 s did what was planned: front touched (105.1), top (107.7, 1.043 at the finger's middle), right side (110.8, x +.028), finger into the gap (113.8, x -.006). Then it pushed the pin
to the right, 2-4 cm above the stub, with 17-19 N from 116.2 until 120 s: finger moved 4 mm, then nothing for 4 s, while the feet spun .6 rad.
**Seen, scene 3.** The same again: 12.4-33.3 s faucet_tilt, three touches good to 2 mm, 14-20 N to the right from 28.8 to 30.6 s, finger went from x -.004 to .000 and stood; feet spun .5 rad, "jam". Pictures before and after: the pin's lean is the same within .1 rad.
**Concluded.** "Gives slowly to the right, like thick oil" (last conclusion of the mind before me) does not hold: 18 N for 4 s gives 4 mm (= .1 rad at 3.5 cm) and a hard end. In both kitchens the sideways movement is a small play of .1-.2 rad.
Away was rigid at 45 N. Toward us was never tested properly: replaying scene 1 at 562 s, the 27 N lasted a quarter of a second before the robot tipped itself. So toward us is the one direction left.
**Changed.** New hand shape 'beak' (pointing hand, last part of the index hanging straight down) and skill faucet_beak, first in line: same three touches, then the bent finger goes in at the right of the pin, 1.5 cm above its top, moves left behind it and pulls toward us for up to 6 s (32 N), the weight going back meanwhile.
The hanging part is held close to its joint, so it should not be levered open like the side hook. Stance 1.5 cm closer. tools/replay.py now takes the strategy the real body took.
**Expect.** On the pull the pin tips toward us with a few N and the tap is on at about half way. If the hand stands still at > 15 N with the pin caught, "toward us" is out as well.

## Scene 3, wake 2, t = 120.0 s
**Seen.** faucet_beak started at 72.8 s and was over the basin on its way (step 2) when the simulator's physics burst: at 76.396 s the right arm's joints jumped .5 rad in one tick ("vel_clamp", rollback), the robot fell, got up at 78 s. Nothing had touched anything unusual. Not a result about the tap.
faucet_pin (83-99.7) and faucet_low (105.4-120) then pushed on air and on the pillar. Real place of the pin from wake 1's touches: x 3.692 in the world; the eye says 3.65-3.72 from look to look.
**Changed.** faucet_beak kept as it is (front probe 3 cm longer). New in tasks.py: three touches on a tap (front, top, side) place it; the next try starts from there instead of from a new look, also saving the 10-20 s of walking and looking. Forgotten after every third miss.
**Expect.** As in wake 1: the pull decides.

## Scene 3, wake 3, t = 180.0 s
**Seen.** faucet_beak 132.9-157.4 s. Front touched at 139.6 (pin 1.7 cm deeper than the eye's point), top at about z +.05. Then the bent finger was too SHORT in depth: tip-equivalent y at most .037 where .09 was needed, with no force on it; it hung in front of the pin, met the pin's right side at 151.0 s (3.8 N) and the "pull"
(150.95-153.95 s) went through air (< 4 N).
**Concluded.** Out of reach by 5 cm, still no test of "toward us". Reason: the hips go back 8 cm (-.69 -> -.77 m) when the trunk bows, and of the .24 rad bow asked only .14 arrive. tools/kin.py with BOW=.24 is 2 cm too hopeful; use .14.
**Changed.** Stance of faucet_beak from -.665 to -.61 m. The body now writes its own hand data into the log (act["sv"], tools/sv.py), because replays drift from what really happened.
**Expect.** Pelvis at about -.71 m while reaching; finger end behind the pin (y about .08), then a real pull. Risk: the counter stops the legs first (nav.miss).

## Scene 3, wake 4 (t = 240 s)
**Seen.** Nearer stance (-.61) was not reachable: the walk missed at 195.9, 214.5, 221.3 and was blocked at 223.8; nearest the pelvis got was .666 from the tap (knees against the cabinet). The beak never started, 24 s lost. faucet_pin then ran 228.5-240 s and only slid on the pillar front. No result.
From the older logs (tip point + force in the world): *away* = 14-46 N for more than 1 s with under 1 mm of motion -> hard stop. *Sideways* = .1-.2 rad of light play, then a hard stop. *Toward us* = never held for more than .25 s, so untested, not refuted.
**Concluded.** I was wrong to ask for .61. Reach has to come from the posture: hand roll -1.57 puts the arm in a fold with 1.5-2 cm less reach than roll -1.2; more bow gives about 1 cm per .06 rad.
**Changed.** faucet_beak: stance .65, bow .32, roll -1.2, rotation weights small behind the pin, beak hand bent more (-1.75), way in is right of the pin and then left behind it.
**Expect.** Offline: with the pelvis at .75 while bent the fingertip gets to y .065, just enough; at .77 only .045, 1.5 cm short. If it gets behind, a pull of more than a few N for more than 1 s decides whether toward-us is the opening direction.

## Scene 3, wake 5 (t = 300 s)
**Seen.** The stance (.65 -> pelvis .67-.69) is reachable: faucet_beak started at 255.9 s. With the bigger bow the trunk really pitched .28 rad, so after "park high" the hand was 5 cm lower than before (tip z .025 at 258.4), and on the way in the forearm lay on the worktop's front edge (pictures 258.3-259.7; force 15 rising to 46 N against the edge from 258.4 on, tip 10 cm behind its path). At 259.71 the simulator's penetration rescue cut the motors and the pelvis was .2 m lower in one tick; the robot fell and got up (263.9). So it never reached the tap.
**Wrong before.** In wake 2 I called the burst at 76.4 s "not a result, nothing unusual touched". It came at the same step of the same skill; I had not looked at the forearm. Likely the same cause (not proven for that one).
faucet_pin 267.8-284.8: 33 N forward at the pillar front, then slid off to the right through air. faucet_low 291.3-298.3: 51 N at the front, then 20 N right against the pillar with the feet spinning. Nothing new about the tap.
**Changed.** faucet_beak: small bow (.22) for the way in, first way point high and further out (z .11, 16 cm in front) so that forearm and elbow clear the edge (offline: wrist 9 cm above the tap point's level while crossing, was at or below it), the big bow (.34) only when the finger goes in behind.
**Expect.** No push on the edge (< 6 N in steps 1-3), three touches, then the pull behind the pin.

## Scene 3, wake 6 (t = 360 s)
**Seen.** faucet_beak was never tried: the walk to its stance missed at 317.7 and 320.0 (goal pelvis x 3.05, it hovered at 3.00-3.035), so its trust dropped and faucet_pin came (324-343) and then faucet_low (349-360). faucet_pin: 20 N to the right for 2.8 s at tip (.002,.004,.042), 3 mm; again 20 N for 2 s against the pillar; the feet turned .5-.7 rad. faucet_low slid through air.
**Concluded.** .65 is at the very edge of what the walk can hold. Pushing right is now measured rigid many times in this kitchen; these two skills only spend time here.
**Changed.** faucet_beak stance .67, bow .4 behind the pin; faucet_pin and faucet_low wants .7 and .65 (kept, other taps may give to the right).
**Expect.** Stance reached at the first walk; clear way in; pull behind the pin at about y .055-.07.

## Scene 3, wake 7 (t = 420 s)
**Seen.** faucet_beak 372.6-396.4 s, the way in is clear now (< 6 N, no push on the worktop edge). Side touch at 385.4 (x .022, y .014); the front touch went past the pin (finger 8 mm too far left, slid off it at y .046) and the top touch missed. Behind the pin the bent finger asked for y .08 and got .04 (388.4-391.2 s): the pelvis goes from .68 to .775 back while the arm and trunk go out. Pull through air (< 6 N).
**Concluded.** The bent finger cannot get behind this pin: 5 cm short with everything stretched (waist pitch, shoulder and elbow at their ends; hips back for balance). From three pictures the worktop's front edge is .58 m in front of the tap, at .92 m height; the pelvis stands 8 cm from it already. A sideways stance (tried offline) reaches further by kinematics, but the hanging arm would be in the cabinet: dropped.
What does reach: the straight fingertip, to y about .04-.057, i.e. 1-3 cm past the pin.
**Changed.** New skill faucet_slant (first): the straight finger, slanted to the left, goes in right of the pin and past it, sweeps left until its left side touches the pin, then pulls toward us and left. The slant (about .4-.8 rad) turns the push into a pull of about half its size, friction helps too. Two heights, z .028 and .016. faucet_beak back to its old form, want .75 (for tops with a nearer tap).
**Expect.** Touch at x between 0 and -.03; then either the pin gives (finger moves toward us with force staying > 5 N toward us) or the finger slips off its front end.

## Scene 3, wake 8 (t = 480 s)
**Seen.** 38 s of walking and looking (two walks missed at stance .67). faucet_slant 458.7-480: reaching out to the right side made the feet slip (.24 rad clockwise at 463.4, margin down to .004), the shoulder went back with it, and the tip only got to y .003-.015 instead of .045. First sweep passed in front of the pin with no contact; second (z .013) leaned on it at x .021 with 2-4 N from the front and slid off. No pull.
**Concluded.** Not the slant is at fault but the footing: stance .05 to the left... right shift plus slanted hand from the start swings the arm out. The straight forward way in of wake 7 kept the feet still.
**Changed.** faucet_slant: stance (0,-.68), hand straight during the way in, slant (.5) only while going past the pin, slower (1.4 s).
**Expect.** Feet still; tip y .045-.055; contact at the finger's left side; then a pull.

## Scene 3, wake 9 (t = 540 s)
**Seen.** faucet_slant 497.5-520 s got its hold: at 505.6 s the finger's left side met the pin (x +.028); from 506.8 to 509.6 s it pulled with 10-18 N sideways and about 8 N toward us, finger slanted 45 degrees. During that the tip came 2 cm toward us at a constant side position while the force stayed on; then it slipped off the end at 509.8. The tip was only 0-1 cm past the pin (y .008 for a wanted .055), so it could not hold on longer.
With a pin standing still, a finger slanted like that could not have moved so (its side would have gone through the pin): the pin's upper part must have come about 1 cm toward us (.2-.3 rad). Pictures before and after (492-497, 527-539) cannot show it: seen from above in front, a lean toward the camera is 1 pixel.
**Concluded.** First sign that "toward us" is the way it opens, and with about 10 N. Not proven.
**Changed.** faucet_slant: bow back to .22 (with .3 the pelvis went back to .79 and the tip lost 4 cm; with .22 it was .75 and the tip got to y .057 at 380 s), goes deep with a straight hand first, slants then, pulls 10 cm for up to 5 s, second pass lower.
**Expect.** Tip at y >= .04 at the touch, finger stays on the pin for the whole pull, tap on.

# Scene 4 = 04-l13-s13-977 (the first kitchen again), wake 1, t = 60 s
**Seen.** (End of scene 3, 540-600 s: 40 s walking, two walks missed at stance .675, then faucet_right through air. No success.)
faucet_slant 9.5-37.6 s worked as planned: from 20.3 to 25.0 s the finger, 4.6 cm past the pin, lay along its right side 3 cm above the stub, pressed left with 18 N and slid 5 cm toward us with 10-16 N toward us for 4 s. The pin stood: 56 pictures before and 99 after give the same lean (tools/lean2.py: a -.06 / -.03 / 0). No success.
**Wrong before (wake 9 of scene 3).** "The pin came 1 cm toward us": no. The finger was straight there and slid along the pin, as here. Toward us + left is as rigid as away.
**All directions so far** (both kitchens): away rigid at 15-45 N; left rigid at 18 N; toward us with some left rigid at 16 N; right: light for 6-8 mm at the top, then rigid at 20 N, and the pin stays there until pushed left. The one time it moved easily (cut scene 24.0-25.2 s) the hook pushed right with 4 N AND toward us with 12 N AND down.
**Idea.** One motion fits all of that: the pin leans a little and turns about a nearly upright axis, so its top runs on a small circle. At rest it stands at the back or front dead point: away/toward us do nothing, left is the end stop, right runs a quarter circle and is then at a dead point too. To go on it must be pushed right and THEN toward us (or away). This has never been done.
**Changed.** New skill faucet_comb, first: three touches and the way into the gap left of the pin as faucet_tilt (that was good to 2 mm), 2 cm deeper and higher, push right for 1.5 s, then keep pressing right while pulling 11 cm toward us. Stances to .69 (nearer ones miss half the walks).
**Expect.** Finger moves right 6-8 mm, then during the pull either runs round with the pin (tap on) or slides along it with 15+ N as today (then the idea is dead for "toward us").

## Scene 4, wake 2 (t = 120 s)
**Seen.** faucet_comb died at 78.55 s on its way in: forearm on the worktop's front edge (15-30 N from 77.4 s on), penetration rescue, fall. The same as at 76 s and 259 s of scene 3. I had given the high way point only to beak and slant and copied the old low one from faucet_tilt.
Then faucet_under (nothing) and faucet_right (27 N on the pillar, 20 N right on the pillar, feet turning). No test of the idea.
**Changed.** The high first way point (z .11, 16 cm in front) now in comb, tilt and beak too.
**Expect.** As said at wake 1.

## Scene 4, wake 3 (t = 180 s)
**Seen.** faucet_comb 132.2-156.1 s: way in clean; side touch at 144.6 (x +.010), finger in the gap at x -.015, 1 cm past the pin. Push right: 14-18 N from 149.0 to 150.4 s, not a millimetre (x -.015 to -.016), but the whole robot turned .75 rad on its feet, and with it the finger swung out of the gap (150.6 s) before the pull toward us had begun. So the idea is still not tested; "right" was at its stop from the start (scene body pushed it there before, faucet_right at 107 and 115 s touched only the pillar).
**Changed.** faucet_comb: only a light, short push right (about 11 N, .4 s), and the pull toward us begins at once; 2 cm deeper in.
**Expect.** Feet still; 3-4 s of pull right + toward us with contact.

## Scene 4, wake 4 (t = 240 s)
**Seen.** 30 s of walking and looking first. faucet_comb 213.5-236.0 s: the finger ran against the front of the pillar/pin at 227.9 s (18 N), climbed over it and lay on top of the pin; the pull then dragged it over the top toward us with 5-16 N toward us and 7-16 N down (231.1-231.7 s). The pin afterwards leans a bit more to the right than before (against the pillar: about .17 at 166 s, about .2 at 239.7 s; near 0 at 5 s). No success.
**Concluded.** The turning-circle idea has now had a short pull right + toward us (.6 s, 16 N) without any result; not dead, but no support either. What no try in any scene has given is a LONG steady push: away was never held for more than about 1 s because a round fingertip slides off a thin pin, toward us never more than 16 N. If the hinge is stiff and slow (heavy damping), 1 s shows nothing. While pushing away for 1 s (scene 1, 340.0-341.3 and 346.0-347.0) the tip did creep 2-3 mm forward.
**Changed.** New skill faucet_push, first: palm to the left, index finger bent at its middle joint so that its last part lies crosswise in front of the pin (4 cm wide, cannot slide off sideways, between pillar and pin), feels the pin, then pushes away for up to 8.5 s with up to 30 N.
**Expect.** If slow: the finger moves away steadily by centimetres, tap on. If it stands for 8 s, away is out for good.

## Scene 4, wake 5 (t = 300 s)
**Seen.** faucet_push 252.0-265.1 s: the crosswise finger met the pin near its top (z .031, pin top about .038) with 5-7 N at 259.4 s and rode up over it (z .10 at 260.0) before the push began. Then it pushed air. faucet_under and faucet_right again nothing.
**Changed.** Finger 1.5 cm lower (z .018, the stub's top is at about -.01), stiffer from before the contact on, no separate feeling step.
**Expect.** As at wake 4.

## Scene 4, wake 6 (t = 360 s)
**Seen.** 30 s of walking and looking (one walk missed). faucet_push 332.1-351.2 s: the crosswise finger met the pin at 339.7-340.2 s (4-6 N at y .023-.029), lifted a little and slipped off to the right of it (x .034 -> .061 at 340.45); after that it pushed with 8 N sideways for 7 s in a wrong place. No test.
**Concluded.** The bent finger covers only about 4 cm and the pillar stands 1.3 cm further out than the pin on that side; with 1 cm error of the eye there is no safe place for it.
**Changed.** faucet_push: a straight finger, hand turned 45 degrees to the right, coming from the front left, past the front of the pillar and lying against the pin from its right front side; pushes mainly away, a little left. Left is the end stop, so the pin can only go away or stand, and the finger cannot slip off sideways.
**Expect.** Contact, then 6 s of steady push (15-30 N): moves or stands.

## Scene 4, wake 7 (t = 420 s)
**Seen.** faucet_push 372.9-391.7 s: 13-14 N away at 381.0-381.2 s near the pin's top (z .044), then the arm was at the end of its reach (tip y .04 for a wanted .09): the last 6 s carried no load forward. Away stays "rigid as far as I could push", no long push achieved. At this distance the arm has no strength forward.
**Concluded.** Looking over all logs again, the ONLY motion ever measured is to the right, and it depends on force and height: 44 N for .6 s gave .11 rad (scene 1); 20 N at the very top of the pin crept 3-4 mm in 2.8 s (scene 3, 330.6-333.2, still moving at the end); 14-18 N lower down gave nothing. It stays where it is left and goes back only when pushed left for seconds. That is a hinge with strong dry friction, not a stop: under about .6 Nm nothing, above it moves. My "hard stop at .2" was drawn from pushes too weak to tell.
**Changed.** New skill faucet_shove, first (faucet_push removed): the three touches and the gap as before, hand rolled -.8 so that both small wrist motors share the load (up to ~35 N instead of 20), near the top of the pin, weight to the right; five short shoves of .9 s with a rest between, so the feet do not spin up.
**Expect.** Each shove moves the pin on by some mm to the right; tip x at the end of each shove should climb -.015 -> .0 -> .01...

## Scene 4, wake 8 (t = 480 s)
**Seen.** faucet_shove 450.6-475.8 s. Shove 1 (466.8-467.4) held 19-21 N to the right for .6 s in the gap: tip x -.014 -> -.008, but z rose .034 -> .042 too and the body turned 1.58 -> 1.76. Shove 2 went over the pin's top at 468.1 s (z .051 -> .064). Shoves 3-5 were in free air (forces 1-4 N). Lean fit before (446-450.6) a = .06 [-.0,.21], after (476-480) a = .15 [.09,.21]: same sign as a move, but the ranges overlap, so NOT shown.
**Concluded.** One real shove out of five. My x-climb is mixed with a finger climbing up the pin, so it neither supports nor refutes the "dry friction" idea; the earlier 3-4 mm creep in scene 3 may have been climbing as well.
**Changed.** Three shoves instead of five, each with its own fresh way into the gap; each pulls 2.5 cm downward while it goes right, 1.75 s long.
**Expect.** z stays under .035 and force stays 20 N+ for over 1 s, three times. If x then does not grow with z constant, right is a stop and the friction idea is dead.

## Scene 4, wake 9 (t = 540 s)
**Seen.** faucet_shove 491.9-526.4 s worked as planned: three separate shoves (508.7-510.1, 515.1-516.6, 521.5-523.0), each 18-19.5 N to the right for 1.5 s, height .033-.037. Tip x stood at -.006 .. -.009, going slightly BACK, never forward.
**Concluded.** Right is rigid at 18-19 N, 3.5 cm above the hinge, in three clean repeats. **Wrong before:** the "dry friction, creeps at 20 N" idea of wake 7 is not supported; the creep of scene 3 was at least partly the finger climbing. (What it does above about .65 Nm I cannot test from this distance: the wrist gives no more, 19 N despite stiff 3 and f_max 55.)
**Changed.** faucet_press first: the three touches, then the fingertip square on the pin's front (x now known to some mm, the earlier long push lacked that) and a steady push away, 4.5 s, at two heights.
**Expect.** 12-20 N away for 4 s twice: the only test still missing. Moves, or "away" is done with.

## Scene 4, end (600 s, not solved)
**Seen.** faucet_press 547.1-572.1: first push: the finger climbed from z .028 to .065 while going forward (562.7-563.3, only 5-7 N) and hung above the pin's top; second push landed left of the pin (x -.012) and pressed 45 N for an instant, then 6-20 N, on the wall. No steady push on the pin's front.
**Concluded.** "Long steady push away" is still untested; a bare fingertip does not stay on a thin pin's front. Not solved, and I do not know which way this tap opens. Right is closed off (three clean 1.5 s holds at 19 N).

# Scene 5 = 05-l28-s28-977 (a kitchen not seen before)
## Scene 5, wake 1, t = 60 s. The tap OPENS AWAY FROM US (first real motion in five scenes)
**Tap.** Same family: pillar, block on its right (centre 3.276, -.088, 1.011), upright pin, longer than before: 7.5 cm (top 1.084).
**Seen.** faucet_press 13.7-36.0 s. First push away at 29.3-29.9 s, finger 1 cm below the pin's top, 26-39 N. Triangulated pin top from nine pictures before (5-13.4 s): (3.279, -.074, 1.084); from six pictures after (48.6-59.6 s): (3.277, -.017, 1.061) (spread 2-9 mm), block unchanged. So the pin turned from about .2 to about 1.0 rad away from us and stayed there. No success flag yet at that angle.
At 35.99 s the simulator reset the robot (clip_reset, 13 kN): the finger, over the pin, was drawn straight back and down (tip z .061 -> .02) and the finger's shaft ran into pin/block.
**Concluded.** Away is the direction, the hinge is stiff: 26-39 N at 5 cm = 1.3-2 Nm. **Wrong before:** in scenes 1-4 I wrote "away rigid" from 45 N for an instant at 3 cm or less (at most 1.3 Nm), so below or at this threshold. Same mistake each time: force without lever arm.
**Changed.** faucet_tip, first: feels front and top, pushes away 1 cm below the top (up to 70 N, weight forward), then goes over and presses the tilted pin DOWN from behind twice (there the pin lies level and the arm is strong), and leaves upwards first, so no shaft is pulled through the pin.
**Expect.** Pin already at 1 rad: the two downward presses (> 25 N) take it further. If it reaches its end without success, "on" is the other way (toward us) and must be 1 rad + from here.

## Scene 5, wake 2, t = 120 s
**Seen.** faucet_tip 93.4-120 s. Pin top before it (4 pictures, 80-93 s): (3.276, -.032, 1.064), i.e. still tilted away about .7 rad (+-.1). The front probe found no pin where it stood upright and climbed over it (99.4-100.3 s) up to z .12, which spoiled the depth and height. The two presses from above (110.6-113.0, 114.5-117.0) lay on the pin but with only 9-10 N; in both the tip sank 6-7 mm in 2 s.
**Concluded.** The press is weak because its goal lay beyond the arm's reach (y .059, reached .01): the arm's step is capped, and the unreachable forward part eats the downward part. Not a motor limit.
**Changed.** Press goal inside reach (y .022) and deeper (z -.06, -.09); front probe ends after 7.5 cm.
**Expect.** 25 N+ downward, tip sinks to the block's height. Then success, or away is not "on".

## Scene 5, wake 3, t = 180 s
**Seen.** faucet_tip 133-155.8 s: the depth touch was good this time (block/pin front at world y -.098), but then my goal y .022 lay only 2 cm behind the hinge; the finger rested on the block (z 1.029) with 9-17 N. The pin was not turned.
New tool tools/tilt.py (fits one tilt angle to several pictures; pivot = top of the block, L 7.5 cm): 49-60 s: 1.00 [.95,1.05]; 80-93 s: .95 [.9,1.05]; 130-133 s: .95 [.9,1.05]; 177-180 s: not decidable from that viewpoint ([-.6, 1.05]). Before the first push the triangulated top gave .2; the fit is loose there ([-.35,.65]).
**Wrong before.** ".7 rad" at 80-93 s was scatter: the pin has stood at about 1.0 rad since 29.6 s. And the presses had 17 N at most for a .15 m deep goal: about 190 N/m at stiff 3.2.
**Concluded.** Turning it .8 rad away brought no success. Either it needs more, or "on" is the other way.
**Changed.** faucet_lift, first: finger slanted .5 rad goes in from the right behind the block, under the tilted pin, lifts it (up is a strong direction) and carries it on toward us past upright. faucet_tip second, with its goals back at y .048.
**Expect.** Pin upright or toward us afterwards; success on the way if "on" is toward us.

## Scene 5, wake 4, t = 240 s
**Seen.** faucet_lift 189.3-207.3 s: with the slanted finger the tip only got to world y -.053 (the hips went back from -.70 to -.775 m) and z 1.05, on top of the tilted pin and not under it; the lift met no force. Pin not touched worth mentioning.
**Concluded.** Under the pin is out of reach. Pressing down on it with the straight finger (tip to y -.037) is what this body can do here.
**Changed.** faucet_tip first again: press goals 13 and 17 cm below so that about 25 N come out; forward goal weighted down so it cannot eat the downward part. faucet_lift last.
**Expect.** 20-28 N down at 5 cm behind the hinge = 1.0-1.4 Nm: the pin sinks towards level, or 1.0 rad is its end.

## Scene 5, wake 5, t = 300 s
**Seen.** faucet_tip 250-270.4 s: now 26-39 N down (264.9-270.4), but the tip ended at world (3.269, -.046, 1.033): the finger's shaft lay on the block beside the pin, so most of that force went into the block. Tilt by picture 245-250 s: .95 [.9,1.0]; 284-297 s: .95 [.95,1.0]. At 270.4 s a second simulator reset (hand slid left off the pin under 37 N, 47 mm penetration).
**Concluded.** The pin has not left .95 rad in five looks. How much force the pin itself got is unknown, so "end stop" is likely, not proven. No success at .95 rad: next test is the other way. Pressing 35 N on something so narrow is unsafe: f_max of the press now 40, goal 9 cm.
**Changed.** faucet_lift first: feels the BLOCK's front (lower, so the tilted pin cannot fool it), goes in at a goal that is within reach (y -.048 world instead of -.034), 1 cm lower, lifts, then carries toward us and down.
**Expect.** Upward force under the pin (F_z < -10), tilt falls from .95 through 0 to toward us.

## Scene 5, wake 6, t = 360 s
**Seen.** faucet_lift 313.7-331.8 s: slanted finger got to world y -.050, but stayed at z 1.042 (wanted 1.025), lying on the pin/block edge (F_z +1..+3, i.e. resting from above); the lift and the drag toward us met nothing (< 3 N). Not under the pin.
**Concluded.** From the front this body cannot get behind a pin that is already tilted away. In a fresh kitchen the order of the two directions therefore matters: what is pushed away cannot be fetched back.
Also learned from wake 5: on the way down the tip had drifted 1.5-2 cm to the left before contact, so it came down beside the pin.
**Changed.** faucet_press first: low depth touch on the block, hover 1 cm above the pin until x is within 4 mm, then press slowly (2 s) to 25-35 N, twice.
**Expect.** Tip stops at z about 1.06 on the pin. Holds there under 25 N = end stop at .95 rad and away is not "on"; sinks = away goes on.

## Scene 5, wake 7, t = 420 s
**Seen.** faucet_press 375-397 s, two slow presses exactly over the pin's x: contact only at z 1.045 and then 14-16 N at tip (3.275-3.279, -.050, 1.033) with the shaft on the block. A pin at .95 rad would hold a finger at z 1.053 there, so the finger went past it sideways (first side force +2 N = finger on the pin's right flank). Tilt 371-374 s .90-1.0, 402-414 s .90-1.05: unchanged. faucet_tip 403-420 s the same (z 1.032, 14 N).
All 30 pictures since 48 s fitted together: 1.00 rad away (rms .8 px); the mirror solution, .6 rad toward us, is 3 px off, so the direction "away" is sure.
**Concluded.** The thin pin gives way sideways (its small left/right play) under a round finger. Still no clean press on it.
**Changed.** Both presses 5 and 9 mm further left, so that the finger pushes the pin against its right-hand stop instead of out of the way.
**Expect.** Finger held at z 1.05-1.06 with 15-25 N: then I learn whether .95 rad is a stop. If it slips by again I stop pressing.

## Scene 5, wake 8, t = 480 s
**Seen.** faucet_press 433.5-458.7 s. First press: finger stayed on the pin (contact from z 1.056, held at 1.044, tip y -.039) with 22 N down and 15 N away for 3 s. Second one slipped down the pin's side to the block (1.031). Tilt 430-433 s .9-1.0, 460-480 s (5 pictures, two sides) .9-1.05: not moved.
**Concluded.** 1.0 rad holds about 1 Nm. The first push that did move the pin had 1.3-2 Nm, so still open: stop or stiff hinge.
**Changed.** One press only, same place, harder (goal 18 cm deep, about 35 N = 1.6 Nm).
**Expect.** Moves = hinge goes on; holds = end stop at 1.0 rad, and away is not "on" in this kitchen.

## Scene 5, wake 9, t = 540 s
**Seen.** faucet_press 512-526.4 s: tip slid down the pin's left side onto the block again (x -.011, z 1.034), 25-27 N into the block for 3.5 s. No information on the pin.
**Concluded for this kitchen.** Certain: a push at the front, 1 cm below the top of the pin, 26-39 N for .6 s, turned it from near upright to 1.0 rad away, where it stayed for 500 s. At 1.0 rad the task did not count as done. Not certain: whether 1.0 rad is the stop. Untested: toward us, and that cannot be tested here any more.
**Changed (for a fresh tap).** Order by what can be undone: faucet_hook first (toward us; pin caught 1 cm below its felt top, 40 N allowed, first way point high), then faucet_tip (away, high on the pin, then press), then the others. faucet_lift and faucet_press removed.
**Expect.** In the last minute here only a reach test of the hook. In the next scene: hook holds the pin at 3-6 cm lever with up to 27 N = up to 1.5 Nm on a long pin (.9 Nm on the short ones, likely too little there).

## Scene 5, end (600 s, not solved)
**Seen.** faucet_hook 575-600 s, reach test: straight finger reached y +.054 (world -.038), so the bent part lies about 1.4 cm behind the pin's place: just enough. But on the way in the hand rose 5 cm above its goal (z .08-.09 for .028) and needed 2.5 s to come down.

# Scene 6 = 06-l20-s20-977 (new kitchen)
## Scene 6, wake 1, t = 60 s
**Tap.** Horizontal bar body under a goose neck, thin upright pin on its right end: x .088, y -1.643, base .970, top 1.023 (5.3 cm; triangulated, +-6 mm in depth). The robot faces -x. The eye's depth was 2 cm short, then 2 cm too deep.
**Seen.** faucet_hook 15.9-29.2 s: the hook closed behind the pin and pulled 15.6 N (29.05 s); the pull tipped the robot forward (margin .026 -> -.003) and the attempt was given up. Pin upright afterwards (35 s).
faucet_tip 36.1-60 s: height felt at the finger's end 1.046 while the pin's top is 1.023: the finger slopes up .2 rad, so its end is about 2 cm higher than the place that touches. The push then went over the top (z .064-.11, 38 N for an instant).
**Concluded.** (1) Pulling needs the weight further back first: 27 N at 1 m height shifts the support point 8 cm. (2) After a height touch the fingertip has to go 3.5 cm lower than it felt, not 2.
**Changed.** Hook: weight back before (.02) and during the pull (-.04), pull 3 s. Tip: push starts .8 cm lower and aims down while going forward. Depth touch needs 8 N instead of 6 (one 5 N spike had counted as contact).
**Expect.** Hook: 20-27 N on the pin for 2-3 s without tipping; pin comes toward us, or the finger is levered open.

## Scene 6, wake 2, t = 120 s
**Seen.** faucet_hook 74-93 s: with the weight back it did not tip. It pulled up to 31 N (one tick 44 N by the body's own estimate) at 88.0-88.4 s, then the finger opened from 1.62 to 1.17 rad and slid off. The finger's outer motor stood at its limit, 1.4 Nm; the pin lay about 4.5 cm out on that finger part. Pin top triangulated from 10 pictures before/after: (.085, -1.644, 1.024) all along: not moved.
faucet_tip 100-116.5 s: depth touch on the bar body (z .966) 2.4 cm in front of the pin, so everything after it was 4 cm short; at 110.9 s 75 N and 49 N for .1 s each on the pin's front at z .987-1.01, .02-.045 above the hinge; not moved, robot thrown back .1 m and later lost its stand.
**Concluded.** Toward us > 1.1 Nm needed or wrong; away the same with 2 Nm for a moment. The hook's weakness is the length of finger between its joint and the pin, not the arm.
**Changed.** faucet_hook: finger goes in, moves sideways until it touches the pin (4 N), then bends: pin close to the joint, about 1.5 cm instead of 4.5, so 3 times the holding force. Pull up to 60 N with the weight 6 cm back.
**Expect.** 40 N+ toward us without the finger opening.

## Scene 6, wake 3, t = 180 s
**Seen.** faucet_hook 126-149 s: depth touch at world z .97 met the bar body again (4 cm in front of the pin), so the finger only went to y .030 instead of .068. Its joint was not behind the pin; closing pushed the hand 1.3 cm to the right, away from the pin, and it held the pin far out again: 32 N at 140.6 s, then opened (1.61 -> 1.25 rad). Pin upright (pictures 149-174 s).
In the close pictures the pin runs down the END FACE of the bar's cap: the hinge is the bar's own axis (left-right), so toward us / away are the only directions, right and left are none.
**Changed.** Depth touch 1.2 cm higher (z +.024, on the free part of the pin in all four kitchens) and only after the hand has settled to 5 mm (it swings +-3 cm in height after the way in).
**Expect.** Touch at y about -.012 .. +.01, finger end at y > .06, hand not pushed aside when the finger bends, 40 N+.

## Scene 6, wake 4, t = 240 s
**Seen.** faucet_hook 195.8-216.6 s: depth touch now right, but the goal y .048 (world .025) was at the arm's limit: the hand swung up to z .09 and then sat .04-.07 too high, right over the pin; it bent and pulled in free air (< 1 N).
**Concluded.** For the sideways hook the finger's JOINT has to get behind the pin, that is 1-2 cm more than this arm has. Bent downward from above ("beak") the same reach suffices, the pin's top then sits right at the joint (lever 1-1.5 cm instead of 4, so the finger can hold 90 N) and I pull at the pin's very top, where the lever about the hinge is longest.
**Changed.** faucet_beak first: goal within reach, small bow, goes in 1.6 cm above the felt top, x centred on the pin after the side touch, weight 6 cm back during the pull, up to 60 N.
**Expect.** Pull of 30-50 N at 5 cm = 1.5-2.5 Nm toward us: the pin moves, or toward us is an end stop here.

## Scene 6, wake 5, t = 300 s
**Seen.** faucet_beak 277-299 s. All three touches good. On the way behind the pin (290.8 s on) the tip stopped 3-4 cm short of its goal and swung up 5 cm, with only 3 N at the hand. The joints say why: the arm's joints follow their commands to .02 rad, but waist roll and pitch stay .06 rad behind, and both motors need 9 Nm LESS than the weight of the trunk asks for. Something carries the trunk.
**Concluded.** The robot lies with the right side of its chest on the worktop's front edge (chest point .64 m in x, .89-.93 m high; edge measured earlier: .58 m in front of the tap, .92 m high). It is not the arm that is too short and not a wall: the bent waist (pitch .48, turned 1.2 rad to the left) puts the chest on the edge, the edge lifts the trunk and shoves the pelvis back (.71 -> .76). This explains "at the arm's limit" in scenes 3, 5 and 6, incl. the hook of wake 4 (there I called it reach). Wrong before.
**Changed.** faucet_beak and faucet_tip: waist pitch at most .12 (key tilt), turn up to 1.4 instead: chest upright, arm straight. Offline this reaches 7 cm behind the front of the pin with the pelvis .73 m away. Beak: goes in 2 cm above the pin's top, 7 cm deep, then down 1 cm, then pulls.
**Expect.** Waist tracks its command, pelvis stays at about -.72, the bent finger really behind the pin: pull > 20 N.

## Scene 6, wake 6, t = 360 s
**Seen.** faucet_beak 338.9 s; at 342.415 s, hand still above the worktop with < 3 N, the whole body jumped (waist -.28 -> -1.12 rad in one tick) and fell away from the counter: a penetration rescue. The working arm touched nothing. But the IDLE left arm carried 5 Nm at shoulder roll and yaw from 341.8 s on without moving: its hand was at .64 m, z .55, i.e. pressed into the cabinet front (.67) because step 2 turns the trunk .3 rad to the right and tips it back, which swings the idle hand 11 cm forward. The same 5 Nm are there in the wake 5 try (280.3 s), which had luck.
**Concluded.** The idle hand is the danger, not the working one. Probably also behind some earlier rescues I blamed on the forearm (cannot check: those bodies' logs of scene 1-3 I read only for the right arm).
**Changed.** New idle pose 'aft' (elbow .6 instead of .1: hand 14 cm further back), used by all faucet skills. Beak otherwise unchanged: its reach fix is still untested.
**Expect.** Left arm < 1 Nm, no jump, then the test of wake 5's expectation.
