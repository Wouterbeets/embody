"""How a walker holds up under delays it was not tuned for, with a fixed guess and with its own measurement: delay.py N SEARCH.json ..."""
import sys

import fast

if __name__ == "__main__":
    trials = [(f, 720000 + i) for f in fast.FAMILIES for i in range(int(sys.argv[1]))]
    for path in sys.argv[2:]:
        p = fast.load(path)
        for name, d in (("none", (.01, 0)), ("drawn", None), ("8 + 8 ms", (8., 4)), ("10 + 10 ms", (10., 5))):
            for measure in (0, 1):
                q = p.copy()
                q[fast.NAMES.index("MEASURE")] = measure
                print(path.split("/")[-1], "| delay", name, "| measured" if measure else "| guessed ", "|", fast.table(fast.run(q, trials, mode=1, delays=d)[0], trials), flush=True)
