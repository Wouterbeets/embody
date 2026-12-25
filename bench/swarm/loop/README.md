# The loop

Many agents, one memory. Each round tries ideas on practice trials, sends at most the best one to an exam, writes down
what it learned either way, and starts the next round from there.

```text
 brief -> practice -> one candidate -> sealed exam -> promote or reject -> lesson cards -> next briefs
              ^                                                                 |
              +-------- patch the champion, or regrow a body from the cards <---+
```

- [STATUS.md](STATUS.md): where it stood when it was stopped, and how to go on.
- [BOARD.md](state/BOARD.md): champions, exams, best practice runs, lessons. Rebuilt from the records, never edited.
- [queue/](queue/): experiments, each sized for one 4-core machine and one agent.
- [WORKER.md](WORKER.md): what an agent does with a brief.
- [REGROW.md](REGROW.md): turning a generation's logs into notes, and notes into a new body.
- [loop.py](loop.py): the whole mechanism, standard library only.
- [kit/](kit/): worlds that are ready to run, and `mindbox.py`, which lets a running agent answer the harness's wakes.

## When does a new champion take over?

1. **Practice is free.** Practice seeds are below 1,000,000. Tune on them as much as you like; they decide nothing.
2. **`freeze` seals the body, then draws the exam.** The seeds come from a random number made after the body was hashed, so
   nobody can have tuned on them. Each body gets one exam, and a track holds one open exam at a time.
3. **Champion and candidate play the same trials,** in random order and on one kind of processor. A crash, a hang or a senseless command
   is the body's own fault and never stops the judge, so no champion can make itself impossible to examine. A trial can't go missing.
4. **All of these must hold:** the mean gain reaches the track's minimum; the gain beats luck (sign-flip test on pairs); no family
   of trials gets worse than its limit; no guard, such as falls, rises above its limit. Guards compare with the
   reigning champion; a ceiling, such as how much feet may slide, never moves, so harm can't creep up reign by reign.
5. **A winner must win again.** Both bodies replay 150 more fresh trials, drawn only after the exam was won. The gain, the families and
   the guards must all hold again. From the second promotion on, the track's first champion then
   plays the same trials too, and no family or guard may be worse than it by more than the limit for a single promotion, so small losses
   can't pile up. Adding up earlier replays instead can be fooled: each promotion keeps the luck that let it through.
   The replay itself is there for rare disasters: a body that is a little better almost always and loses everything in 2% of its trials
   passes a 60-trial exam 30% of the time, and exam plus replay 6% (simulated, for its first exam). A track can ask for a longer one
   (`"replay": 300`), which pays where scores are high and one lost trial outweighs many small gains.
6. **Each failed attempt raises the bar.** The k-th exam against a champion must reach p <= 0.10 / (k(k+1)), that is 0.05, 0.017, 0.008.
   These add up to 0.10, so ordinary luck dethrones a champion at most about one reign in ten, however many ideas the swarm throws at
   it. Rare disasters are the exception: the test assumes that luck is symmetric, and theirs isn't. The replay makes them rarer, not
   impossible: a body that is 0.015 better in most trials and loses everything in 2% of them, so worse on average, still wins one of 20 exams
   in 25% to 32% of simulated reigns ([Q11](rounds/Q11-attack-again/REPORT.md)).
   That is why a round sends its best candidate, not all of them.
7. **Families only accumulate.** A new kind of trouble becomes a new track version with the old families still in it.

What the rule does not protect against: a world that is wrong, a score that rewards the wrong thing, or practice trials too
narrow to teach anything. Hence the standing job of attacking the loop itself ([queue/Q07](queue/Q07-attack-the-loop.md)).

## Tracks

| Track | Body | One exam | Runs without |
|---|---|---|---|
| `g1-floor-v2` | 43-motor Unitree G1, starts lying down, then follows walking commands, with noisy senses 4 to 20 ms late; also exact stops and loaded hands | 280 episodes, about 15 minutes on 4 cores; a winner's replay 600 more | kitchen files, GPU |
| `robo12-v5` | 12-motor walker from `bench/robo` on slopes, bumps and edges, with delays that come and go, two troubles at once, and strange troubles, some of which appear only in exams; full marks at 3.5 m/s | 320 episodes, about 30 minutes; a winner's replay 640 more | GPU |
| `robo12-v4` | closed: its champion nearly fills it (0.95). Slow motors, late senses, real ice, level ground | | |
| `robo12-v3` | closed: its champion nearly fills it (0.95), its motors answer at once, and its `ice` isn't slippery (contacts take the feet's friction), so read it as five faults and a clean family | | |
| `kitchen` | the 43-motor kitchen body in RoboCasa kitchens: one task in one kitchen per trial, five families, exams in 16 kitchens where nobody practises, though the champion's eye has seen pictures of them ([list](state/kitchen/SEEN.md)) | 300 trials, about 18 hours on one machine or 2 to 3 on eight; a winner's replay the same again | GPU |
| `robo12-v2` | closed: a search found a body that skates to full marks | | |
| `robo12` | closed: its score paid 0.50 for standing still, more than its champion earned | | |

The G1 here is MuJoCo Menagerie's, not RoboCasa's. Its first champion is the kitchen champion's own get-up and walking
networks, copied unchanged from `bench/kitchen60/runs/2-unknown-k54/body`. Simulation only.

## Use it

```sh
pip install mujoco==4.2.0 mujoco-menagerie==2026.12.10  # scores depend on the version
export LOOP_HOME=/path/to/state                       # one shared folder for every machine
python loop.py digest robo12-v3                       # what is already known
python loop.py run robo12-v3 my_body --note "one idea" # practice, with logs
python loop.py compare champion.json mine.json
python loop.py freeze robo12-v3 my_body --note "one idea" && python loop.py judge robo12-v3/001
python loop.py board
python -m unittest discover -s tests
```
