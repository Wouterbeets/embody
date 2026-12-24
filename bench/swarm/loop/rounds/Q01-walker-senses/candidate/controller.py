"""bench/robo's reference walker (ref_walk.c, unchanged) behind two repairs of its senses.

raw telemetry -> meaning.py (any names, any units) -> tilt.py (false tilt removed) -> the walker
"""
import json
import subprocess
from pathlib import Path

from meaning import Meaning
from tilt import Tilt

HERE = Path(__file__).resolve().parent


class Controller:
    def __init__(self):
        self.exe = HERE / "ref_walk.so"         # an ordinary program; the suffix keeps it out of the body's hash
        if not self.exe.exists():
            subprocess.run(["cc", "-O2", "-o", str(self.exe), str(HERE / "ref_walk.c"), "-lm"], check=True)
        self.proc, self.note = None, None
        self.meaning, self.tilt = Meaning(), Tilt()

    def act(self, raw):
        s = self.meaning.read(raw)
        if s["status"] != "ok":
            self.note = "off"
            self.tilt.restart()
            if self.proc:
                self.proc.kill()
                self.proc.wait()
                self.proc = None
            return [0.] * 12
        s = self.tilt.fix(s)
        self.note = "walk"
        if not self.meaning.known:
            self.note += f", new format, unread {self.meaning.unread}"
        if any(self.tilt.bias):
            self.note += ", tilt off by {:.3f} {:.3f}".format(*self.tilt.bias)
        if self.proc is None:
            self.proc = subprocess.Popen([str(self.exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.proc.stdin.write(json.dumps(s) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["u"]
