# Q33: do the notes survive a change of robot?

**Track** none; a changed copy of `robo12`. **Why** Q21 settled that notes help: 0.81 against 0.55, 8 bodies against 8, p = 0.0002, and 0.93 once they were distilled again. But they describe one robot in one world, and the third notes are close to a blueprint in words. A person who writes notes wants them to help with the next robot, too.

**Rules.** Don't read `kit/robo12rough/unlisted.py` or `tests/test_unlisted.py`.

**Do.**
1. **Another robot.** Write a variant of the walker that breaks the notes' numbers and not their ideas: thighs 20% longer and shins 10% shorter, 35% heavier, feet a third shorter, weaker ankles, ankle roll joints with less travel, another order of the joints in the message. Motors and senses lag as in version 4, level ground.
   Q21's best body must fail on it, and a hand-corrected copy of that body must show that good scores are possible. Freeze both facts in the plan.
2. Four arms, 8 bodies each, 60 trials and 40 minutes per body, isolation as in Q21:
   - **cold:** the new robot's interface only;
   - **notes:** the same and Q21's third notes, unchanged, with one line that says they come from another robot;
   - **notes and code:** the same and Q21's `candidate/`;
   - **small mind:** the notes arm with a smaller model (Haiku 5.5 at medium effort). It asks whether good notes replace a stronger mind; compare it with cold.
3. **Main test:** notes against cold. Second: code against notes, because old code may now mislead. Rule for both before the first body.
4. Which cards helped, which misled? Ask every builder, and mark in the notes what is about any legged robot and what is about this one.
5. **Notes that travel.** Write fourth notes from both robots: principles first, numbers as ratios of leg length, weight and foot length, and a section "measure this first on a new robot". Grow 4 bodies from them on a third robot, changed again, beside 4 from the third notes.

**Report** bodies, medians, falls, tokens and minutes, first trial at 0.8. Hand in the notes that travel as a file others can use, the best body, and cards.
