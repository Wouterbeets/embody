#!/usr/bin/env python3
"""Let an agent that is already running be the mind of `hh`, when `claude -p` can't sign in.

    hh run WORLD --dir RUN --timeout 3600 -- python3 /abs/path/mindbox.py serve &
    python3 mindbox.py wait RUN       # blocks until the harness wakes; prints the prompt and where to edit
    ...edit RUN/try/propose.py...
    python3 mindbox.py done RUN       # hands the edit to the harness's gate; then wait again

`wait` exits 0 with a wake, 3 when RUN/finished exists, 4 on timeout.
Works with and without bwrap: the letter goes through the one folder both sides can write.
"""
import json
import os
import sys
import time
from pathlib import Path

BOX = ".mindbox"


def serve():
    box = Path(os.environ["HH_WORK"]) / BOX
    box.mkdir()
    prompt = sys.stdin.read()
    tmp = box / "letter.tmp"
    tmp.write_text(prompt)
    tmp.rename(box / "letter")
    try:
        while not (box / "done").exists():
            time.sleep(.1)
    finally:                        # nothing of ours may be promoted into the body
        for p in box.iterdir():
            p.unlink()
        box.rmdir()


def wait(run, limit):
    run, end = Path(run), time.monotonic() + limit
    letter = run / "try" / BOX / "letter"
    while time.monotonic() < end:
        if letter.exists() and not letter.with_name("done").exists():
            print(letter.read_text())
            print(f"\nEdit here: {(run / 'try').resolve()}\nThen run: python3 {Path(__file__).resolve()} done {run}")
            return 0
        if (run / "finished").exists():
            print(json.dumps({"finished": str(run)}))
            return 3
        time.sleep(.1)
    print("no wake yet")
    return 4


if __name__ == "__main__":
    if sys.argv[1:2] == ["serve"]:
        serve()
    elif len(sys.argv) >= 3 and sys.argv[1] == "wait":
        raise SystemExit(wait(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 100))
    elif len(sys.argv) == 3 and sys.argv[1] == "done":
        (Path(sys.argv[2]) / "try" / BOX / "done").touch(exist_ok=False)
    else:
        raise SystemExit(__doc__)
