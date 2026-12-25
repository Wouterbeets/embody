"""What limits the pace on level ground without trouble: pace.py SEARCH.json NAME=VALUE,... ..."""
import sys

import fast
from sweep import rows

if __name__ == "__main__":
    specs = sys.argv[2:]
    trials = [("new_firmware", 630000 + i) for i in range(6)]
    r = fast.run(rows(fast.load(sys.argv[1]), specs), trials, mode=7, seconds=20, relief=False, events=(), delays=(5., 2))
    for s, x in zip(specs, r):
        print(f"{s}: {(x[:, fast.PROGRESS] / x[:, fast.UPTIME] / 20).mean():.2f} m/s, falls {x[:, fast.FALLS].mean():.2f}, step {(x[:, fast.PROGRESS] / x[:, fast.UPTIME] / 20 / x[:, fast.STEPS]).mean():.2f} m, slide {x[:, fast.SLIDE].mean():.2f}, effort {x[:, fast.EFFORT].mean():.3f}, skated {x[:, fast.SKATED].mean():.1f}")
