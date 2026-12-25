# Working on a brief

You have one machine (about 4 cores, no GPU) and one question. Later rounds see only what you write down.

**Start**

```sh
git clone https://github.com/wouterbeets/embody && cd embody && git checkout science
python3 -m venv ~/v && ~/v/bin/pip install mujoco==4.2.0 mujoco-menagerie==2026.12.10 numpy
cd bench/swarm/loop && export LOOP_HOME=<the shared state folder named in your task>
~/v/bin/python loop.py digest <track>        # read this before having ideas
```

**Work**

1. Write `rounds/<brief>/PLAN.md` before scoring anything: the idea, why it might work, what result would make you drop it.
2. Copy the champion (`$LOOP_HOME/<track>/bodies/<first 16 of its hash>`) to your own disk. Change one idea at a time.
3. Practise with `loop.py run`. Compare on the same trials with `loop.py compare`. Practice seeds are yours to tune on, so gains there shrink later.
   Use other seeds below 1,000,000 for sweeps, and keep the standard `--dev` trials for the final comparison.
4. Look at the failures, not just the mean: `loop.py distill <log>`, then the log around the fall.
5. Stop when the brief's target is met, or when three different ideas in a row brought nothing. A negative result with numbers is finished work.

**Build it so that others can patch it.** That is the repository's [design principle](../README.md), beside the score. Keep each reflex small, with its purpose, its inputs and
its entry and exit conditions stated, and physics apart from sensing. Numbers found by a search get a name, a unit and the range that still worked. Say in the report what the next agent should
change first, and what breaks if they do.

**Don't**

- Don't `freeze` on a shared track. Each exam raises the bar for everyone. Hand in your candidate; the loop's thread picks, merges and examines.
- Don't let a body read the family, the seed, the world's files or the simulator. It gets the state it is handed, nothing else.
- Don't edit a kit to make a body pass. If a world is wrong, say so in the report: that is a finding.
- Don't edit `embody.py` in harness work.
- Don't read `kit/robo12rough/unlisted.py` or `tests/test_unlisted.py`, don't play seeds of 1,000,000 or more, and don't open an exam's trials or logs. Some exams
  hold troubles that practice never shows, and only this agreement keeps them unknown.

**Hand in**

- `candidate/`: the whole body, runnable, with no compiled files.
- `REPORT.md`, one page: result first; score per family against the champion with trial counts; what failed and why; what to try next.
- `cards/`: one lesson card per thing learned, failures included. A claim, its evidence, and the case where it breaks:

```text
---
track: robo12
claim: One sentence that a stranger could test
status: practice            (practice, refuted; only an exam makes it confirmed)
evidence: +0.03 on 48 practice trials, falls 3 to 2
breaks: when the floor is slippery (0.02 worse)
---
Two to six sentences: the mechanism, the numbers that matter, the mistake that cost you time.
```

- **Event logs.** Keep the raw logs of your final candidate and of every surprising failure, gzipped, in the shared folder under `swarm/loop/rounds/<brief>/logs/`.
  Never commit raw logs. Bodies are regrown from them later, so a round without logs is half lost.

Commit to the `science` branch inside `bench/swarm/loop/rounds/<brief>/` only. Rebase before each push, never force. The repository is
public: no names, private links or private paths. Copy the same folder to the shared folder under `swarm/loop/rounds/<brief>/`.

**Minds.** `claude -p` can't sign in on these machines. When a harness needs a mind, use `kit/mindbox.py` and answer the wakes
yourself or with a subagent (Opus 5.6, medium effort).
