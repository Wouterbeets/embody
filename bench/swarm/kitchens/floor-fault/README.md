# The floor fault above kitchen 10

**What is wrong.** RoboCasa's kitchen floor is a slab 40 mm thick, and a hard landing can push a foot through it. The published harness therefore thickens the floor to 1 m, tells its clip guard to ignore the floor, and uses the floor when it looks for an open place to put the robot down. It finds the floor by name, `floor_room_main`. Kitchens 1 to 10 use that name. Kitchens 11 to 60 call their floors `floor_1_room_main`, `floor_2_room_main` and so on, so there:

- the floor stays thin and the feet sink in;
- the clip guard treats the floor as furniture, so standing on it can count as being stuck, and the guard resets the robot;
- the search for open floor counts the floor itself as an obstacle.

The same test is in `kit/floor.py`, `kit/spawn.py` and `observe_world.py` in `bench/kitchen60/harness/fresh60`, and in the `bench/kitchen42` harnesses.

**The fix.** Accept any name that matches `floor_(\d+_)?room_main`. `setup/visit.py` applies it when it loads the three files, so the published harness stays as it was. In kitchens 1 to 10 it matches exactly the same floor as before. `--floor asis` turns it off.

**What it does.** In Kitchen 54 the unchanged champion fell twice and was reset by the guard in its first 20 simulated seconds with the published floor ([receipt](k54-asis-1.json)). That is one short visit. With the fix it held its first task inside 20 seconds, without a fall.

**Did it affect the recorded Kitchen 54 runs?** Probably, but the records do not settle it.

- The layout file for Kitchen 54 uses the unrecognised name, so a run with the published harness had the thin floor and the confused guard. Kitchen 11 did too.
- Both recorded Kitchen 54 visits had 2 falls, with 6 and 61 invalid ticks ([visit 1](../../../kitchen60/runs/2-unknown-k54/run1_receipt.json), [visit 2](../../../kitchen60/runs/2-unknown-k54/run2_receipt.json)). The table in `bench/kitchen60/README.md` says visit 1 had 0 falls and 0 invalid ticks, and visit 2 had 0 invalid ticks; the receipts are right. Kitchen 11 had the most invalid ticks of the overnight runs, 96.
- Against that, both visits held the first task within 24 seconds, while the body falls almost at once here with the published floor. The receipts do not say when the falls happened, and neither the simulator version nor the contact logs were kept.

So the recorded holds stand as what happened, but their falls and times should not be compared with visits on the corrected floor.
