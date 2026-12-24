# Q21: do notes compound? Enough bodies to know

**Track** `robo12-v3`, practice trials only. **Why** Q03 found a lean and no proof. With eleven thin cards, fresh minds built worse bodies than minds with nothing (0.83 against 0.88). With twenty-one richer cards they built better ones (0.90
against 0.84), and one of them the best of all 24. Four bodies per arm could only have shown a gap of 0.15.

**Start from** `rounds/Q03-do-notes-compound`: its prompt, interface, notes, isolation (`grow.py`) and scoring. Change only what is listed here, and write the plan before the first body.

**Do.**
1. Three arms, 8 new bodies each, 60 practice trials and 40 minutes per body, same mind and effort as Q03:
   - **cold:** interface only;
   - **notes:** the interface and Q03's second notes, word for word;
   - **patch:** the same notes and the code of Q03's `candidate/`.
2. Tell every builder the true score of `robo12-v3`, including what sliding costs and the ceilings.
3. Grow the arms mixed, never one after the other. Record every file opened, as Q03 did from its fourth wave on.
4. Score all bodies on 72 fresh trials each, the same for all, with the champion beside them.
5. **Main test:** notes against cold, exact permutation test on the 8 + 8 body means. Pooling with Q03 is a second look, not the main result, because the score changed.
6. Then one more generation: distil the two best bodies of any arm and grow 4 bodies from the third notes.

**Report** medians and every body, falls, slide, tokens and minutes per mind, how many trials it took to reach 0.8, and which cards the builders say they used or found wrong.

**Watch for** the model-based walker being copied from the notes so closely that the notes are code in prose. Say how alike the bodies are.

**Hand in** all bodies, the best as `candidate/`, the third notes, and cards. If the machine can't grow 24 bodies in four hours, ask for a second machine rather than cutting an arm.
