#!/usr/bin/env python3
"""Be the mind of one harness run.  play.py start ID VERSION WORLD SEED | next ID | done ID"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

here = Path(__file__).resolve().parent
cmd, rid, *rest = sys.argv[1:]
root = Path(os.environ.get("PLAY", "/tmp/play")) / rid


def wait():
    for _ in range(900):
        if (root / "result.json").exists():
            return print("FINISHED. The run is over. Nothing more to do.")
        if (root / "prompt.md").exists():
            text = (root / "prompt.md").read_text()
            (root / "prompt.md").rename(root / "prompt.seen")
            return print(text)
        time.sleep(0.1)
    print("Still running. Call next again.")


if cmd == "start":
    version, world, seed = rest
    root.mkdir(parents=True)
    env = {**os.environ, "MAILBOX": str(root)}
    subprocess.Popen([sys.executable, str(here / "play.py"), "serve", rid, version, world, seed], env=env,
                     stdout=(root / "log").open("w"), stderr=subprocess.STDOUT, start_new_session=True)
    wait()
elif cmd == "serve":
    version, world, seed = rest
    sys.path.insert(0, str(here / version))
    from hh.runner import RunConfig, run_harness

    def mailbox(server):
        while True:
            conn, _ = server.accept()
            text = b""
            while chunk := conn.recv(65536):
                text += chunk
            text = text.decode().replace("`/work`", f"`{root}/run/try`").replace("`/history/", f"`{root}/run/history/")
            (root / "answered").unlink(missing_ok=True)
            (root / "prompt.tmp").write_text(text)
            (root / "prompt.tmp").rename(root / "prompt.md")
            while not (root / "answered").exists():
                time.sleep(0.1)
            conn.close()

    server = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=mailbox, args=(server,), daemon=True).start()
    row = {"version": version, "world": world, "seed": int(seed), "id": rid}
    try:
        s = run_harness(RunConfig(
            world=here / "worlds.py", mind_cmd=[sys.executable, str(here / "mailmind.py"), str(server.getsockname()[1])],
            run_dir=root / "run", max_wakes=int(os.environ.get("BUDGET", 10)), use_bwrap=True, mind_timeout_s=1800,
            world_env=(("WORLD", world), ("SEED", seed), ("OUT", "-"))))
        row |= {k: s[k] for k in ("steps", "wakes", "promotions", "rejections", "kept", "missed")}
        sys.stderr.flush()
        row |= json.loads((root / "log").read_text().split("SCORE ")[1].splitlines()[0])
    except Exception as exc:
        row |= {"score": 0.0, "crash": repr(exc)}
    (root / "result.json").write_text(json.dumps(row))
elif cmd == "next":
    wait()
elif cmd == "done":
    (root / "answered").touch()
    time.sleep(0.3)
    wait()
