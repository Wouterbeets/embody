# Q04: showing and telling

**The idea.** You can teach this robot the way you teach a person: move its arm into place while saying "shift your weight back" and "make sure
to squat". The model in the slow loop turns that into code or a better search, and training gets out of the hole it was stuck in. Test it.

**World.** Build `kit/lowrack/` on `kit/g1floor/world.py`: the G1 starts standing in front of a low dishwasher rack and must bring one hand to a point 0.25 to 0.45 m
high and 0.40 to 0.60 m in front of its ankles, hold it within 4 cm for one second, and stand up again. Rack height, distance, side, a 0 to 2 kg weight in the
hand and floor friction vary by seed. Score per trial: 0.5 for reach and hold, 0.5 for standing again, with partial credit for distance. Falling scores zero.

**The hole.** From an upright start, bending at the waist gets the hand closer at once and then tips the robot over. Squatting with the hips back looks worse first.
Show that the uncoached search really gets stuck there before testing the cure. If it doesn't, say so and make the task harder once.

**The search.** The same optimiser for every arm (for example CMA-ES over 3 to 5 whole-body key poses, on top of the champion's balance or a plain PD stand) with the same number of simulated episodes.

| Arm | Extra |
|---|---|
| alone | nothing |
| shown | two arm key poses, as a hand guiding the arm would leave them: joint angles of one arm only, 3 degrees of noise, legs not shown |
| told | "Squat, don't bend. Push your hips back. Keep your weight on your heels while you reach." |
| shown and told | both |
| told wrong | "Lock your knees and bend at the waist." |

Write the lesson down before any arm runs. For the arms with words, a fresh Opus 5.6 subagent at medium effort turns the words into search terms (starting pose, reward
terms or limits) without seeing the task's score. Use at least five of them per arm, because one lucky reading proves nothing. In `shown`, code adds the poses with no mind involved.

**Measure** success on 100 fresh trials against episodes spent, at 5 budgets. Report every replicate. `told wrong` shows whether the robot can recover from bad advice.

**Hand in** also a short clip of the stuck solution next to the coached one (`MUJOCO_GL=egl`, needs `apt-get install libegl1`).
