# Q05: reflexes for a slippery floor

**Track** `g1-floor`. **Why** The champion's networks move to this robot unchanged and score 0.87, but `slippery` is its worst family (0.80 on 8 trials) and holds most of its falls.

**Known.** Three ideas have been tried. Limiting how fast commands change lost 0.024. An integral correction of the velocity lost 0.012, most of it when slipping. Slowing down
when loaded feet slide cut falls from 19 to 8 in 12 slippery trials but left the score unchanged, because it also walks slower.
Loaded-foot sliding speed, averaged over a second, separates the families well: about 0.02 to 0.04 m/s normally, 0.1 to 0.5 on a bad floor.

**Do.** Leave the networks alone. Work on the code around them: slow down only while slip is rising, shorten steps through the gait clock, lower the hips (`dh`, trained to -0.25 m), catch a slide with
the arms, hand over from getting up to walking earlier or later, and get up differently after a slip.

**Target.** +0.01 mean over all five families on 40 practice trials, with fewer falls and no family more than 0.01 worse.
