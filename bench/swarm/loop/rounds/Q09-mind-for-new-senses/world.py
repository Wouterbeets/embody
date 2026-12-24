#!/usr/bin/env python3
"""The world `hh` runs: one step is 8 fresh trials of one trouble, played by the body that is live at that moment.

    Q09_RUN      the run folder of hh          Q09_VARIANT  which trouble (never shown to the body or the mind)
    Q09_STORE    where results are kept
"""
import os
import shutil
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hh import World  # noqa: E402
from score import play  # noqa: E402

RUN, VARIANT, STORE = Path(os.environ["Q09_RUN"]), os.environ["Q09_VARIANT"], Path(os.environ["Q09_STORE"])
RULE = Path(__file__).resolve().parent / "rule"
BATCHES, TRIALS, SLACK = 4, 8, .05


class Senses(World):
    batch = 0

    def reset(self):
        again = int(os.environ.get("Q09_RESUME", 0))
        if not again:
            return {"batch": 0, "ok": False}
        self.batch = again - 1              # the machine went down while a mind was awake: show the failed batch once more
        return self.step("walk")

    def step(self, action):
        if action is None or self.batch == BATCHES:
            return None
        self.batch += 1
        seeds = [100000 * self.batch + i for i in range(TRIALS)]
        clean = play(STORE, RULE, [("clean", s) for s in seeds])
        body = RUN / "walker-now"           # a copy under a fixed name, because hh swaps the body's folder
        shutil.rmtree(body, ignore_errors=True)
        shutil.copytree(RUN / "body" / "walker", body)
        full = [(VARIANT, s) for s in seeds[:2]]
        got = play(STORE, body, [(VARIANT, s) for s in seeds], full)
        logs = RUN / "logs" / f"batch-{self.batch}"
        logs.mkdir(parents=True, exist_ok=True)
        from score import digest
        for i, t in enumerate(full, 1):
            shutil.copy(STORE / digest(body) / f"{t[0]}-{t[1]}.full.gz", logs / f"trial-{i}.jsonl.gz")
        mean, best = (statistics.fmean(x["score"] for x in g) for g in (got, clean))
        crashes = [x["crash"] for x in got if "crash" in x]
        out = {"batch": self.batch, "ok": mean >= best - SLACK and not crashes, "score": round(mean, 3), "score_without_the_change": round(best, 3),
               "scores": [round(x["score"], 3) for x in got], "scores_without_the_change": [round(x["score"], 3) for x in clean],
               "falls": [x["falls"] for x in got], "last_notes": sorted({str(x.get("note"))[:400] for x in got})[:3], "logs": str(logs)}
        return dict(out, crash=crashes[0]) if crashes else out


if __name__ == "__main__":
    raise SystemExit(Senses().run())
