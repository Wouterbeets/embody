# Third plan: free requests

**Question.** A mind that has never seen this robot gets a letter (`mind.py`), a person's words and nothing else. How many requests does it fulfil, and does a
letter rewritten after watching it fail help on requests nobody has practised?

**Requests** with order, limits, things not to do, things the body cannot do, and people who change their mind halfway: `requests/practice.json` (8) and
`requests/exam.json` (6). What must be true at the end was written down with them, before any mind saw one. `judge.py` reads it off the receipt; every check must hold.

**On paper first** (`paper.py`): no physics. How long a job takes and whether the first try fails are drawn from the real outings (`outings.json`); a second try always works,
because this measures planning, not hands. Same letters, same answers as in the simulator.

**Minds:** fresh Claude agents that are told only where the letters are. Each plays several requests one after another, so it can learn the letter's ways, but gets no score.

**Steps.** 1. Practice requests, today's letter, two draws each. 2. Read the failures, change the letter (and what a step can say). 3. Exam: both letters on the six exam
requests, four draws each, new minds; the letter is not changed in between. Main number: requests fulfilled of 24 per letter. 4. A few exam requests in real kitchens.

**After practice (written before the exam).** Today's letter: 13 of 14 finished practice games fulfilled (two more broke on a helper script of the mind and were dropped). What the minds
missed was time: how long a job takes, how often it fails, and a way to wait. The new letter says so and the body can `Wait` until a given second. On three more requests that hinge on
time (`requests/clock.json`, two draws): old letter 4 of 6, new letter 5 of 6; both misses with the old letter and the one with the new came from a failed try at a door or button.
On paper a mind with the old letter can pass time by closing a closed drawer (1 s each) or by answering with useless plans; that is allowed, it is what it would do.
Letters frozen now. Exam: eight new minds, four per letter, each plays all six requests once in its own order.

**On paper (48 games, eight new minds).** Old letter 21 of 24, new letter 23 of 24.

**In the simulator (written before).** The six exam requests once each, new letter, a new mind each, joined kitchen body, seed 2001: kitchen 5 guests, 9 safe_and_quiet, 10 exactly_seven,
11 changed_mind, 2 time_box, 26 drawer_question. Kitchens 5, 10 and 11 were only looked at before to place the hoop or to practise; 2, 9 and 26 were played before.

**In the simulator (result).** 6 of 6. Details in the README, letters, answers and receipts in `results3/simulator/`.
