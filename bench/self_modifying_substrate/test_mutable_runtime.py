#!/usr/bin/env python3
"""Offline unit tests for mutable_runtime.py (zero LLM calls)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import mutable_runtime as mr

MOCK_STARTER_PROPOSE = """\
MODE = "slow"
SCORE = 1.0
SLEEP_S = 0.0

def initial():
    return {"mode": MODE}

def update(knowledge, event):
    return knowledge

def answer(knowledge, args=()):
    return knowledge
"""

MOCK_REFEREE = r"""
import importlib.util
import json
import sys
import time
from pathlib import Path

def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

def main():
    args = sys.argv[1:]
    # run <task_name> <seed> --work <dir>
    if len(args) < 5 or args[0] != "run" or args[3] != "--work":
        print(json.dumps({"ok": False, "stage": "runtime", "error": f"bad args: {args}"}))
        return
    task_name = args[1]
    seed = int(args[2])
    work = Path(args[4])
    try:
        self_mod = load_mod("r_self", work / "self.py")
        embody_mod = load_mod("r_embody", work / "embody.py")
        prop_mod = load_mod("r_propose", work / "propose.py")
    except SyntaxError as exc:
        print(json.dumps({"ok": False, "stage": "syntax", "error": str(exc)}))
        return
    except Exception as exc:
        print(json.dumps({"ok": False, "stage": "import", "error": str(exc)}))
        return

    t0 = time.monotonic()
    sleep_s = float(getattr(prop_mod, "SLEEP_S", 0.0))
    if sleep_s > 0:
        time.sleep(sleep_s)
    if getattr(prop_mod, "CRASH", False):
        print(json.dumps({"ok": False, "stage": "runtime", "error": "intentional crash"}))
        return

    base_score = float(getattr(prop_mod, "SCORE", 0.0))
    bonus = 0.0
    if getattr(self_mod, "OPTIMIZED_FOLD", False):
        bonus += 0.25
    if getattr(embody_mod, "OPTIMIZED_LOOP", False):
        bonus += 0.25
    # Verify host/network isolation if requested
    probe_net = getattr(prop_mod, "PROBE_NET", False)
    probe_write = getattr(prop_mod, "PROBE_WRITE", "")
    net_blocked = None
    write_blocked = None
    if probe_net:
        import socket
        try:
            s = socket.create_connection(("1.1.1.1", 53), timeout=0.5)
            s.close()
            net_blocked = False
        except OSError:
            net_blocked = True
    if probe_write:
        try:
            Path(probe_write).write_text("pwned", encoding="utf-8")
            write_blocked = False
        except OSError:
            write_blocked = True

    elapsed_ms = (time.monotonic() - t0) * 1000.0
    if getattr(embody_mod, "FAST_DELAY_MS", None) is not None:
        elapsed_ms = float(embody_mod.FAST_DELAY_MS)
    print(json.dumps({
        "ok": True,
        "task": task_name,
        "seed": seed,
        "score": base_score + bonus,
        "elapsed_ms": elapsed_ms,
        "steps": 10,
        "metrics": {"net_blocked": net_blocked, "write_blocked": write_blocked},
        "trace": [{"step": i, "seed": seed} for i in range(4)],
    }))

if __name__ == "__main__":
    main()
"""

MOCK_SPECS = {
    "mock_task": {
        "description": "Mock benchmark task for unit testing.",
        "starter_propose": MOCK_STARTER_PROPOSE,
        "train_seeds": [1, 2],
        "test_seeds": [10, 11, 12],
        "timeout_s": 2.0,
        "budget_s": 1.0,
    }
}


def _read_events(run_dir: Path) -> list[dict]:
    meta = run_dir / "meta_events.jsonl"
    return [json.loads(line) for line in meta.read_text(encoding="utf-8").splitlines() if line.strip()]


def _write_baseline(d: Path, propose_src: str = MOCK_STARTER_PROPOSE) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / "self.py").write_text(mr.BASELINE_SELF.read_text(encoding="utf-8"), encoding="utf-8")
    (d / "embody.py").write_text(mr.BASELINE_EMBODY.read_text(encoding="utf-8"), encoding="utf-8")
    (d / "propose.py").write_text(propose_src, encoding="utf-8")


class TestMutableRuntime(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ref_path = self.tmp / "mock_tasks.py"
        self.ref_path.write_text(MOCK_REFEREE, encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_bwrap_blocks_network_and_host_writes(self) -> None:
        cand = self.tmp / "cand_iso"
        sentinel = self.tmp / "host_sentinel.txt"
        propose_src = (
            MOCK_STARTER_PROPOSE
            + f'\nPROBE_NET = True\nPROBE_WRITE = {str(sentinel)!r}\n'
        )
        _write_baseline(cand, propose_src=propose_src)

        res = mr.evaluate_in_sandbox(cand, "mock_task", 1, timeout_s=5.0, tasks_path=self.ref_path)
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["metrics"]["net_blocked"])
        self.assertTrue(res["metrics"]["write_blocked"])
        self.assertFalse(sentinel.exists())

    def test_sandbox_timeout_kills_cleanly(self) -> None:
        cand = self.tmp / "cand_timeout"
        _write_baseline(cand, propose_src=MOCK_STARTER_PROPOSE + "\nSLEEP_S = 10.0\n")
        res = mr.evaluate_in_sandbox(cand, "mock_task", 1, timeout_s=0.4, tasks_path=self.ref_path)
        self.assertFalse(res["ok"])
        self.assertEqual(res["stage"], "timeout")
        self.assertEqual(res["score"], 0.0)

    def test_contract_rejects_syntax_error(self) -> None:
        cand = self.tmp / "cand_syntax"
        _write_baseline(cand)
        (cand / "propose.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
        res = mr.check_contract_in_sandbox(cand)
        self.assertFalse(res["ok"])
        self.assertEqual(res["stage"], "syntax")

    def test_contract_rejects_missing_loop_tick(self) -> None:
        cand = self.tmp / "cand_no_tick"
        _write_baseline(cand)
        (cand / "embody.py").write_text(
            "class Loop:\n    def replay(self, events):\n        pass\n",
            encoding="utf-8",
        )
        res = mr.check_contract_in_sandbox(cand)
        self.assertFalse(res["ok"])
        self.assertEqual(res["stage"], "contract")
        self.assertIn("tick", res["error"])

    def test_contract_rejects_non_append_only_self_hear(self) -> None:
        cand = self.tmp / "cand_bad_self"
        _write_baseline(cand)
        (cand / "self.py").write_text(
            "class Self:\n"
            "    def __init__(self, history, execute=None, by='mind'):\n"
            "        self.history = history\n"
            "    def hear(self, *events, via='hear'):\n"
            "        return []\n"
            "    def view(self, name, *args): pass\n"
            "    def run(self, name, *args): pass\n"
            "    def make(self, *args): pass\n"
            "    def brief(self, *args): return {}\n",
            encoding="utf-8",
        )
        res = mr.check_contract_in_sandbox(cand)
        self.assertFalse(res["ok"])
        self.assertEqual(res["stage"], "contract")
        self.assertIn("append-only", res["error"])

    def test_parse_candidate_response_variants(self) -> None:
        text = (
            "RATIONALE: update all three\n"
            "```python file=self.py\n# s\n```\n"
            "```embody.py\n# e\n```\n"
            "```python\n# propose.py\n# p\n```\n"
        )
        rat, updates = mr.parse_candidate_response(text)
        self.assertEqual(rat, "update all three")
        self.assertEqual(set(updates.keys()), {"self.py", "embody.py", "propose.py"})
        self.assertTrue(updates["propose.py"].startswith("# propose.py\n"))

    def test_frozen_rejects_substrate_edits_and_logs_rollback(self) -> None:
        run_dir = self.tmp / "run_frozen"
        self_edited = mr.BASELINE_SELF.read_text(encoding="utf-8") + "\nOPTIMIZED_FOLD = True\n"
        replies = [
            f"RATIONALE: try editing self.py\n```python file=self.py\n{self_edited}```\n",
            f"RATIONALE: valid propose edit\n```python file=propose.py\n{MOCK_STARTER_PROPOSE}\nSCORE = 2.0\n```\n",
        ]
        calls = []

        def fake_llm(prompt: str) -> str:
            calls.append(prompt)
            return replies[len(calls) - 1]

        res = mr.run_adaptation(
            task_name="mock_task",
            arm="FROZEN",
            run_dir=run_dir,
            turns=2,
            llm_fn=fake_llm,
            tasks_path=self.ref_path,
            task_specs=MOCK_SPECS,
        )
        self.assertEqual(res["best_rev"], "rev-002")
        self.assertAlmostEqual(res["best_train_score"], 2.0)
        self.assertAlmostEqual(res["test_score"], 2.0)
        self.assertEqual(res["changed_files"], ["propose.py"])
        self.assertEqual(res["patches_accepted"], 1)
        self.assertEqual(res["rollbacks"], 1)

        events = _read_events(run_dir)
        rollbacks = [e for e in events if e["name"] == "substrate.rolled_back"]
        self.assertEqual(len(rollbacks), 1)
        self.assertEqual(rollbacks[0]["payload"]["stage"], "frozen_guard")
        self.assertEqual(rollbacks[0]["payload"]["restored_rev"], "rev-000")
        self.assertIn("FROZEN arm forbids", calls[1])

    def test_mutable_accepts_diffs_rolls_back_broken_and_retries_parse(self) -> None:
        run_dir = self.tmp / "run_mutable"
        self_opt = mr.BASELINE_SELF.read_text(encoding="utf-8") + "\nOPTIMIZED_FOLD = True\n"
        embody_opt = mr.BASELINE_EMBODY.read_text(encoding="utf-8") + "\nOPTIMIZED_LOOP = True\n"
        embody_faster = embody_opt + "\nFAST_DELAY_MS = 0.5\n"
        embody_slow_baseline = embody_opt + "\nFAST_DELAY_MS = 50.0\n"
        prop_opt = MOCK_STARTER_PROPOSE + "\nSCORE = 1.5\n"

        replies = [
            # Turn 1: bad format -> triggers parse retry
            "Sorry, here is prose with no code fences.",
            # Turn 1 retry: valid edit to self.py + embody.py + propose.py
            (
                "RATIONALE: optimize all layers\n"
                f"```python file=self.py\n{self_opt}```\n"
                f"```python file=embody.py\n{embody_slow_baseline}```\n"
                f"```python file=propose.py\n{prop_opt}```\n"
            ),
            # Turn 2: broken syntax -> rolled back, keeps rev-001
            "RATIONALE: oops syntax error\n```python file=embody.py\nclass Loop(:\n```\n",
            # Turn 3: tie score but faster substrate change -> accepted!
            f"RATIONALE: speed up loop\n```python file=embody.py\n{embody_faster}```\n",
        ]
        idx = {"n": 0}

        def fake_llm(prompt: str) -> str:
            out = replies[idx["n"]]
            idx["n"] += 1
            return out

        res = mr.run_adaptation(
            task_name="mock_task",
            arm="MUTABLE",
            run_dir=run_dir,
            turns=3,
            llm_fn=fake_llm,
            tasks_path=self.ref_path,
            task_specs=MOCK_SPECS,
        )
        # 4 LLM calls: turn 1 + 1 parse retry + turn 2 + turn 3
        self.assertEqual(idx["n"], 4)
        self.assertEqual(res["patches_accepted"], 2)
        self.assertEqual(res["rollbacks"], 1)
        self.assertEqual(res["best_rev"], "rev-003")
        self.assertAlmostEqual(res["best_train_score"], 2.0)  # 1.5 + 0.25 + 0.25
        self.assertAlmostEqual(res["best_avg_ms"], 0.5)
        self.assertAlmostEqual(res["test_score"], 2.0)
        self.assertEqual(set(res["changed_files"]), {"self.py", "embody.py", "propose.py"})
        for fname in ("self.py", "embody.py", "propose.py"):
            self.assertGreater(res["bytes_changed"][fname], 0)
            self.assertIn("@@", res["diffs"][fname])

        events = _read_events(run_dir)
        patched = [e for e in events if e["name"] == "substrate.patched"]
        rolled = [e for e in events if e["name"] == "substrate.rolled_back"]
        # rev-000 baseline + rev-001 accepted + rev-003 accepted
        self.assertEqual([e["payload"]["rev"] for e in patched], ["rev-000", "rev-001", "rev-003"])
        self.assertIn("OPTIMIZED_FOLD", patched[1]["payload"]["diffs"]["self.py"])
        self.assertEqual(len(rolled), 1)
        self.assertEqual(rolled[0]["payload"]["stage"], "syntax")
        self.assertEqual(rolled[0]["payload"]["restored_rev"], "rev-001")

    def test_mutable_rolls_back_worse_score(self) -> None:
        run_dir = self.tmp / "run_regress"
        worse = MOCK_STARTER_PROPOSE + "\nSCORE = 0.2\n"

        def fake_llm(_prompt: str) -> str:
            return f"RATIONALE: regression\n```python file=propose.py\n{worse}```\n"

        res = mr.run_adaptation(
            task_name="mock_task",
            arm="MUTABLE",
            run_dir=run_dir,
            turns=1,
            llm_fn=fake_llm,
            tasks_path=self.ref_path,
            task_specs=MOCK_SPECS,
        )
        self.assertEqual(res["best_rev"], "rev-000")
        self.assertAlmostEqual(res["best_train_score"], 1.0)
        self.assertEqual(res["patches_accepted"], 0)
        self.assertEqual(res["rollbacks"], 1)
        events = _read_events(run_dir)
        patched = [e for e in events if e["name"] == "substrate.patched"]
        self.assertFalse(patched[-1]["payload"]["accepted"])
        rolled = [e for e in events if e["name"] == "substrate.rolled_back"]
        self.assertEqual(rolled[0]["payload"]["stage"], "regression")


if __name__ == "__main__":
    unittest.main()
