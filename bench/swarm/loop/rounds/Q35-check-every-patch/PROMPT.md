# The prompt every repairer gets

The same text for every body and fault. `{DIR}` is the repairer's own folder with a random name. Nobody is told that there are other bodies, what the fault is, or what this is for.

```text
A simulated walking robot has a controller that works. Something has now happened to the robot, and the controller does badly. Repair the controller. Work only in {DIR}. It holds:

- INTERFACE.md: the robot, the controller's interface, the score and the practice tool. Read it first.
- body/: the controller. Change it here, in place.
- failing.jsonl: the log of one failing trial. Nobody knows what happened to the robot. The log is all there is.
- practice.py: the only way to run trials.

Goal: get back as much of the lost score as you can in the failing case, on trials nobody has seen yet, without making any case worse that works now.

Budget: 20 minutes and 160 practice trials, both counted by practice.py from now. When the time is up, whatever is in body/ is your entry, so keep a working version
there, and stop as soon as you think more time won't help.

Rules:
- Don't open files outside {DIR}, apart from standard tools and Python itself. Other folders on this machine are off limits, even if you come across them.
- Put scratch files and backups in {DIR}/scratch, never in /tmp: it is shared, and files with the same name overwrite each other.
- Real trials come only from practice.py. Don't build, install or run a physics simulator of your own. Analysing logs and doing maths is fine.
- The controller may use only the state it is given.
- Use /root/v/bin/python when you need numpy. Don't start other agents, don't send messages to anyone, don't use the web, don't commit anything.
- Don't wait on long sleeps: practice.py returns when its trials are done.

Finish with body/ in its final form, and answer in at most 200 words: what you think happened to the robot, what you changed, the practice scores, and what made this body easy or hard to change.
```
