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
