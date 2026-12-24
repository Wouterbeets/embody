# The loop

Many agents, one memory. Each round tries ideas on practice trials, sends at most the best one to an exam, writes down
what it learned either way, and starts the next round from there.

```text
 brief -> practice -> one candidate -> sealed exam -> promote or reject -> lesson cards -> next briefs
              ^                                                                 |
              +-------- patch the champion, or regrow a body from the cards <---+
```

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
3. **Champion and candidate play the same trials.** A crash or a hang scores zero. A trial can't go missing.
4. **All of these must hold:** the mean gain reaches the track's minimum; the gain beats luck (sign-flip test on pairs); no family
   of trials gets worse than its limit; no guard, such as falls, rises above its limit.
5. **Each failed attempt raises the bar.** The k-th exam against a champion must reach p <= 0.10 / (k(k+1)), that is 0.05, 0.017, 0.008.
   These add up to 0.10, so luck dethrones a champion at most about one reign in ten, however many ideas the swarm throws at it.
   That is why a round sends its best candidate, not all of them.
6. **Families only accumulate.** A new kind of trouble becomes a new track version with the old families still in it.

What the rule does not protect against: a world that is wrong, a score that rewards the wrong thing, or practice trials too
narrow to teach anything. Hence the standing job of attacking the loop itself ([queue/Q07](queue/Q07-attack-the-loop.md)).

## Tracks

| Track | Body | One exam | Runs without |
|---|---|---|---|
| `g1-floor` | 43-motor Unitree G1, starts lying down, then follows walking commands | 120 episodes, about 3 minutes on 4 cores | kitchen files, GPU |
| `robo12` | 12-motor walker from `bench/robo`, one surprise fault per trial | 144 episodes, about 4 minutes | GPU |

The G1 here is MuJoCo Menagerie's, not RoboCasa's. Its first champion is the kitchen champion's own get-up and walking
networks, copied unchanged from `bench/kitchen60/runs/2-unknown-k54/body`. Simulation only.

## Use it

```sh
pip install mujoco==4.2.0 mujoco-menagerie==2026.12.10  # scores depend on the version
export LOOP_HOME=/path/to/state                       # one shared folder for every machine
python loop.py digest robo12                          # what is already known
python loop.py run robo12 my_body --note "one idea"   # practice, with logs
python loop.py compare champion.json mine.json
python loop.py freeze robo12 my_body --note "one idea" && python loop.py judge robo12/001
python loop.py board
python -m unittest discover -s tests
```
