"""hh adapter for bench/evo_slot. Service, echo and summarize are imported unmodified from /ref.

MODE=raw: one line per window {"t", "echo"}: the published state minus the wake counter.
MODE=raw2: the same content twice, subject=quality then subject=control.
MODE=flat2: raw2 plus two top-level keys the adapter computes: errors (int), healthy (score >= .78).
The published blocking wait for the mind is hh's own; the six-window delay stays in the policy and
run_bench checks it.
"""
import json, os, sys

sys.path.insert(0, os.environ.get("REF", "/ref"))
from service import DEADLINE, SPAN, Service, echo, summarize

mode = os.environ["MODE"]
service = Service(int(os.environ["SEED"]))
rows, nulls = [], []
act = {"version": 0, "caps": [5, 5, 5], "routes": ["east"] * 3}


def ask(line):
    print(json.dumps(line), flush=True)
    return json.loads(input())


for t in range(4 * SPAN):
    e = echo(rows[t - 3]) if t >= 3 else None
    base = {"t": t, "echo": e}
    if mode == "raw":
        got = ask(base)
    else:
        if mode == "flat2":
            base.update(errors=e["errors"] if e else 0, healthy=e["score"] >= 0.78 if e else True)
        ask({"subject": "quality", **base})
        got = ask({"subject": "control", **base})
    if got is None:  # no bet: the last frame stays latched, its lease expired
        nulls.append(t)
        got = dict(act, version=0)
    act = got
    rows.append(service.window(t, act))
service.window(len(rows), act, DEADLINE)
out = summarize(rows)
out["windows"] = [[r["version"], r["caps"], r["routes"]] for r in rows]
out["null_acts"] = nulls
print("RESULT " + json.dumps(out), file=sys.stderr, flush=True)
