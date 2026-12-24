"""Write index.json: one card per published skill. `python registry/make_index.py` after changing a card or an adapter."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from pin import COMMIT, PIN

ME, SP, SW = "bench/swarm/skill-registry/registry/", "bench/swarm/sports/", "bench/swarm/"
G1 = dict(robot="g1", tool="none", wire="29 joint targets at 50 Hz, running gains", think="reflex")
H1 = {**G1, "robot": "h1", "wire": "h1 joint targets at 50 Hz"}
# name: (what it does, in the words of somebody who asks for it, body it needs, published at, files)
C = {
 "penalty-kick": ("Football (soccer): run up to a ball on the ground and kick it into the goal. Penalties, shots at goal.", G1, SP + "events/football",
                  [SP + "events/football/kick.py", SP + "events/football/flight.py", SP + "events/football/strike.npz"]),
 "sprint": ("Run flat out in a straight line: sprint, race, dash to the finish line.", G1, SP + "events/track", [SP + "events/track/sprint.npz"]),
 "get-up": ("Get up from the floor after a fall and stand on both feet again.", G1, SW + "new-body/body", [SW + "new-body/body/getup.py", SW + "new-body/body/getup.npz"]),
 "goalkeeper": ("Football goalkeeper: stand on the goal line, side-step and dive to save shots.", {**G1, "think": "rehearses for seconds"}, SP + "events/football", []),
 "throw-far": ("Throw a tennis ball or a javelin as far as possible.", {**G1, "wire": "43 motors with stiff gains", "tool": "ball in hand"}, SP + "events/g1_throw", []),
 "throw-at-target": ("Toss a ball so that it lands on a target 3 to 8 metres away.", {**G1, "wire": "43 motors with stiff gains", "tool": "ball in hand"}, SP + "events/g1_throw", []),
 "table-tennis": ("Table tennis (ping pong): return the ball over the net with a racket.", {**G1, "tool": "racket fixed to the hand"}, SP + "events/racket", []),
 "bat-swing": ("Baseball: hit a pitched ball far with a bat.", {**G1, "tool": "bat fixed to the hand"}, SP + "events/racket", []),
 "basketball": ("Basketball: catch a pass, carry the ball to the hoop and shoot it into the basket.", H1, SP + "events/basketball", []),
 "hurdles": ("Run and jump over a row of hurdles.", H1, SP + "events/hurdle", []),
 "run-20-seconds": ("Run at 5 metres per second for 20 seconds.", H1, SP + "events/run", []),
 "walk": ("Walk at 1 metre per second.", H1, SP + "events/walk", []),
 "stand": ("Stand still on the spot.", H1, SP + "events/stand", []),
 "wobble-board": ("Balance on a wobble board, a plank that rocks.", H1, SP + "events/balance", []),
 "stairs": ("Walk up and down stairs.", H1, SP + "events/course", []),
 "slope": ("Walk up and down slopes.", H1, SP + "events/course", []),
 "slalom-poles": ("Walk through a forest of poles without touching them.", H1, SP + "events/course", []),
 "maze": ("Find the way through a maze of walls.", H1, SP + "events/course", []),
 "high-bar": ("Gymnastics: hang from the high bar, swing up and stand on the hands above it.", H1, SP + "events/highbar", []),
 "counter-to-sink": ("Kitchen: sweep food or things from the counter into the sink.", {**G1, "wire": "500 Hz torque wire of the kitchen"}, SW + "new-body", []),
 "hammer-nail": ("Pick up a hammer and drive a nail into a board.", {**H1, "robot": "bimanual arms", "wire": "two arms"}, SW + "fine-motor/hammer_nail", []),
}


def entry(path, commit):
    data = ((PIN if commit else HERE.parents[3]) / path).read_bytes()
    return {"path": path, "commit": commit or "science", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


out = {}
for name, (says, needs, source, files) in C.items():
    assert (PIN / source).is_dir(), source
    own = [entry(ME + f"{name}/{f}", None) for f in ("skill.py", "bets.py")] if files else []
    out[name] = {"says": says, "needs": needs, "source": source, "files": own + [entry(f, COMMIT) for f in files]}
(HERE / "index.json").write_text(json.dumps(out, indent=1) + "\n")
print(len(out), "cards;", {k: sum(f["bytes"] for f in v["files"]) for k, v in out.items() if v["files"]})
