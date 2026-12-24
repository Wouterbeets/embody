#!/usr/bin/env python3
"""The mind's side of the desk, one command per choice. See BODY.md."""
import json
import re
import sys
import time
from pathlib import Path

RUN = Path(__file__).resolve().parent
box, old = RUN / "try/.mindbox", None
if len(sys.argv) > 1:
    letter, old = (box / "letter").read_text(), (box / "letter").stat().st_mtime_ns
    s = json.loads(re.search(r"\*\*Current state:\*\* `(.*)`\n", letter)[1])
    f = RUN / "try/answers.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), f"{s['subject']}/{s['turn']}": json.loads(sys.argv[1])}, indent=0))
    (box / "done").touch(exist_ok=False)
end = time.monotonic() + 110
while time.monotonic() < end:
    if (RUN / "finished").exists():
        print("No more requests. You are done."); break
    try:
        new = (box / "letter").stat().st_mtime_ns != old and not (box / "done").exists()
        letter = (box / "letter").read_text()
    except FileNotFoundError:
        new = False
    if new:
        no = re.search(r"## Your last edit was not promoted\n```text\n(.*?)\n```", letter, re.S)
        if no:
            print("Your answer could not be used:", no[1].strip().splitlines()[-1])
        s = json.loads(re.search(r"\*\*Current state:\*\* `(.*)`\n", letter)[1])
        print(json.dumps({k: s[k] for k in s if k != "turn"}, indent=1)); break
    time.sleep(.05)
else:
    print("Nothing yet. Run `python3 mind.py` again.")
