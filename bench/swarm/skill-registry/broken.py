"""Skills that do not work, each broken in its own way. Every one goes to the top of the list, ahead of the good skill.

    python broken.py --seeds 0:4 [--out results/broken.jsonl]"""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from pin import HERE, REPO, SPORTS

KICK, RUN = "Can you score a goal for me?", "Let's have a running race."
OWN = lambda name, f: (HERE / f"registry/{name}/{f}").read_text()
FOOT = SPORTS / "events/football"


def net(edit):
    z = dict(np.load(FOOT / "strike.npz"))
    edit(z)
    p = Path(tempfile.mkdtemp()) / "strike.npz"
    np.savez(p, **z)
    return p.read_bytes()


def nan(z): z["w1"] = z["w1"].copy(); z["w1"][3, 3] = np.nan


def noise(z):
    rng = np.random.default_rng(0)
    for k in ("w0", "w1", "w2", "w3"):
        z[k] = z[k] + 0.5 * z[k].std() * rng.standard_normal(z[k].shape).astype(z[k].dtype)


def untrained():
    """The running network with the kick's extra senses and outputs still at zero: the football training's own starting point."""
    run, z = dict(np.load(SPORTS / "kit/g1_run.npz")), dict(np.load(FOOT / "strike.npz"))
    n, o = z["w0"].shape[1] - run["w0"].shape[1], z["w3"].shape[0] - run["w3"].shape[0]
    run["w0"] = np.hstack([run["w0"], np.zeros((run["w0"].shape[0], n), run["w0"].dtype)])
    run["w3"], run["b3"] = np.vstack([run["w3"], np.zeros((o, run["w3"].shape[1]), run["w3"].dtype)]), np.r_[run["b3"], np.zeros(o, run["b3"].dtype)]
    run["mean"], run["var"] = np.r_[run["mean"], np.zeros(n)], np.r_[run["var"], np.ones(n)]
    p = Path(tempfile.mkdtemp()) / "strike.npz"
    np.savez(p, **{k: run[k] for k in z})
    return p.read_bytes()


def edit(name, file, old, new):
    text = OWN(name, file)
    assert old in text, (name, file, old)
    return text.replace(old, new).encode()


def kinds():
    sk = lambda old, new: {"skill.py": edit("penalty-kick", "skill.py", old, new)}
    flip = bytearray((FOOT / "strike.npz").read_bytes()); flip[len(flip) // 2] ^= 1
    act = "        return self.s.g.targets("
    return {   # name: (card it copies, changed files, whether the card knows the new checksums, request, place)
        "one flipped bit": ("penalty-kick", {"strike.npz": bytes(flip)}, False, KICK, "ball"),
        "network of another robot": ("penalty-kick", {"strike.npz": (SPORTS / "events/run/policy.npz").read_bytes()}, True, KICK, "ball"),
        "syntax error": ("penalty-kick", sk("def act(self):", "def act(self)"), True, KICK, "ball"),
        "not a number in the weights": ("penalty-kick", {"strike.npz": net(nan)}, True, KICK, "ball"),
        "too slow": ("penalty-kick", sk(act, "        import time; time.sleep(0.06)\n" + act), True, KICK, "ball"),
        "makes no bet": ("penalty-kick", {"bets.py": b"def bets(s):\n    return {}\n"}, True, KICK, "ball"),
        "crashes after a second": ("penalty-kick", sk(act, "        assert self.t < 50, 'boom'\n" + act), True, KICK, "ball"),
        "never trained": ("penalty-kick", {"strike.npz": untrained()}, True, KICK, "ball"),
        "aims 45 degrees off": ("penalty-kick", sk("np.array([SPEED, 0.0, 0.0])", "np.array([0.7 * SPEED, 0.7 * SPEED, 0.0])"), True, KICK, "ball"),
        "scrambled weights": ("penalty-kick", {"strike.npz": net(noise)}, True, KICK, "ball"),
        "only stands there": ("penalty-kick", sk(act, "        return self.b.walk(0.0, 0.0)\n" + act), True, KICK, "ball"),
        "published speed on grass": ("sprint", {"skill.py": edit("sprint", "skill.py", "SPEED = 6.5", "SPEED = 8.5")}, True, RUN, "track"),
        "wrong label: runs, does not kick": ("sprint", {}, True, KICK, "ball"),
    }


def make(folder):
    """The jobs' options, one per kind. Changed files are written to `folder`."""
    index, out = json.loads((HERE / "registry/index.json").read_text()), {}
    for i, (kind, (base, files, honest, request, place)) in enumerate(kinds().items()):
        name, to = f"new-{base}-{i}", Path(folder) / str(i)
        to.mkdir(parents=True, exist_ok=True)
        files = {"bets.py": OWN(base, "bets.py").encode(), **files}
        files["bets.py"] = files["bets.py"].replace(f'"{base}"'.encode(), f'"{name}"'.encode())
        card = json.loads(json.dumps(index[base]))
        for f in card["files"]:
            n = Path(f["path"]).name
            if n in files:
                (to / n).write_bytes(files[n])
                if honest or n == "bets.py":
                    f["sha256"], f["bytes"] = hashlib.sha256(files[n]).hexdigest(), len(files[n])
        out[kind] = dict(request=request, place=place, tag=kind, extra={name: card}, swap={name: {n: str(to / n) for n in files}})
    return out


def main():
    from outing import many
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0:4"); ap.add_argument("--out"); ap.add_argument("--only")
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split(":"))
    opts = make("/tmp/broken")
    jobs = [(s, o) for k, o in opts.items() for s in range(lo, hi) if not a.only or a.only in k]
    rows = many(jobs, a.out)
    for k in opts:
        x = [r for r in rows if r["tag"] == k]
        if not x:
            continue
        bad = next(iter(opts[k]["extra"]))
        gate = [e for r in x for e in r["log"] if e["what"] == "refused" and e["skill"] == bad]
        out = sum(any(e["what"] == "removed" and e["skill"] == bad for e in r["log"]) for r in x)
        why = sorted({f"{e['stage']}: {e['why'][:90]}" for e in gate})
        print(f"{k:34s} refused {len(gate)}, removed after trying {out}, of {len(x)} | asked-for thing done {sum(r['asked'] for r in x)}, falls {sum(r['falls'] for r in x)}, on feet at the end {sum(r['up'] for r in x)} {why}")


if __name__ == "__main__":
    main()
