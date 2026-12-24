"""Play every arm on the same places.  python run.py OUT.jsonl FIRST_PLACE PLACES [WORKERS]"""
import os
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[k] = "1"
import json
import sys
from multiprocessing import Pool

from trial import visit, write_note

HIDDEN = (0., .25, .5, .75, 1.)
SENSES = {"clean": (0., False), "clean+touch": (0., True), "rough": (1., False), "rough+touch": (1., True)}
EARLIER = 3                     # visits a body makes to a place before it writes its note


def notes_of(place, hidden, rough, touch):
    seen = [visit(place, n, hidden, rough, touch)["found"] for n in range(1, EARLIER + 1)]
    return write_note([s for s in seen if s])


def one(place):
    rows = []

    def play(arm, hidden, rough, touch, note=None, **kw):
        r = visit(place, 0, hidden, rough, touch, note, **kw)
        rows.append(dict(place=place, arm=arm, hidden=hidden, time=r["time"] and round(r["time"], 2), moves=r["moves"], sweeps=r["sweeps"]))

    for h in HIDDEN:
        for name, (rough, touch) in SENSES.items():
            play(name, h, rough, touch)
            if h in (0., .5, 1.):
                play(name + "+note", h, rough, touch, notes_of(place, h, rough, touch))
            if h == 1.:         # the note of another place, which no arm visits otherwise
                play(name + "+wrong note", h, rough, touch, notes_of(place + 5_000_000, h, rough, touch))
        play("rough+touch, never searches", h, 1., True, sweep=False)
    for rough in (.05, .1, .2, .5):
        play(f"rough {rough}", 1., rough, False)
    return rows


if __name__ == "__main__":
    out, first, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    done = set()
    if os.path.exists(out):     # an interrupted run goes on where it stopped; a place is written whole or not at all
        done = {json.loads(line)["place"] for line in open(out)}
    todo = [p for p in range(first, first + n) if p not in done]
    with Pool(int(sys.argv[4]) if len(sys.argv) > 4 else 4) as pool, open(out, "a") as f:
        for rows in pool.imap_unordered(one, todo):
            f.write("".join(json.dumps(r) + "\n" for r in rows))
            f.flush()
