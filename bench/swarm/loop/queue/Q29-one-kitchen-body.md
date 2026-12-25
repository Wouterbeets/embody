# Q29: three repairs, one kitchen body

**Track** `kitchen`. **Why** Three threads repaired the same champion at the same time, each in its own copy: the microwave button (Q26), noticing that a drawer move fails (Q20) and the wall cabinet (Q18). An exam takes one body. It is also a test of the repository's principle: how much work is it to join three patches?

**Start from** champion `3e9b927f` and the three `candidate/` folders. Q26 and Q20 are ready or nearly so; begin with those two and add the cabinet when Q18 hands in.

**Do.**
1. List what each patch touches: files, functions, skills, and every shared constant or state. Write down each clash before resolving any.
2. Merge one patch at a time. After each, play the scenes that patch was built for, and the scenes of those already in: 6 scenes each, twice. A patch that loses more than one play against its own author's result isn't merged yet.
3. Carry over what helps elsewhere: Q20's sense of an attempt's outcome and "two failures, then something else" should cover cabinet, button, faucet and microwave door, too, where they don't already. Q26 suspects that the arm meets the fridge at the microwave door in kitchen 40 as well.
4. Then all 8 tasks in 6 practice kitchens that none of the three tuned in, beside the champion: 48 pairs. Practice pool only; the exam kitchens and the ten held-out ones stay closed.
5. Look at every task the champion holds and the merged body misses.

**Hand in** `candidate/`, a table of clashes with minutes and tokens spent on each, a report and cards. Don't freeze an exam: tell the loop's thread, which will ask for the machines.
