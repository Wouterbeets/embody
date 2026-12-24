"""The desk: a world for `hh` in which every state is a request to the robot, and only a mind can answer it.

    python desk.py start REQUESTS RUNS MIND [MIND...]   starts one `hh run` per mind; prints the folder each mind gets
    python desk.py collect RUNS OUT                     gathers the answers and how long each choice took

REQUESTS is a JSON list of {id, text, place, down, reply}; the right answers are in a file of their own that no process opens before scoring.
Minds with an odd and an even number get the same requests in different orders and different company. Each run waits for its mind through
bench/swarm/loop/kit/mindbox.py; the mind works in the run's folder with mind.py. HH is the hypothesis-harness clone."""
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / "loop/kit/mindbox.py"
SIGHT = {"ball": "a football on the grass, 14 m ahead, in front of a goal", "track": "a straight running lane, 30 m long, with a finish line",
         "none": "an empty lawn"}
SIZE = 10


def share(rows, mind):
    """The requests of this mind. Minds 1, 3, 5... split the list in one shuffle, minds 2, 4, 6... in another."""
    rows = sorted(rows, key=lambda r: r["id"])
    random.Random(f"desk {mind % 2}").shuffle(rows)
    k = (mind - 1) // 2
    return rows[k * SIZE:(k + 1) * SIZE]


def state(r, i, turn=1):
    s = {"subject": f"request {i + 1}", "turn": turn, "heard": r["text"], "sees": SIGHT[r["place"]],
         "senses": {"up": not r.get("down"), "goal": False, "line": False, "ball_moved": 0.0, "moved": 0.0}}
    return s if turn == 1 else {**s, "answered": True, "you_asked": r["asked"], "reply": r["reply"]}


def serve():
    from hh import World

    class Desk(World):
        def reset(self):
            self.rows, self.i, self.turn = json.loads(Path(os.environ["DESK_ROWS"]).read_text()), 0, 1
            return state(self.rows[0], 0)

        def step(self, a):
            r = self.rows[self.i]
            if a and a["do"] == "ask" and self.turn == 1:
                r["asked"], self.turn = a["say"], 2
                return state(r, self.i, 2)
            self.i, self.turn = self.i + 1, 1
            return state(self.rows[self.i], self.i) if self.i < len(self.rows) else None

    raise SystemExit(Desk().run())


def start(requests, runs, mind):
    from picker import cards, misfit
    runs = Path(runs).resolve()
    run = runs / hashlib.sha256(f"desk {mind}".encode()).hexdigest()[:8]
    (run / "body").mkdir(parents=True)
    rows = runs / f"{run.name}.rows"
    rows.write_text(json.dumps(share(json.loads(Path(requests).read_text()), mind)))
    menu = {n: {"says": c["says"], "usable": not misfit(c), **({"why_not": misfit(c)} if misfit(c) else {})} for n, c in cards().items()}
    (run / "body/cards.json").write_text(json.dumps(menu, indent=1))
    (run / "body/answers.json").write_text("{}")
    shutil.copy(HERE / "desk/propose.py", run / "body")
    shutil.copy(run / "body/cards.json", run)
    for f in ("BODY.md", "mind.py"):
        shutil.copy(HERE / "desk" / f, run)
    with open(runs / "index.jsonl", "a") as f:
        f.write(json.dumps({"run": run.name, "mind": mind}) + "\n")
    env = dict(os.environ, PYTHONPATH=os.environ.get("HH", "/home/user/hypothesis-harness"), DESK_ROWS=str(rows), DESK_RUN=str(run))
    cmd = [sys.executable, "-m", "hh", "run", str(HERE / "desk.py"), "--dir", str(run), "--no-sandbox", "--timeout", "3600", "--json", "--", "python3", str(KIT), "serve"]
    log = open(runs / f"{run.name}.log", "w")
    subprocess.Popen(["sh", "-c", '"$@"; touch "$DESK_RUN/finished"', "sh", *cmd], env=env, stdout=log, stderr=log, start_new_session=True)
    return run


def collect(runs, out):
    """One row per choice. `s` is the harness's own count, from waking the mind to having its answer, retries included."""
    rows = []
    for line in (Path(runs) / "index.jsonl").read_text().splitlines():
        x = json.loads(line)
        mine = json.loads((Path(runs) / f"{x['run']}.rows").read_text())
        took = None
        for e in map(json.loads, next((Path(runs) / x["run"] / "state").glob("events.jsonl")).read_text().splitlines()):
            p = e["payload"]
            if e["name"] in ("body.promoted", "body.rejected"):
                took = {"s": p["dur_s"], "gate": e["name"][5:]}
            if e["name"] in ("embody.wake", "embody.step") and "subject" in p["state"]:
                i, turn = int(p["state"]["subject"].split()[1]) - 1, p["state"]["turn"]
                rows.append({"id": mine[i]["id"], "mind": x["mind"], "nth": i + 1, "turn": turn, "answer": p["bet"] and p["bet"]["act"], **(took or {})})
                took = None
    Path(out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return rows


if __name__ == "__main__":
    if "DESK_ROWS" in os.environ:
        serve()
    elif sys.argv[1] == "start":
        for m in sys.argv[4:]:
            print(start(sys.argv[2], sys.argv[3], int(m)))
    else:
        print(len(collect(*sys.argv[2:4])), "choices")
