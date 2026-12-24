"""Q06's search on the walking network, started from its own result and from stands reached by the tuned get-up.

    GETUP=FOLDER es_walk.py inputs|lowrank OUT --minutes M

--start goes on from another network. Gains are against the start.
"""
import sys

import fast

sys.path.append(str(fast.HERE.parents[1] / "Q06-g1-tune-the-net" / "tools"))
import es  # noqa: E402

START = sys.argv[sys.argv.index("--start") + 1] if "--start" in sys.argv else fast.WALK_FOLDER
es.Net = lambda folder=START: fast.Net(folder)
if __name__ == "__main__":
    if "--start" not in sys.argv:
        sys.argv += ["--start", str(fast.WALK_FOLDER)]
    es.main()
