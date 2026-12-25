# Q18: open every wall cabinet

**Partial: stopped early at the owner's request.** The final body opens more cabinets than the champion. Whether that holds in scenes nobody looked at, and whether the
other seven tasks still work, was **not tested**. Do not merge it before the second check.

| Cabinet held, scene 1377, cap 150 s | Unchanged champion | First finished body | **Final body (`candidate/`)** |
|---|---|---|---|
| Set A, 12 kitchens used for tuning | 3 of 11 (kitchen 40 gave no result) | 9 of 12 | **9 of 12** |
| Set B, 12 fresh kitchens | 4 of 12 | 5 of 12 | **8 of 12**, but see below |
| Visits with a fall, A / B | 1 / 2 | 0 / 1 | 0 / 2 |

- **Set B is no longer clean for the final body.** Both late fixes came from looking at the first body's misses there. Its clean figure is the first body's 5 of 12.
- Two doors I had not looked at (a layout with another kitchen's style, scene 3000) both opened, in 50 and 52 s. An earlier joined body, which carried the first finished body, missed both.
- The first finished body also played set A's second scene (1378): 9 of 12, no falls. The final body has one visit per scene, not the two the brief asks for.
- The target was 10 of 12 and no new falls. **Not met:** 9 of 12 where it was tuned, 8 of 12 where it mostly was not.
- Every start was checked with Q34's `starts.py`: 47 of 48 are sound. Only kitchen 46, scene 1378 is not, and no score here uses it.
- Raw rows are in [`results/`](results), one file per body and set. Names starting with `second-body` are the first finished body.

## What works
1. **Pull the lower edge, not the handle.** A finger feels the door's front, goes under the free edge, presses up and draws the door by friction.
2. **Hook quickly.** At 24 degrees the hand drops, goes in behind the door and comes up within half a second, then sweeps it wide.
3. **Know which door is done**, tuck the first arm before the second pull, and push a half-open door on.
4. **Late fixes.** The edge may lie up to 10 cm higher than expected (low round knobs), and the pull goes to 24 degrees instead of 19 (wide doors).

## What failed
- Pinching the handle, pressing harder, and opening the second door from inside: each has a card. Four spare motions won nothing and were removed; one had caused a fall.
- Kitchens 22 and 52: the finger slides off at 9 to 16 degrees. Kitchen 50: one door ends at 79 of the 81 degrees needed. Kitchen 31: one door opens, the other does not; the champion opened both.
- Falls: in kitchen 16 every body, the champion too, falls at 6 s while walking. In 50 the final body was thrown by a sudden contact force of over 100,000 N, whose cause is open ([card](cards/some-falls-are-thrown.md)).

## What next
1. Play the final body in scene 1378 on both sets, and the champion on set B's.
2. Play the other seven tasks in kitchens 20, 34 and 40, and compare with the Q13 results. **Nothing here shows they still work.** The changes are in the shared `manip.py` and `tasks.py`.
3. **Change first:** where the finger pulls. Q34 reports that 5 cm from the handle instead of 9 opened doors that slipped; its body starts from this one. If you change it, check wide doors again (26), which now open.
4. Carry the depth felt in the first pull into the later motions; they still use the unfelt one.
5. The sink tap was not started.

## Numbers found by trial
| Name | Value | Range that still worked |
|---|---|---|
| pull before the hook, `deg` | 24 degrees | 24 in all; 19 fails on wide doors, above 24 untried |
| `HIGH_EDGE` | 0.10 m | only 0.10 tried |
| press, `push` | 24 N | 24 and 30 in one door |
| pull as a share of the press, `haul` | 0.55 | 0.50 to 0.55 |
| hook, down + in + up | 0.12 + 0.22 + 0.15 s | 1.4 s in all is too slow on doors that swing shut |
