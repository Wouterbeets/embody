#!/usr/bin/env python3
"""Q25's practice server for this round: four faults in a row, half of the repairers with a `regress` command, half without.

    chains.py serve ROOT | chain ROOT BLOCK ARM SEED FAULT... | prompt ROOT WHO | start ROOT WHO | finish ROOT WHO

ARM is `with` or `without`. Everything not here is ../Q25-how-patchable/repair.py. All plays count against the budget, those of `regress` too.
"""
import gzip
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("q25_repair", HERE.parent / "Q25-how-patchable/repair.py")
q25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(q25)
_spec = importlib.util.spec_from_file_location("q35_faults", HERE / "faults.py")
faults = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(faults)
loop = q25.loop

BODY = "rhythm"
q25.HERE, q25.faults = HERE, faults
q25.TRIALS, q25.MINUTES, q25.SEED_LIMIT = 240, 25, 1_000_000
q25.CHAIN = q25.CHAIN.replace("15 new minutes and 20 new trials", "25 new minutes and 240 new trials")
q25.SPEC["run"] = ["{python}", str(HERE / "faults.py"), "{body}", "{family}", "{seed}", "{log}"]
q25.SPEC["families"] = ["plain"]


def chain(root, block, arm, seed, *kinds):
    before = set((root / "minds").glob("*"))
    q25.make(root, block, BODY, seed, list(kinds), True)
    who = (set((root / "minds").glob("*")) - before).pop().name
    (root / "private" / f"{who}.arm").write_text(arm)
    if arm == "with":
        with (root / "minds" / who / "INTERFACE.md").open("a") as f:
            f.write((HERE / "REGRESS.md").read_text())


class Server(q25.Server):
    def answer(self, who, do):
        arm = self.root / "private" / f"{who}.arm"
        if do[0] == "regress" and arm.exists() and arm.read_text() == "with":
            yield from self.regress(who)
        else:
            yield from super().answer(who, do)

    def regress(self, who):
        stage = q25.stage_of(self.root, who)
        r, key = loop.read(q25.record(self.root, who)), (who, stage)
        if self.minutes(who, stage) >= q25.MINUTES or (self.root / "private" / f"{who}.end-{stage}").exists():
            yield "time is up: body/ as it was at 25 minutes is your entry"
            return
        if self.used.get(key, 0) >= q25.TRIALS:
            yield "no trials left"
            return
        now = q25.body_copy(self.root / "minds" / who / "body", self.root / "private/sent" / f"{who}-{stage}-regress-{self.used.get(key, 0)}")
        parent = self.root / "private/entries" / f"{who}-{stage - 1}" if stage else HERE / "bodies" / BODY
        if loop.digest_of(now) == loop.digest_of(parent):
            yield "body/ is still what it was at the start of this repair"
            return
        run = q25.SPEC["run"]
        cases = {c: {"family": {"plain": "clean"}.get(c, c), "run": run} for c in q25.WORKING}
        cases.update({f"failing{i + 1}": {"family": f, "run": run} for i, f in enumerate(r["faults"][:stage])})
        store, lines = self.root / "private/regress" / who, []
        count = lambda: sum(1 for _ in store.glob("*/*/[0-9]*.json"))
        had, start = count(), self.minutes(who, stage)
        with self.lock:
            gate = self.gates.setdefault(who, q25.threading.Semaphore(q25.EACH))
        for _ in range(q25.EACH):
            gate.acquire()
        try:
            got = loop.regress(q25.SPEC, parent, now, cases, store, q25.EACH, say=lines.append)
        finally:
            gate.release(q25.EACH)
        played = count() - had
        with self.lock:
            self.used[key] = self.used.get(key, 0) + played
            with (self.root / "private/trials.jsonl").open("a") as fh:
                for i in range(played):
                    fh.write(json.dumps({"who": who, "stage": stage, "regress": True}) + "\n")
            with (self.root / "private/regress.jsonl").open("a") as fh:
                fh.write(json.dumps({"who": who, "stage": stage, "from": start, "to": self.minutes(who, stage), "played": played, "sha": loop.digest_of(now)[:16], "got": got}) + "\n")
        for line in lines:
            yield line
        for case, x in got.items():
            if x["verdict"] != "held" and x["worst"][1] > 0:
                log = next(store.glob(f"{loop.digest_of(now)[:16]}*/{case}/{x['worst'][0]}.jsonl.gz"), None)
                if log:
                    text = gzip.open(log, "rt").read().splitlines()
                    end = json.loads(text[-1])
                    end.get("result", {}).pop("family", None)
                    name = f"{stage + 1}-regress-{case}-{x['worst'][0]}.jsonl"
                    (self.root / "minds" / who / "logs" / name).write_text("\n".join([*text[:-1], json.dumps(end)]) + "\n")
                    yield f"log of the worst {case} trial: logs/{name}"
        yield from ("over a limit: " + x for x in loop.beyond(q25.SPEC, got))
        yield f"used {self.used[key]} of {q25.TRIALS} trials and {self.minutes(who, stage):.1f} of {q25.MINUTES} minutes"


if __name__ == "__main__":
    what, root = sys.argv[1], Path(sys.argv[2]).resolve()
    (root / "private").mkdir(parents=True, exist_ok=True)
    q25.Server = Server
    {"serve": q25.serve, "chain": chain, "prompt": q25.prompt, "start": q25.start, "finish": q25.finish}[what](root, *sys.argv[3:])
