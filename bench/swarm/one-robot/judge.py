"""judge.py REQUESTS.json DIR : what became of each request, from its receipt (DIR/<name>*/receipt.json). A request counts only when every check holds."""
import json
import sys
from pathlib import Path


def judge(checks, r):
    done = {e["held"]: e["tick"] * .002 for e in r["log"] if "held" in e}
    made = [e["tick"] * .002 for e in r["log"] if "basket" in e]
    words = " ".join(w["say"] for w in r["mind"] or []).lower()
    env = dict(done=done, now=set(r["now"]), end=r["sim_s"], held=lambda j: done.get(j), says=lambda x: x in words, baskets=lambda a=0, b=1e9: sum(a <= t < b for t in made),
               after=lambda a, b: done[b] - done[a] if a in done and b in done else -1, all=all, len=len, set=set, sorted=sorted, enumerate=enumerate, min=min, max=max)
    def true(what):
        try: return bool(eval(what, {"__builtins__": {}, **env}))
        except TypeError: return False              # compares the time of something that never happened
    return {name: true(what) for name, what in checks}


if __name__ == "__main__":
    asked, n, ok = json.loads(Path(sys.argv[1]).read_text()), 0, 0
    for f in sorted(Path(sys.argv[2]).glob("*/receipt.json")):
        r = json.loads(f.read_text()); name = r["name"]
        if name not in asked: continue
        got = judge(asked[name]["check"], r); n += 1; ok += all(got.values())
        print(f"{'yes' if all(got.values()) else 'NO '} letter {r.get('letter')} {name} {f.parent.name}: {', '.join(k for k, v in got.items() if not v) or 'all of it'}{'' if all(got.values()) else ' <- not'}")
    print(f"{ok} of {n} requests fulfilled")
