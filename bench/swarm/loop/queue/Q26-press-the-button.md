# Q26: find and press the microwave's start button

**Why.** TurnOnMicrowave held in 6 of 11 trials. The hand goes where the eye says; the eye is off.

**What goes wrong** (true button places logged by `tools/watch.py`)
- Sideways error of 2 to 12 cm (kitchens 34 and 40). Every hold came with 1.2 cm or less.
- Each retry aims at nearly the same wrong place. Kitchen 34 was won after eight misses, by chance.
- Kitchen 13: the eye settles on a point 64 cm to the side and 46 cm too high, and the robot walks into the counter 12 to 16 times.
- Kitchen 40: the button is at 1.51 m, and the reach tips the robot within 3 seconds.

**Try, one at a time.** Search sideways in 1.5 cm steps from the point the finger touched. Accept a button only where it fits the microwave's own handle and front.
Drop an anchor after two blocked walks. For high buttons, stand closer and taller before reaching.

**Target.** 8 of 10 practice trials held in kitchens you haven't tuned on. OpenMicrowave shares the high reach: kitchen 40 missed both trials by tipping.

**Rules.** Practise only in the kitchen track's practice pool (`PRACTICE` in `kit/kitchen/play.py`). Never load kitchens 15, 17, 21, 23, 27, 29, 33, 35, 39, 41, 45, 47, 51, 53, 57 or 59, where exams are held, nor 6, 12, ..., 60, which are held out.
Start from the champion of the `kitchen` track. Keep the change a small part of its own, so that it can be merged with Q18's cabinet and Q20's habit of trying something else. Play every practice trial twice. Hand in `candidate/`, a report and cards.
