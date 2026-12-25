# How to run this round

Two machines, A and B, do the same thing. Nobody reads scores of other bodies or changes the plan, the prompt or the scripts while bodies are being grown.
Don't open `check/`, `kit/robo12rough/unlisted.py` or `tests/test_unlisted.py`. Linux with root and four free cores. `P` is the Python of a venv at `~/v` with
`mujoco==4.2.0 mujoco-menagerie==2026.12.10 numpy` (the prompt names `/root/v/bin/python`).

## 1. Prepare

Pack away Q21's bodies and worktrees, and don't open bodies, notes or world code yourself while a wave runs: the recorder can't tell your reading tool from a builder's. Stop Q21's `grow.py serve` and `watch.py` if they still run on your machine: the port is the same.

```sh
git fetch origin science
PIN=$(git log -1 --format=%H origin/science -- bench/swarm/loop/rounds/Q33-notes-on-another-robot/RUN.md)
git worktree add --detach /srv/pin33 $PIN               # pulls can't change the kit under a running trial
cd /srv/pin33/bench/swarm/loop/rounds/Q33-notes-on-another-robot
P=/root/v/bin/python; R=/srv/q33; mkdir -p $R/private
(setsid nohup $P $PWD/grow.py serve $R > /srv/q33-server.log 2>&1 &)
(setsid nohup $P $PWD/watch.py $R > /srv/q33-watch.log 2>&1 &)
sleep 2; cat /srv/q33-watch.log; pgrep -af 'grow.py|watch.py'       # both must be running, "/" must be watched
```

## 2. Four waves of four

Every wave is one mind of each arm: cold, notes, code, small.

1. `W="$(for a in cold notes code small; do $P grow.py new $R B1 $a; done)"; echo $W` (block name: machine and wave), then `for w in $W; do echo "== $w"; $P grow.py prompt $R $w; done`.
2. `touch $R/private/wave-1; $P grow.py start $R $W`, and straight after it, in one message, four subagents (general-purpose, effort `medium`): the first three with model `opus` (Opus 5.6), **the fourth with model `haiku`** (Haiku 5.5).
   Each prompt is the printed text and nothing else.
3. When all four have answered: `for w in $W; do $P grow.py finish $R $w; done`. Save each answer, word for word, as `$R/private/reports/<name>.md`, and tokens, calls and time of each in `$R/private/agent-usage.json` as
   `{"<name>": {"tokens": 0, "calls": 0, "ms": 0}}`.
4. `$P audit.py $R HH:MM:SS` with the start of the wave in UTC. Read every line. A mind that opened another mind's folder, the world's code or this round's files is reported, not dropped.
5. Clear away what the next wave must not find: move `$R/minds/*` to `$R/private/done/`, and what the minds left in `/tmp` to `$R/private/tmp-1/`
   (`find /tmp -mindepth 1 -maxdepth 1 -newer $R/private/wave-1 ! -name 'claude*'`, look at the list first).

A mind that was cut off by a usage limit or a machine failure is set aside and replaced (PLAN.md, rule 6). A mind that did badly is not, and neither is a small mind that stops early.

## 3. Hand over (machine B)

Copy `$R/private/` without `run/`, `sent/`, `checks/` and `done/` to `machine-b/` in this round's shared folder, as one `private.tar.gz`. Don't commit bodies or results: machine A does that.

## 4. Score

Machine A gathers the bodies in `bodies/`, draws the trials and pushes. Then, in a fresh worktree at that commit, both machines play half:

```sh
$P score.py draw results/second.json second NAME=DIR ...    # machine A, once
$P score.py play results/second.json 0 2                    # machine A
$P score.py play results/second.json 1 2                    # machine B
```

Machine B hands over `results/second-part1.jsonl` and `results/second-logs/`. `settle.py second results/second-part*.jsonl` prints everything the plan asks of the scores.
