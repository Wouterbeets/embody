# Clashes, written down before they are resolved

"Text" is what a three-way merge stops at. "Silent" merges cleanly and is wrong or doubtful anyway.

| # | Parts | Where | Kind | What | Way out |
|---|---|---|---|---|---|
| 1 | button, drawer | `tasks.py` `_seen`, the gate on a sighting's place | text | the button gives each task its own height range; the drawer lets a sighting through for a second target | both: the drawer's branch first, then the gate with the button's range |
| 2 | button, drawer | `tasks.py` `_begin`, the start of a reach | text | the button hands the servo its touch hook; the drawer eases the skill, nudges the frame and opens a ledger | both |
| 3 | button, drawer | `_begin`, `self.frame` | silent | the drawer notes the frame before the button moves it to a fresher sighting | harmless while the drawer's rule leaves the button alone; matters when it is extended |
| 4 | button, cabinet | `KEYS`, the list of step keys | text | each adds its own | union |
| 5 | button, cabinet | `manip.py` `_next` and the step table | text | button: `then`; cabinet: about ten step kinds | both, `then` before the cabinet's own jump |
| 6 | button, cabinet | `_bet`, the time a reach may take | text | the button adds `extra`, the cabinet counts `drag` tries | sum |
| 7 | drawer, cabinet | two memories of failure | silent | the drawer strikes motions in `rethink.py`; the cabinet halves a motion's worth per miss in `missed` | keep both; no task has both |
| 8 | drawer, cabinet | `_seen`, the skips before a sighting is weighed | text | both add one at the same line | both |
| 9 | button, cabinet | `tasks.py`, new helpers at the same place | text | `_button` and `_partner` | both |
| 10 | drawer, knob repair | `drawer_rim`, a skill with one name in two bodies | not joined | two threads found the same grip over the drawer's edge | took Q20's; later its author joined the two, and that version went in |
| 11 | cabinet, microwave door | `self.missed`, set up on one line | text | this round's own extension lets the button and the microwave door count misses too; a later cabinet version adds `half` beside it | both, by hand (1 minute) |
| 12 | drawer (second version), all hands | `manip.py` `Hand.command`, a thumb turned sideways is no longer mirrored | silent | it would change every grip of the right hand that turns the thumb sideways | none does but the drawer's own; nothing to settle |

4 to 7 were read off the cabinet's unfinished version; the merge then stopped at 4, 5, 8 and 9 and nowhere else. 6 merged by itself, correctly.

**What it cost.** Button with drawer: 2 places to settle, about 2 minutes. Cabinet: 4 places, about 4 minutes, mostly for a script (`tools/join.py`) that does it again when a part changes. `skills.json` never
clashed, for each repair rewrote its own task only. Tokens were not metered per clash; the merge took a handful of tool calls out of this round's hundred or so. Reading the three patches took longer than joining them.
