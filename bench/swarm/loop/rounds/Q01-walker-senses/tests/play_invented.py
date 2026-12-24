#!/usr/bin/env python3
"""play.py's new_firmware family, but the update brings a format that nobody has seen.

    play_invented.py BODY SEED LEVEL [KIND] [LOG]     LEVEL 0: the format doesn't change (the ceiling)
"""
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[3] / "kit" / "robo12"), str(Path(__file__).resolve().parent)]
import play  # noqa: E402
from formats import Invented  # noqa: E402


def main(body, seed, level, kind=None, log=None):
    fmt = Invented(seed, level, kind or None) if level else None

    class World(play.LiveHumanoid):
        def obs(self):
            new, self.schema = self.schema != 1, 1
            s = super().obs()
            self.schema = 2 if new else 1
            if new and kind == "silent_units":
                k = 57.29578
                return dict(s, q=[round(v * k, 3) for v in s["q"]], dq=[round(v * k, 3) for v in s["dq"]])
            return fmt(s) if new and fmt else s

    play.LiveHumanoid = World
    return play.run(body, "new_firmware", seed, log)


if __name__ == "__main__":
    a = sys.argv
    print(json.dumps(main(a[1], int(a[2]), int(a[3]), *a[4:])))
