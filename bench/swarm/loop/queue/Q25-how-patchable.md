# Q25: how patchable is a body?

**Track** `robo12`, bodies from versions 3 and 4. **Why** The repository's design principle asks for bodies that a coding agent can read and adapt in minutes, without breaking what already works. The loop only measures scores, so nothing so far rewards that. A first hint that the two differ:
Q12's evolved rhythm scores 0.96 on version 3 and 0.08 once motors and senses lag, while the walker grown from notes, never tuned, scores 0.94 and 0.75.

**The measure.** Give a fresh agent a body, one failing event log and 15 minutes. Afterwards count:
- **repair:** how much of the lost score came back, on fresh trials of the failing case;
- **harm:** the largest loss on any case that worked before;
- **cost:** minutes, tokens, practice trials, lines changed and files touched.

**Do.**
1. Write four new faults that no body has met and no card describes, each from a real robot's life. For example: one joint's encoder reads 5 degrees off after a fall, one motor gets hot and weakens over 20 s, the battery sags, a foot loses its grip pad. Seal them in the plan
   with their sizes. The agent sees the failing log and never the fault's name or code.
2. Bodies, all walkers with the same senses: Q12's rhythm, Q03's planner, and a third that you build first from Q03's: **the same behaviour cut into small parts** with a declared purpose, inputs, entry and exit conditions, and a check each (`expect`, `void`, `until`, `hold`, as in `embody.py`).
   Show that the third scores the same as the second before going on.
3. Three fresh agents (Opus 5.6, medium) per body and fault: 36 repairs. Same prompt, same clock, no loop folder in reach.
4. Main test, decided in the plan: repair minus harm, small parts against the same body in one piece, paired by fault.
5. Then let one agent fix all four faults one after the other in the same body. Does the fourth patch cost more than the first?

**Watch for** a body that is patched easily because it was weak: report the score before the fault, too.

**Hand in** the script, so that every future champion can be given a patchability figure beside its score, all patches as diffs, the best patched body, and cards that say what made a body easy or hard to change. If it works, propose how the board should show it.
