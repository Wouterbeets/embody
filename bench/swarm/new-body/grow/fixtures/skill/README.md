# Open and close a drawer (form of grow/nav-tasks/SKILL-FORM.md)

`fixtures.py`, class `Fixtures`: plans `open_drawer` and `close_drawer`, on `arms.py` and `hands.py` of the merged body, unchanged. `works.diff` is
against `grow/nav-tasks/body/works.py` of 25 December, 01:21 UTC: a drawer up to 0.65 m aside counts after the first view, one more than 1.05 m from
where the robot lay is a neighbour's, two views look into the corner, and the body stays turned when the opened drawer comes to its line.

- Start: standing on planted feet at `STANCE`, to about 4 cm, hands beside the hips and empty, the place right to about 3 cm.
- End: standing on the same feet with the hand still out and empty; works.py brings the arm home.

| phase | promise | if it is missed |
|---|---|---|
| raise | the hand is where it was sent, before the bar | the try ends, the other hand is next |
| touch | bar or front stop the hand | next of `OFFSETS` |
| grip | the fingers press on something | noted only: a thin bar looks like nothing |
| pull | the drawer comes with the hand | over its front |
| over | bent fingers stand behind the front | noted only: the drag often works all the same |
| drag | the drawer comes by its front | next of `OFFSETS`, softly, so that a half-open drawer is not shut again |
| aim, push, stay | (closing) fingers before the front; shut; stays shut | the try ends, `under` 8 cm is next |

What to change for what you see: slips at once on a small knob → `OFFSETS`; hand stopped on its way up → `STANCE` or the other hand;
drag misses → `behind` and `deep` of `_over`; a retry shuts the drawer → `SOFT`; wrist twisted → `tilt`.

Test, about a minute, 8 to 11 GB free (`JOBS=2` for less): `KITCHEN=<kit>/kitchen python test/test_drawers.py BODY` (names of cases after it run only those).

Known: `open` beyond 1 is normal, the drawers go further than the task asks. Kitchen 22 cannot be opened, its front is built 1 cm into the side wall.
`deep` is 7.5 cm because of a simulator fault: at 5 cm the upper finger link met the front's edge and MuJoCo's solver blew up; the runner then sets the
standing robot 19 cm lower ("invalid" ticks) and it may fall. If you see many invalid ticks, look for a touch like that.
