#!/usr/bin/env python3
"""A whole kitchen visit as a hypothesis-harness world: 500 Hz, full motor telemetry, head camera, all eight tasks.

It reuses the frozen visit.py up to the point where the scene is loaded, so the world is the one the baseline is scored in.
One state line per 2 ms tick. Extra keys: `held` (tasks held so far), `spec` on the first line, `frame` (base64 zlib RGB, 320x240) when the camera has a new image,
`receipt` on the last line. Settings come from KW_LAYOUT, KW_TASKS, KW_CAP_S (simulated seconds), KW_STYLE, KW_SEED and KW_VISIT (path of visit.py)."""
import base64, contextlib, json, os, sys, tempfile, zlib
from pathlib import Path
from hh import World


class KitchenWorld(World):
    def reset(self):
        self.cap = float(os.environ.get("KW_CAP_S", "60"))
        src = Path(os.environ["KW_VISIT"]).read_text().split("load_s = ")[0]
        sys.argv = ["visit.py", "--body", "/tmp", "--layout", os.environ.get("KW_LAYOUT", "54"), "--out", tempfile.mkdtemp(),
                    "--tasks", os.environ.get("KW_TASKS", ""), "--cap-s", str(self.cap),
                    "--style", os.environ.get("KW_STYLE") or os.environ.get("KW_LAYOUT", "54"), "--seed", os.environ.get("KW_SEED", "777")]
        self.g = {"__name__": "visit", "__file__": os.environ["KW_VISIT"]}
        with contextlib.redirect_stdout(sys.stderr):        # stdout is the protocol
            exec(compile(src, "visit.py", "exec"), self.g)
        self.w, self.seq = self.g["w"], None
        s = self.tick()
        s["spec"] = json.loads(Path("view/spec.json").read_text())
        return s

    def tick(self):
        with contextlib.redirect_stdout(sys.stderr):
            s = self.w.step()
        self.g["clock"].ticks += 1
        s["held"] = len(self.g["ow"].holds)
        if s["retina"]["seq"] != self.seq:
            self.seq = s["retina"]["seq"]
            raw = Path("view/retina/retina.bin").read_bytes()[64:]
            head = b"".join(raw[r * 2880:r * 2880 + 960] for r in range(240))
            s["frame"] = base64.b64encode(zlib.compress(head, 1)).decode()
        return s

    def step(self, action):
        if self.over:
            return None
        if action:
            self.w.apply_command(action)
        s = self.tick()
        holds = self.g["ow"].holds
        if len(holds) == len(self.g["tasks"]) or self.w.total_ticks * .002 >= self.cap:
            self.over = True
            s["receipt"] = dict(layout=self.w.layout_id, held=len(holds), holds=dict(holds), falls=self.w.fall_count,
                                invalid=self.w.invalid_ticks, sim_s=round(self.w.total_ticks * .002, 1))
        return s

    over = False


if __name__ == "__main__":
    raise SystemExit(KitchenWorld().run())
