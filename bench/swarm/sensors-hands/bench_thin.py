"""bench.py with a thin object as the target of every kitchen, for the question what the cells add to the grasp.

    python bench_thin.py --body DIR --arm touch|blind|trust --seed 500 --out runs/x      # logs go to runs/x/ARM

touch, blind: grasp.py as it is, as in bench.py. trust: blind, except for the rule by which it calls its hand empty. grasp.py's blind rule is
a fixed finger angle, and that angle takes a held banana for an empty hand (runs/thin-500-563/WHY.md). trust calls the hand empty only if the
fingers met nothing while closing; otherwise it lifts and carries as planned. It never reads a cell. Its receipts say "blind", the folder says trust.
"""
import runpy
import sys
from pathlib import Path

import plain_kitchen as K

HERE = Path(__file__).resolve().parent
# half sizes in m, kg; every name is one grasp.py takes from above. The banana is the world's own.
THIN = {
    "banana": K.THINGS["banana"],
    "carrot": ([(K.CAP, (0.014, 0.060, 0), (0, 0, 0), (0.7071, 0, 0.7071, 0))], 0.08, 0.014),
    "cucumber": ([(K.CAP, (0.020, 0.085, 0), (0, 0, 0), (0.7071, 0, 0.7071, 0))], 0.25, 0.020),
    "bar": ([(K.BOX, (0.060, 0.0175, 0.012), (0, 0, 0), None)], 0.045, 0.012),
}
KINDS = list(THIN)


def main():
    arm, seed = (sys.argv[sys.argv.index(k) + 1] for k in ("--arm", "--seed"))
    out = sys.argv.index("--out") + 1
    kind = KINDS[int(seed) % len(KINDS)]
    K.THINGS.update(THIN)
    World, Player = K.PlainKitchen, K.Player
    K.PlainKitchen = lambda s, senses=(): World(s, senses, target=kind)

    def player(w, body, s):
        p = Player(w, body, s)
        servo = p.body.ctx.modules["task"].servo
        assert servo.mode == ("touch" if arm == "touch" else "blind")
        if arm == "trust":
            servo._empty = lambda state: False      # "met nothing while closing" is judged beside it, in _advance, and stays
        return p
    K.Player = player
    sys.argv[out] = str(Path(sys.argv[out]) / arm)
    if arm == "trust":
        sys.argv[sys.argv.index("--arm") + 1] = "blind"
    runpy.run_path(str(HERE / "bench.py"), run_name="__main__")


if __name__ == "__main__":
    main()
