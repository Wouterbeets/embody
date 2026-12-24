"""bench/robo's hand-tuned reference walker (ref_walk.c, unchanged), restarted after every fall."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Controller:
    def __init__(self):
        self.exe = HERE / "ref_walk.so"         # an ordinary program; the suffix keeps it out of the body's hash
        if not self.exe.exists():
            subprocess.run(["cc", "-O2", "-o", str(self.exe), str(HERE / "ref_walk.c"), "-lm"], check=True)
        self.proc, self.note = None, None

    def act(self, s):
        if s.get("status") != "ok":             # fallen, or a telemetry format this body has never seen
            self.note = "off"
            if self.proc:
                self.proc.kill()
                self.proc.wait()
                self.proc = None
            return [0.] * 12
        self.note = "walk"
        if self.proc is None:
            self.proc = subprocess.Popen([str(self.exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.proc.stdin.write(json.dumps(s) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["u"]
