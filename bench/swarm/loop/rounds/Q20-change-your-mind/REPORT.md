# Q20: notice that it isn't working

**Result.** The new body finishes 27 of 32 trials on stuck scenes, where the champion finishes 2. Most of the gain comes from feeling what an attempt did (19 of 32 on its own);
a short rule that changes the approach adds the rest. A mind asked live finishes 22, with or without the list of failed attempts.
On new drawers the rule alone was weaker (5 of 8), so the body handed in is a join with another repair: it opened all 16 new drawers, 8 of them tried only after the join was finished.

A scene is stuck when the unchanged champion did not finish it in 150 simulated seconds. Sixteen were found in the practice pool: 15 drawers
and one tap. Fourteen of the drawers are practice layouts dressed in the one style with small round knobs, which the champion was known to miss. That set was fixed by the champion's first trial, so its second trial is the fair one: 2 of 16.

| On the 16 stuck scenes, two trials each | Held | Median s when held | Attempts per trial | Same failure repeated, per trial | First change at attempt | Falls |
|---|---|---|---|---|---|---|
| New body, rule | **27 of 32** | 31 | 4.3 | 0.1 | 3.0 | 0 |
| New body, live mind with the list of attempts | 22 of 32 | 27 | 6.1 | 0.7 | 6.0 | 1 |
| New body, live mind without the list | 22 of 32 | 32 | 6.1 | 1.7 | 10.4 | 1 |
| New body, feels the outcome but keeps its approach | 19 of 32 | 32 | 7.2 | 3.3 | never | 0 |
| Champion, unchanged | 2 of 32 | 63 | 8.7 | 4.7 | never | 1 |
| Skipping: leave after two equal failures, come back later | 2 of 16 | | | | | |

Skipping is worked out from the champion's two rounds and was not played as one visit. It gives back about 72 of the 150 seconds per stuck task, for other tasks, and does not open drawers.

**Nothing broke.** All 8 tasks in kitchens 3, 19 and 49, one trial each: new body 21 of 24, champion 20 of 24. The new body missed the microwave button in kitchen 49, which the champion pressed;
repeated three times each, both pressed it every time, and the change never acts on that task. Neither body opens kitchen 19's microwave; both fall there (new body 5 times, champion 2).
Scenes the champion holds: the new body holds three drawer scenes in 6 of 6 trials and four taps in 8 of 8. Two more taps are hit and miss for both. Kitchen 38: new body 3 of 6, champion 3 of 5.
Kitchen 13: 2 of 6 and 1 of 6. On those two the new body fell 5 times and the champion twice. So the rule shows no gain on taps and perhaps more falls, and **it is switched off for taps in `candidate/`**: on taps that body acts like the champion.
All numbers above were measured with the rule on for both.

## Afterwards: compared and joined with the live mind's body
`bench/swarm/kitchens/knob-mind` holds another repair of the same fault, made by a live mind. Both were run on drawers with round knobs that neither was tuned on.

| Practice drawers, cap 150 s | Rule (table above) | Live mind's body | Joined |
|---|---|---|---|
| First 8: layouts 4, 7, 9, 11, 22, 25 with the known knob, 52 and 55 with their own | 5 of 8 | 7 of 8 | 8 of 8, median 25 s (built after seeing the rule fail in 4 and 11) |
| Next 8, first trial: layouts 13, 32, 37, 44, 46, 50, 56, 58 with the known knob | not run | 8 of 8, median 31 s | **8 of 8, median 25 s** |
| Next 8, second trial | not run | 8 of 8, median 33 s | **8 of 8**, median 25 s |
| Hard old scenes: 8, 14, 28, 31, 34, 38 | 9 of 12 | 4 of 6 | 5 of 6 |

The rule's weakness showed on new drawers. After a short gain the drawer rolls shut, the eye still believes it ajar, and the next reach is 3 cm off. After four changes of aim it then left the right drawer for a neighbour (kitchens 4 and 11).
The live mind's body has a pinch that comes with the thumb from below and holds these knobs, but it never notices a wrong drawer (kitchen 25). **`candidate/` is now the join:** the rule, the other body's pinch, a return to the
first aim after a drawer has rolled shut, and no leaving of a drawer that has given way unless it stands open and the task still runs.
It had no fall in 32 drawer trials (the live mind's body 3 in 30). Second trials of the join end within a second of the first, so count drawers, not trials. Kitchen 28 stays unsolved. The champion ran on only three of the new drawers and opened one. The rows further up are of the rule before the join.
A bar-handle drawer in kitchens 3 and 19 and the tap in kitchen 16 still work with the join; the other tasks were not run again with it.

## What changed in the body
1. **Outcome.** The downward load in the hand says when the knob slipped out and how far the drawer came by then, within about 1 cm. Each attempt gets one word: air, early, loose, short, part, met or tipped.
2. **What follows from it.** Open 10 cm or more: hook the fingers over the top edge and finish. A short gain: same motion again. No movement twice: change crouch or aim. Open past 36 cm and the task still running: wrong drawer, take the next nearest.
3. It can act on drawers and taps, and is switched on for drawers only (`outcome.py`, `rethink.py`, 73 lines in `tasks.py`, 6 in `vision.py`, one motion in `skills.json`), so cabinet work can be merged beside it. `rethink.json` holds the mode: `rule`, `sense` or `mind`.

## Changing its mind too soon
It rarely does. A motion that failed twice without moving anything worked on a later try once in 128 pulls. After a small gain the same motion worked in 33 of 49 pulls, so there the body
repeats it instead of changing. In the 32 trials of the rule it struck one motion that later brought a drawer along, and never left the right drawer for another.

## What failed and why
- **Kitchen 28** (0 held by any version): the body starts beside the wrong cupboard. The rule moves on to a second drawer, which is the one below the right one. The mind saw from the picture that it stood at cupboard doors. Its second answer in the
  second trial named the right drawer, 10 seconds before time ran out.
- **Tap in kitchen 40** (0 held): the lever moves and never far enough. The hand has no feel for how far a lever turned, so every try reads "met".
- **Kitchen 14**: the champion pulls the neighbour. The new body notices, and has time for the right drawer in only one of two trials.
- **The mind** answered "press deeper" in 22 of 28 drawer answers and never asked for a crouch, the change that opens low knobs. Without the list, 19 of 28 answers told it to
  pinch first, which worked in 3 of 256 pulls. The list changed the advice and not the score.
- Tried and dropped: a slower pull, pressing 2 cm further down, tilting the hand, a second pull at the same knob without feeling for it.

## Limits
Most scenes share that one knob, and fourteen versions of the body were tuned on these same scenes, so expect less in new kitchens, and a smaller gap to the mind, which was not tuned. The body
has not been in any exam or held-out kitchen. Two trials of a scene are not fully independent: of the 43 pairs held twice, 9 ended at the same moment. Answers of the mind took effect 30 simulated seconds after the question, which costs it about three attempts each time.

## Next
Score the joined body in the exam kitchens. After that: a sense for how far a tap lever has turned, and choosing the drawer from the words of the task ("the left drawer"), which the kitchens 14 and 28 both need.
