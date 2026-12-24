# Q20: notice that it isn't working

**Why** On ten unseen kitchens the champion held 54 of 80 tasks. Its worst visits share one pattern: it repeats a move that keeps failing. In Kitchen 12 it pulled the neighbour of the right drawer for a whole visit, in
Kitchen 42 it missed a small round knob 58 times, in Kitchen 60 it did the same at the cabinet. Two of those visits scored 0 of 8, because everything waits for the first drawer. Read `bench/swarm/kitchens`, starting with
`k12-drawer`, and the `kitchen` cards.

**Hard rule.** Kitchens 6, 12, 18, 24, 30, 36, 42, 48, 54 and 60 are held out: read their write-ups, never load them. Q18 works on the cabinet; take the drawer, the tap and the general habit.

**Do.**
1. Find practice kitchens where a drawer has close neighbours or a small round knob, and check that the unchanged champion gets stuck there too. If none does, make the failure: shift the aim by a few centimetres.
2. Give every attempt an outcome the body can sense: did the hand touch, did the right thing move, how far. A wrong drawer that moves is a failure, and should be seen as one.
3. Compare three ways to use it, on the same scenes with the unchanged champion as the fourth:
   - **a rule:** after two attempts with the same outcome, that motion is off the list until something changes;
   - **a mind:** after two such attempts, a language model gets the attempt list, the readings and a picture, and answers with one change to aim, hand, stance or order. The body keeps moving meanwhile. Log what it was shown and what it said;
   - **skipping:** leave the task, do the next one, and come back later.
4. For the mind, also test the same calls with the attempt list removed. If that does as well, the model isn't using the history.

**Measure.** Tasks held, attempts until the first change of approach, repeats of the same failure, seconds, falls. At least 10 stuck scenes with two repeats each, then all 8 tasks in 3 other practice kitchens to show that nothing broke.

**Watch for** a body that changes its mind too soon: count the motions given up that work on another try.

**Target.** At least half of the stuck scenes solved, and none lost of those that the champion holds. Hand in the body as `candidate/`, built so that Q18's cabinet work can be merged into it.
