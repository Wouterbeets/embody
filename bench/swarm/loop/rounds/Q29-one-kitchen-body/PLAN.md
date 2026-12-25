# Q29 plan: three repairs, one kitchen body

Written before any trial of this round was scored. Base: champion `3e9b927f`. Parts: Q26 (microwave button), Q20 (drawer, by its rule), Q18 (wall cabinet, still being worked on).

**Order.** Button and drawer first. Then the sense of failure for the other tasks. The cabinet last, when its thread hands it in.

**Scenes per part** (six, two plays each, 150 s; the drawers of all but kitchen 43 in the style of kitchen 38, with small round knobs)

| Part | Kitchens (scene) |
|---|---|
| Drawer | 1, 16, 20, 31, 34, 43 (777) |
| Button | 13, 34, 40 (1277); 16, 38, 52 (1000) |
| Cabinet | six of its author's scenes, named before the merge is played |

A part is merged when it loses at most one play against its author's own result in the same scenes: drawer 12 of 12, button 12 of 12.

**Final comparison.** All 8 tasks in kitchens 4, 7, 22, 25, 46 and 52, scene 2000, merged body and champion, 48 pairs. None of the three tuned in them. The button was tested in 22, 25, 46 and 52
after it was frozen, in another scene; the makers of the champion worked in 4 and 7. Not loaded in this round before the merged body is frozen, apart from 52 as a check of the button.

**What would make me drop an extension** (failure sense for microwave door and button): a scene lost that the body without it holds, in more than one play.

**The other drawer repair.** A second thread taught the champion round knobs, and its body fell from 8 to 2 tasks in kitchen 36, stuck at the tap. That is not the repair merged here.
But the one merged here also changes how the tap is tried, so the tap is watched on its own.

## Frozen, before its 48 trials

The joined body is `candidate/`, `88bf8bb1ace8c95e`: Q26's hand-in, Q20's hand-in, Q18's working body of 03:05 UTC (commit 46633a4), and for the microwave door three small things: the handle's sideways
place from the eye's directions, no second step while the door is still shut, and an early touch not read as depth. The left stance beside a fridge is out. Kitchens 4, 7, 22, 25 and 46 had not been loaded
with any joined body when this was written; 52 only for the button. The champion's half of the pairs was already running, on the same scenes; none of its visits was looked into.

**Correction, 03:16 UTC, no trial of the frozen body on the 48 scenes seen yet.** This page first said that the stance was dropped for opening "1 door in 5 tries". That counted kitchen 40 only, and not its last play, which held in 43 s with the stance.
Counted in full, versions with the stance held 4 of 10 plays in kitchens 19 and 40, and the body without it 1 of 2. That does not show the stance to be worse. The frozen body stays as it is, without it; both are now played side by side in those kitchens,
and the report gives the result whichever way it falls.

**Second freeze, 03:42 UTC: `ed9b2f7f774fc326`.** With 30 of the first body's 48 trials in, Q20's thread handed in a better drawer repair (its own rule joined with the live mind's pinch, commit a0b8013). It is taken in here. No result on the 48 scenes led to it.
It changes `rethink.py`, which acts on OpenDrawer only, `drawer_pinch` in `skills.json`, and in `manip.py` three finger shapes only that motion uses and the way a thumb turned sideways is mirrored; every other shape has that angle at zero.
So the other seven tasks run the same code with the same numbers, and their 42 trials stand for this body too. OpenDrawer is played again: the six drawer scenes twice and the six of the 48.

**Last freeze, 03:50 UTC: `922fa2c52368034e`, with the stance beside a fridge.** Side by side in kitchens 40 (scenes 1000 and 1177) and 19 (scene 1000): with the stance 3 of 3 held, without it 0 of 2, the rest still running. The change acts on OpenMicrowave only,
so those six of the 48 are played again, and five scenes the champion was seen to hold (kitchens 13, 20, 28, 34 and 50, scene 1177). The first of these had been queued minutes before this note; none was in.
