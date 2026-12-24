"""hh adapter for bench/field. The referee is compare.world(), imported unmodified from /ref.

MODE=composite: one line per tick, the referee's state verbatim; one composite act {l,b,brace}.
MODE=split: extra lines per tick with a `subject`, so several bets can be open in one tick.
  Adds `t` (tick) and `shock` (outcome of the last tick), which is derived ONLY from the public
  counter change and the act the reflex itself played: shock = (right_ok rose) == brace.
"""
import json, os, sys

sys.path.insert(0, os.environ.get("REF", "/ref"))
import compare


def session(seed, mode, ask, workdir="/tmp"):
    """Drive the referee; `ask(state)` returns the harness's act for one line."""
    here = os.getcwd(); os.chdir(workdir)
    mem = {"state": None, "t": 0, "prev": None, "act": None, "null": 0}
    subjects = {"composite": [None], "split": ["rule_left", "rule_back", "act"],
                "trust": ["trust", "act"]}[mode]

    def show(line, **_):
        mem["state"] = json.loads(line)

    def answer():
        s, act = mem["state"], None
        for sub in subjects:
            line = dict(s)
            if sub:
                shock = None
                if mem["prev"]:
                    shock = (s["right_ok"] > mem["prev"]["right_ok"]) == mem["act"]["brace"]
                line.update(subject=sub, t=mem["t"], shock=shock)
            got = ask(line)
            if sub in (None, "act"):
                act = got
        if act is None:  # no bet: cruise, and say so
            mem["null"] += 1
            act = {"l": 1, "b": 1, "brace": False}
        mem.update(prev=s, act=act, t=mem["t"] + 1)
        return json.dumps({"acts": [act]})

    compare.print, compare.input = show, answer
    try:
        compare.world(seed)
        rows = json.loads(open("decisions.json").read())
    finally:
        del compare.print, compare.input
        os.chdir(here)
    return rows, mem["null"]


if __name__ == "__main__":
    def ask(line):
        print(json.dumps(line), flush=True)
        return json.loads(input())
    rows, null = session(int(os.environ["SEED"]), os.environ["MODE"], ask)
    print("RESULT " + json.dumps({"rows": rows, "null_acts": null}), file=sys.stderr, flush=True)
