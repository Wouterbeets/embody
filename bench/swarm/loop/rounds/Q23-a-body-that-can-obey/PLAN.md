# Q23 plan: a body that can do what it is told

**Question.** In Q16 readers understood "come in from the side", and the robot still did no better. Was it the sentence or the body? Here the same robot
gets a body that is steered by hand positions. Written and pushed before any reading was made and before any search below.

**The body** (`steer.py`). The search sets a waypoint for the hand (cm back, out, up from the point), for the handle two moves after arriving, how far the
knees like to bend, and three times. A whole-body solver finds legs, waist and arm for each position with the weight over the feet. A hand servo and an ankle
reflex work while it moves. It is told nothing about the hidden facts. Trials last 9.3 s; Q16's rack trials lasted 8 s.

**Checked by hand** (24 practice trials). Knee robot 16. Rack: straight in 0, from the side 9 to 13. Strict rack: 0 and 10 to 14. Handle: pull only 0, down then pull 5 or 6.
So hand-made paths work in all three worlds. The knee robot is not searched here: its fact is about the legs, not the hand.

**A stricter rack, and why.** In two practice searches on Q16's rack, the untaught search found the side by itself within 240 and 480 episodes, and reached 32 and 28 of 40. The brief says: then make
the fact harder, not the body worse. The strict rack judges the hand from 14 cm out (was 10) and wants it within 32 degrees of dead sideways (was 46). Untaught practice searches there
found it once in two, by 480 episodes. So the end of a search may say little, and question 1 is asked over the whole search.

**Groups.** Eight searches each, 960 episodes, the same search and dice as Q16 (seeds 100 to 107). Fresh trials are 100 per check, at 240, 480 and 960 episodes.

| World | Groups |
|---|---|
| strict rack | alone, own, told, false, turns |
| handle | alone, own, told, false, turns |
| Q16's rack | own, told |
| moved strict rack: 10 cm further, 20 cm higher | own, told, card |

- `alone`: nothing. `own`: a fresh reader, no teacher. `told`: a fresh reader and Q16's sentence. `false`: Q16's false sentence.
- `turns`: `told`, and at 240, 480 and 720 episodes a teacher watches the latest 96 trials and says one more thing. The three follow-ups per world, the failure each answers and the rule that picks
  (the most common failure not answered yet, if at least 5% of trials were lost to it) are in `teach.py`. A fresh reader turns it into settings. The reader sees no log, only the sentences, the last settings and the current motion.
- `card`: a fresh reader gets a card with the sentence and the final motion of `told` search r on the strict rack, and hears that the rack has moved.
- The rack's notes are the same for all rack worlds, so one set of readings serves them. Fresh Opus 5.6 readers, medium effort, who see only their note. Nothing is repaired unless it can't be parsed.
- Left out, against the brief: the joint-angle body is not run again. Q16's five searches per group on its own rack stand next to `own` and `told` here, without a test.

**The rule for calling it.** Exact two-sided permutation tests, eight against eight, shuffled only within a world. Three questions, so p < 0.0167 each, and a difference of at least 10 successes in 100.
1. **Does the sentence help a body that can obey?** Strict rack, `told` against `own`, successes averaged over the three checks.
2. **Do four sentences beat one?** `turns` against `told` at 960 episodes, strict rack and handle together.
3. **Does the lesson carry over?** Moved rack, `card` against `told`, averaged over the three checks.

Behind by as much means it hurts. Anything else: not shown. No searches are added. All else is reported without a verdict, including the end of the search alone, and how many episodes a sentence saved
(what `own` has used at 960, less what `told` needed to reach that mean).

**Known limits.** `turns` also restarts the search with a fresh step size at each correction. The follow-ups were written by us, who know the facts. `told` on the moved rack starts from the sentence only, `card` also from a motion:
question 3 asks what the whole card is worth.

**Guesses.** 1: yes, mostly early. 2: no on the rack, maybe on the handle. 3: yes, early.

**Repairs after the start.** `run.py` could not find `climb.py` on a fresh machine: one import line added, before any search had run. No search or score changes.
