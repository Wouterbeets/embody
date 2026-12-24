"""Published work that this experiment uses, at one commit. Others keep changing those folders."""
import os
import subprocess
from pathlib import Path

COMMIT = "0a14fbf591202e0844af5770032ad408df26941c"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PIN = Path(os.environ.get("SR_PIN", Path.home() / "sr-pin"))
if not PIN.exists():
    subprocess.run(["git", "-C", str(REPO), "worktree", "add", "-q", "--detach", str(PIN), COMMIT], check=True)
SPORTS = PIN / "bench/swarm/sports"
HH = Path(os.environ.get("HH", REPO.parent / "hypothesis-harness"))
