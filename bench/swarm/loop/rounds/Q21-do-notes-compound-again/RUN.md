# How to run this round

Two machines, A and B, do the same thing. Nobody reads scores of other bodies or changes the plan, the prompt or the scripts while bodies are being grown.
Linux with root and four free cores. `P` is the Python of a venv at `~/v` with `mujoco==4.2.0 mujoco-menagerie==2026.12.10 numpy` (the prompt names `/root/v/bin/python`).

## 1. Prepare

```sh
git fetch origin science
PIN=$(git log -1 --format=%H origin/science -- bench/swarm/loop/rounds/Q21-do-notes-compound-again/RUN.md)
git worktree add --detach /srv/pin $PIN                 # pulls can't change the kit under a running trial
cd /srv/pin/bench/swarm/loop/rounds/Q21-do-notes-compound-again
P=/root/v/bin/python; R=/srv/q21; mkdir -p $R/private
setsid nohup $P $PWD/grow.py serve $R > /srv/q21-server.log 2>&1 &
setsid nohup $P $PWD/watch.py $R > /srv/q21-watch.log 2>&1 &
sleep 2; cat /srv/q21-watch.log; pgrep -af 'grow.py|watch.py'       # both must be running, "/" must be watched
```

## 2. Three waves of four

| Wave | Minds |
|---|---|
| 1 | cold, notes, patch, cold |
| 2 | notes, patch, cold, notes |
| 3 | patch, cold, notes, patch |

For each wave:

1. `W="$(for a in cold notes patch cold; do $P grow.py new $R A1 $a; done)"; echo $W` (block name: machine and wave), then `for w in $W; do echo "== $w"; $P grow.py prompt $R $w; done`.
2. `touch $R/private/wave-1; $P grow.py start $R $W`, and straight after it, in one message, four subagents (general-purpose, model `opus` = Opus 5.6, effort `medium`). Each prompt is the printed text and nothing else.
3. When all four have answered: `for w in $W; do $P grow.py finish $R $w; done`. Save each answer, word for word, as `$R/private/reports/<name>.md`.
4. `$P audit.py $R HH:MM:SS` with the start of the wave in UTC. Read every line. A mind that opened another mind's folder, the world's code or this round's files is reported, not dropped.
5. Clear away what the next wave must not find: move `$R/minds/*` to `$R/private/done/`, and what the minds left in `/tmp` to `$R/private/tmp-1/`
   (`find /tmp -mindepth 1 -maxdepth 1 -newer $R/private/wave-1 ! -name 'claude*'`, look at the list first).

A mind that was cut off by a usage limit or a machine failure is set aside and replaced (PLAN.md, rule 6). A mind that did badly is not.

## 3. Hand over (machine B)

Copy `$R/private/` without `run/`, `sent/`, `checks/` and `done/` to `machine-b/` in this round's shared folder, as one `private.tar.gz`. Don't commit bodies or results: machine A does that.

## 4. Score

Machine A gathers the 24 bodies in `bodies/`, draws the trials and pushes. Then, in a fresh worktree at that commit, both machines play half:

```sh
$P score.py draw results/main.json NAME=DIR ...         # machine A, once
$P score.py play results/main.json 0 2                  # machine A
$P score.py play results/main.json 1 2                  # machine B
```

Machine B hands over `results/main-part1.jsonl` and `results/main-logs/`. `settle.py main results/main-part*.jsonl` prints everything the plan asks of the scores.
