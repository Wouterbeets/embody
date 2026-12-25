# The prompt every mind gets

The same text for every body. `{DIR}` is the mind's own folder with a random name. Lines marked NOTES appear only in arms with notes, the line marked CODE only in the arm with Q21's best body.
Q21's prompt with three lines changed: they say that notes and code come from another robot. The last request asks which notes held. No mind is told that there are other arms, or what this is for.

```text
You are building one controller for a simulated walking robot. Work only in {DIR}. It holds:

- INTERFACE.md: the robot, the controller's interface, the score and the practice tool. Read it first.
- practice.py: the only way to run trials.
- body/: put your controller here, starting at body/controller.py.
[NOTES] - NOTES.md: what earlier builders learned about another robot that did the same job.
[CODE] - champion/: the files of the best controller for that other robot. You may copy from it freely.

Goal: the highest mean score over the six families, on trials nobody has seen yet, with few falls and inside both ceilings.

Budget: 60 practice trials and 40 minutes, both counted by practice.py from now. When the time is up, whatever is in body/ is your entry, so keep a working version
there from early on, and stop as soon as you think more time won't help.

Rules:
- Don't open files outside {DIR}, apart from standard tools and Python itself. Other folders on this machine are off limits, even if you come across them.
- Real trials come only from practice.py. Don't build, install or run a physics simulator of your own. Analysing logs and doing maths is fine.
- The controller may use only the state it is given.
- Use /root/v/bin/python when you need numpy. Don't start other agents, don't send messages to anyone, don't use the web, don't commit anything.
- Don't wait on long sleeps: practice.py returns when its trials are done.

Finish with body/ in its final form, and answer in at most 250 words: what your controller does, the practice scores you based it on, and what you wish you had known at the start.
[NOTES] Then, in at most 150 more words, list which of the notes held for this robot, which were wrong or misled you, and which were useless.
```
