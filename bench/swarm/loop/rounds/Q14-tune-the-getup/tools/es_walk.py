"""Q06's search on the walking network, started from its own result and from stands reached by the tuned get-up.

    GETUP=FOLDER es_walk.py inputs|lowrank OUT --minutes M

Gains are against Q06's network, which is also the start.
"""
import sys

import fast

sys.path.append(str(fast.HERE.parents[1] / "Q06-g1-tune-the-net" / "tools"))
import es  # noqa: E402

es.Net = lambda folder=fast.WALK_FOLDER: fast.Net(folder)
if __name__ == "__main__":
    sys.argv += ["--start", str(fast.WALK_FOLDER)]
    es.main()
