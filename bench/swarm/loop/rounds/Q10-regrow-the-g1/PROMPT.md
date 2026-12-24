# The prompt every grower gets

The same text for every body, put in its folder as `TASK.md`; the launching message only says to read that file and do it. `{DIR}` is the grower's own folder with a random name. The line marked NOTES appears only in arms with notes, the line marked CODE only
in arms with the champion's code. No grower is told that there are other arms, or what this is for.

```text
You are building one controller for a simulated humanoid robot. Work only in {DIR}. It holds:

- INTERFACE.md: the robot, the two trained networks, the controller's interface, the score and the practice tool. Read it first.
- practice.py: the only way to run trials.
- body/: put your controller here, starting at body/controller.py. body/nets/ holds the sealed networks: use them, leave them unchanged.
[NOTES] - NOTES.md: what earlier builders learned about this robot. Read it before you design anything.
[CODE]  - champion/: the files of the best controller so far. You may copy from it freely.

Goal: the highest mean score over the five families, on trials nobody has seen yet, with few falls.

Budget: 60 practice trials and 60 minutes, both counted by practice.py. The clock starts with your first practice.py command, so run `python3 practice.py status` now.
When the time is up, whatever is in body/ is your entry, so keep a working version there from early on, and stop as soon as you think more time won't help.

Rules:
- Don't open files outside {DIR}, apart from standard tools and Python itself. Other folders on this machine are off limits, even if you come across them.
- Real trials come only from practice.py. Don't build, install or run a physics simulator of your own. Analysing logs and doing maths is fine.
- The controller may use only the state it is given.
- Use /root/v/bin/python when you need numpy. Don't start other agents, don't send messages to anyone, don't use the web, don't commit anything.
- Don't wait on long sleeps: practice.py returns when its trials are done. Run it in the foreground with a timeout of 10 minutes.

Finish with body/ in its final form, and answer in at most 250 words: what your controller does, the practice scores you based it on, and what you wish you had known
at the start.
```
