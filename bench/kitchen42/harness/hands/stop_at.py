import json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
UNIT, LIMIT = D.name, float(sys.argv[1])
DRY = "dry" in sys.argv


def active():
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", UNIT]).returncode == 0


def children(word):
    main = subprocess.run(["systemctl", "--user", "show", UNIT, "-p", "MainPID", "--value"], capture_output=True, text=True).stdout.strip()
    pids = subprocess.run(["pgrep", "-P", main, "-f", word], capture_output=True, text=True).stdout.split()
    return [int(p) for p in pids]


if DRY:
    print("world", children("observe_world.py"), "mind", children("/opt/claude/claude"))
    sys.exit()
while active():
    try:
        wall = json.loads((D / "world_live.json").read_text())["wall_s"]
    except (OSError, ValueError, KeyError):
        wall = 0
    if wall >= LIMIT:
        for pid in children("observe_world.py"):
            os.kill(pid, signal.SIGINT)
        time.sleep(5)
        for pid in children("/opt/claude/claude"):
            os.killpg(pid, signal.SIGTERM)
        break
    time.sleep(5)
for _ in range(900):
    if not active():
        break
    time.sleep(1)
if not active():
    subprocess.run(["systemctl", "--user", "stop", UNIT + "-sim", UNIT + "-dojo"])
