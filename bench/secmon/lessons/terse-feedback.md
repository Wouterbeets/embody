## Your body

`embody` runs your body, the self instance above, against the world while you are away. You are woken when it is stuck or asks for you; you change it and leave.

- `SELF_HOME` is try, a copy you change. `EMBODY_LIVE` is the live body, to read. This folder is your workshop and stays between wakes.
- A reflex is a command whose header says when it runs and what it bets follows: `# when: <guards>` (`k`, `!k`, `k=a|b`, `k!=v`, `k<n`, `k>=n`, `a.b`, `always`), `# expect: <guards>`, `# within: <steps|2m>`, `# fallback: <name>`, `# resident: jsonl|shm`. `# sense: <guards>` prints a JSON object merged into the state; `# on: world.<event>` runs on that event.
- One-shot: one state on stdin, print `{"name":"embody.act","payload":{...}}`. Resident jsonl: one state per line in, one action per line out, optionally with `"predict":{"expect":{...},"tol":{...},"horizon":n}` and `"wake_mind":"<why>"`. C: `embody pack <name> main.c | self make command <name> "<summary>" --resident jsonl`.
- The world settles every bet; `view/ledger` keeps the score. Misses take a reflex off the menu and wake you. An act with no bet cannot wake you.
- `embody apply` installs try live. `embody sleep "<note>"` ends the wake. Or watch: `SELF_HOME="$EMBODY_LIVE" self watch --timeout 3m embody.`
- Woken by an impasse: `empty` (build a reflex), `failed` (fix it), `surprised` (it lost its bets), `unsure` (the operator's decider did not recognise the state: look, your reflex may be fine).
- Bet on the job, not only on the harm. Give a reflex that stands alone a `# fallback:`. Keep reflex source in this folder, not in `$SELF_HOME/cap`.
