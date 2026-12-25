# Q31: the planner learns about hills

**Track** `robo12-v5`. **Why** The champion scores 0.418 there against 0.95 on level ground. Slope costs it most: 0.60 below 1 degree, 0.41 from 1 to 4, 0.29 above 4. It believes the ground is level: footholds, the friction it asks for and the height it holds are all reckoned from a flat floor.

**Rules.** Don't read `kit/robo12rough/unlisted.py` or `tests/test_unlisted.py`; exams hold troubles that practice never shows. Practice seeds only.

**Start from** the champion (`78a31f52640d3ddb`, Q22's folder has its search and its table of numbers). Read the `robo12` cards, `slopes-cost-the-planner-most` and `height-field-drops-the-heel` first.

**Do.**
1. Bring the ground into the compiled loop and check it against the kit trial by trial, contact solver included.
2. **Feel the ground.** Estimate its slope from where the feet landed and how the soles lie. Show the error in degrees on 40 trials before using it.
3. Use it in one place at a time, and keep each as a small part that can be switched off: footholds and swing height, contact normals and friction limits in the solver, the height and lean of the trunk, speed up and down hill. Report what each is worth.
4. Edges: lift the foot higher after a stubbed toe, and accept early or late contact. An edge costs 0.09 today.
5. Only then search the numbers again, with ground, delays and all families in the search, and prices under the guards.
6. Full marks need 3.5 m/s. Say what limits the speed once hills are solved: torque, step length or flight.

**Watch for** a gain on level ground that hides a loss on steep ground: report the score by slope, below 1, 1 to 4 and above 4 degrees.

**Target.** +0.15 over the champion on 160 fresh practice trials, no family worse, inside the ceilings. Hand in `candidate/`, tools, report and cards. Don't freeze an exam.
