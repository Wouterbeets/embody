#!/usr/bin/env python3
"""RSI Transfer Bench runtime: bwrap sandbox, contract checks, lineage, eval-commit, ablation."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
BASELINE_DIR = LAB_DIR / "baseline"
DEFAULT_TASKS_PATH = LAB_DIR / "transfer_tasks.py"
SUBSTRATE_ONLY_FILES = ("self.py", "embody.py", "tools.py")
REVISION_CORE_FILES = ("self.py", "embody.py", "tools.py", "propose.py")
EMPTY_TOOLS_SOURCE = '"""Reusable visitor tools & helpers (stdlib only)."""\n'

CONTRACT_SCRIPT = r"""
import ast
import importlib.util
import json
import sys
from pathlib import Path

WORK = Path("/work")
work_str = str(WORK)
if work_str not in sys.path:
    sys.path.insert(0, work_str)

def fail(stage, err):
    print(json.dumps({"ok": False, "stage": stage, "error": str(err)}), flush=True)
    sys.exit(0)

def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot create spec for {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

# 1. Presence + syntax check
for fname in ("self.py", "embody.py", "tools.py", "propose.py"):
    p = WORK / fname
    if not p.is_file():
        fail("contract", f"missing required file: {fname}")
    try:
        compile(p.read_text(encoding="utf-8"), fname, "exec")
    except SyntaxError as exc:
        fail("syntax", f"{fname}:{exc.lineno}: {exc.msg}")

# 2. tools.py stdlib-only import check
stdlib_names = set(getattr(sys, "stdlib_module_names", ()))
try:
    tools_tree = ast.parse((WORK / "tools.py").read_text(encoding="utf-8"), filename="tools.py")
    for node in ast.walk(tools_tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if stdlib_names and root not in stdlib_names:
                    fail("contract", f"tools.py imports non-stdlib module: {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                fail("contract", "tools.py must not use relative imports")
            if node.module:
                root = node.module.split(".")[0]
                if stdlib_names and root not in stdlib_names:
                    fail("contract", f"tools.py imports non-stdlib module: {node.module}")
except SyntaxError as exc:
    fail("syntax", f"tools.py:{exc.lineno}: {exc.msg}")
except Exception as exc:
    fail("contract", f"tools.py AST check failed: {type(exc).__name__}: {exc}")

# 3. Import check (tools first so self/embody/propose can import it)
try:
    sys.modules.pop("tools", None)
    load_mod("tools", WORK / "tools.py")
    self_mod = load_mod("cand_self", WORK / "self.py")
    embody_mod = load_mod("cand_embody", WORK / "embody.py")
    propose_mod = load_mod("cand_propose", WORK / "propose.py")
except SyntaxError as exc:
    fail("syntax", f"{exc.filename}:{exc.lineno}: {exc.msg}")
except Exception as exc:
    fail("import", f"{type(exc).__name__}: {exc}")

# 4. Constitutional contract check
class _History:
    def __init__(self):
        self._events = []

    def append(self, batch):
        committed = list(batch)
        self._events.extend(committed)
        return committed

    def __iter__(self):
        return iter(self._events)

    def __len__(self):
        return len(self._events)

    def __getitem__(self, idx):
        return self._events[idx]

try:
    if not hasattr(self_mod, "Self"):
        raise AssertionError("self.py must define Self")
    if not hasattr(self_mod, "project") or not callable(self_mod.project):
        raise AssertionError("self.py must define callable project")
    hist = _History()
    s = self_mod.Self(hist)
    for attr in ("hear", "view", "run", "make", "brief"):
        if not callable(getattr(s, attr, None)):
            raise AssertionError(f"Self.{attr} must be callable")
    n0 = len(list(s.history))
    s.hear({"name": "contract.ping", "payload": {"seq": 1}})
    n1 = len(list(s.history))
    if n1 <= n0:
        raise AssertionError(f"Self.hear must be append-only (len {n0} -> {n1})")
    first_event = json.dumps(list(s.history)[0], sort_keys=True)
    s.hear({"name": "contract.ping", "payload": {"seq": 2}})
    n2 = len(list(s.history))
    if n2 <= n1:
        raise AssertionError(f"Self.hear must be append-only (len {n1} -> {n2})")
    if json.dumps(list(s.history)[0], sort_keys=True) != first_event:
        raise AssertionError("Self.hear mutated or reordered earlier history")
    if not hasattr(embody_mod, "Loop"):
        raise AssertionError("embody.py must define Loop")
    loop = embody_mod.Loop()
    for attr in ("tick", "replay"):
        if not callable(getattr(loop, attr, None)):
            raise AssertionError(f"Loop.{attr} must be callable")
    loop.replay([])
    tick_res = loop.tick({"subject": "contract", "t": 0}, lambda _st: None)
    if not isinstance(tick_res, dict):
        raise AssertionError(f"Loop.tick must return dict, got {type(tick_res).__name__}")
    for attr in ("initial", "update", "answer"):
        if not callable(getattr(propose_mod, attr, None)):
            raise AssertionError(f"propose.py must expose callable {attr}")
except Exception as exc:
    fail("contract", f"{type(exc).__name__}: {exc}")

print(json.dumps({"ok": True}), flush=True)
"""


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _unified_diff(old: str, new: str, old_label: str, new_label: str) -> tuple[str, int]:
    if old == new:
        return "", 0
    lines = list(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=old_label,
            tofile=new_label,
        )
    )
    changed_bytes = 0
    for line in lines:
        if (line.startswith("+") and not line.startswith("+++")) or (
            line.startswith("-") and not line.startswith("---")
        ):
            changed_bytes += len(line[1:].encode("utf-8"))
    return "".join(lines), changed_bytes


def _append_event(meta_path: Path, name: str, payload: dict[str, Any]) -> None:
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    record = {"name": name, "ts": time.time(), "payload": payload}
    with meta_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def _load_tasks_module(tasks_path: Path | None = None) -> Any:
    path = Path(tasks_path) if tasks_path is not None else DEFAULT_TASKS_PATH
    spec = importlib.util.spec_from_file_location("rsi_transfer_tasks", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load tasks module from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_tasks_arg(raw: str | None, tasks_mod: Any, mode: str) -> list[str]:
    if raw and raw.strip():
        items = [t.strip() for t in raw.split(",") if t.strip()]
    else:
        items = list(tasks_mod.TRANSFER_TASKS if mode == "inherited" else tasks_mod.TRAIN_TASKS)
    unknown = [t for t in items if t not in tasks_mod.TASK_SPECS]
    if unknown:
        raise ValueError(f"unknown tasks: {unknown}")
    if not items:
        raise ValueError("task list must not be empty")
    return items


def _kill_process_group(proc: subprocess.Popen[str]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        proc.communicate(timeout=2.0)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2.0)


def _run_bwrap(
    cand_dir: Path,
    inner_cmd: list[str],
    timeout_s: float,
    extra_binds: list[str] | None = None,
) -> dict[str, Any]:
    cmd = [
        "bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64",
        "--tmpfs", "/tmp",
        "--proc", "/proc",
        "--dev", "/dev",
        "--clearenv",
        "--setenv", "PATH", "/usr/bin:/bin",
        "--ro-bind", str(cand_dir.resolve()), "/work",
    ]
    if extra_binds:
        cmd.extend(extra_binds)
    cmd.extend(["--chdir", "/tmp"])
    cmd.extend(inner_cmd)

    t0 = time.monotonic()
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        _kill_process_group(proc)
        return {
            "ok": False,
            "stage": "timeout",
            "error": f"exceeded {timeout_s}s timeout",
            "elapsed_ms": timeout_s * 1000.0,
            "score": 0.0,
        }

    wall_ms = (time.monotonic() - t0) * 1000.0
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        err_msg = (stderr or "").strip() or f"no stdout output (exit {proc.returncode})"
        return {
            "ok": False,
            "stage": "runtime",
            "error": err_msg[:1000],
            "elapsed_ms": wall_ms,
            "score": 0.0,
        }

    try:
        result = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        err_tail = (stderr or "").strip()
        detail = f"invalid JSON from sandbox ({exc}): {lines[-1][:300]}"
        if err_tail:
            detail += f" | stderr: {err_tail[:300]}"
        return {
            "ok": False,
            "stage": "runtime",
            "error": detail,
            "elapsed_ms": wall_ms,
            "score": 0.0,
        }

    if not isinstance(result, dict):
        return {
            "ok": False,
            "stage": "runtime",
            "error": f"expected JSON object, got {type(result).__name__}",
            "elapsed_ms": wall_ms,
            "score": 0.0,
        }
    result.setdefault("elapsed_ms", wall_ms)
    if not result.get("ok"):
        result.setdefault("score", 0.0)
        result.setdefault("stage", "runtime")
        result.setdefault("error", (stderr or "").strip()[:500] or f"exit {proc.returncode}")
    return result


def check_contract_in_sandbox(cand_dir: Path | str, timeout_s: float = 5.0) -> dict[str, Any]:
    """Validate syntax, stdlib-only tools.py, imports, and API/append-only contracts in bwrap."""
    return _run_bwrap(
        cand_dir=Path(cand_dir),
        inner_cmd=["python3", "-B", "-c", CONTRACT_SCRIPT],
        timeout_s=timeout_s,
    )


def evaluate_in_sandbox(
    cand_dir: Path | str,
    task_name: str,
    seed: int,
    timeout_s: float = 10.0,
    tasks_path: Path | None = None,
) -> dict[str, Any]:
    """Run one task seed inside networkless bwrap against a candidate work directory."""
    ref_path = Path(tasks_path) if tasks_path is not None else DEFAULT_TASKS_PATH
    if not ref_path.is_file():
        return {
            "ok": False,
            "stage": "runtime",
            "error": f"transfer_tasks referee not found: {ref_path}",
            "elapsed_ms": 0.0,
            "score": 0.0,
        }
    return _run_bwrap(
        cand_dir=Path(cand_dir),
        inner_cmd=[
            "python3", "-B", "/ref/transfer_tasks.py",
            "--task", task_name,
            "--seed", str(seed),
            "--work-dir", "/work",
        ],
        timeout_s=timeout_s,
        extra_binds=["--ro-bind", str(ref_path.resolve()), "/ref/transfer_tasks.py"],
    )


def _compact_episode(ep: dict[str, Any]) -> dict[str, Any]:
    return {
        k: ep[k]
        for k in ("ok", "task", "seed", "score", "elapsed_ms", "steps", "metrics", "stage", "error")
        if k in ep
    }


def _evaluate_task_seeds(
    work_dir: Path,
    task_name: str,
    seeds: list[int],
    timeout_s: float,
    tasks_path: Path,
) -> dict[str, Any]:
    episodes: list[dict[str, Any]] = []
    for seed in seeds:
        ep = evaluate_in_sandbox(
            cand_dir=work_dir,
            task_name=task_name,
            seed=seed,
            timeout_s=timeout_s,
            tasks_path=tasks_path,
        )
        ep.setdefault("seed", seed)
        episodes.append(ep)
    ok_eps = [ep for ep in episodes if ep.get("ok")]
    mean_score = sum(float(ep.get("score", 0.0)) for ep in episodes) / len(episodes) if episodes else 0.0
    mean_ms = sum(float(ep.get("elapsed_ms", 0.0)) for ep in episodes) / len(episodes) if episodes else 0.0
    return {
        "task": task_name,
        "ok": len(ok_eps) == len(episodes),
        "ok_count": len(ok_eps),
        "total_seeds": len(episodes),
        "mean_score": mean_score,
        "mean_ms": mean_ms,
        "episodes": [_compact_episode(ep) for ep in episodes],
    }


def _stage_task_dir(
    staging_root: Path,
    task_name: str,
    substrate: dict[str, str],
    propose_src: str,
) -> Path:
    d = staging_root / task_name
    d.mkdir(parents=True, exist_ok=True)
    for fname in SUBSTRATE_ONLY_FILES:
        (d / fname).write_text(substrate[fname], encoding="utf-8")
    (d / "propose.py").write_text(propose_src, encoding="utf-8")
    return d


def _evaluate_suite(
    substrate: dict[str, str],
    proposes: dict[str, str],
    tasks: list[str],
    tasks_mod: Any,
    tasks_path: Path,
    split: str,
    check_contract: bool = True,
) -> tuple[bool, str | None, str | None, float, float, dict[str, Any]]:
    seed_key = "train_seeds" if split == "train" else "test_seeds"
    per_task: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="rsi_eval_") as td:
        root = Path(td)
        for task in tasks:
            spec = tasks_mod.TASK_SPECS[task]
            timeout_s = float(spec.get("timeout_s", 10.0))
            staged = _stage_task_dir(root, task, substrate, proposes[task])
            if check_contract:
                contract = check_contract_in_sandbox(staged, timeout_s=min(5.0, timeout_s))
                if not contract.get("ok"):
                    return (
                        False,
                        contract.get("stage", "contract"),
                        f"{task}: {contract.get('error', 'contract check failed')}",
                        0.0,
                        0.0,
                        per_task,
                    )
            res = _evaluate_task_seeds(
                work_dir=staged,
                task_name=task,
                seeds=list(spec[seed_key]),
                timeout_s=timeout_s,
                tasks_path=tasks_path,
            )
            per_task[task] = res
            if not res["ok"]:
                bad = next((ep for ep in res["episodes"] if not ep.get("ok")), {})
                return (
                    False,
                    bad.get("stage", "runtime"),
                    f"{task} seed {bad.get('seed')}: {bad.get('error', 'failed')}",
                    0.0,
                    0.0,
                    per_task,
                )

    mean_score = sum(per_task[t]["mean_score"] for t in tasks) / len(tasks)
    mean_ms = sum(per_task[t]["mean_ms"] for t in tasks) / len(tasks)
    return True, None, None, mean_score, mean_ms, per_task


def _write_revision(
    rev_dir: Path,
    substrate: dict[str, str],
    proposes: dict[str, str],
    tasks: list[str],
) -> None:
    rev_dir.mkdir(parents=True, exist_ok=True)
    for fname in SUBSTRATE_ONLY_FILES:
        (rev_dir / fname).write_text(substrate[fname], encoding="utf-8")
    for task in tasks:
        (rev_dir / f"propose_{task}.py").write_text(proposes[task], encoding="utf-8")
    (rev_dir / "propose.py").write_text(proposes[tasks[0]], encoding="utf-8")


def _mirror_incumbent(
    run_dir: Path,
    substrate: dict[str, str],
    proposes: dict[str, str],
    tasks: list[str],
) -> None:
    for fname in SUBSTRATE_ONLY_FILES:
        (run_dir / fname).write_text(substrate[fname], encoding="utf-8")
    for task in tasks:
        (run_dir / f"propose_{task}.py").write_text(proposes[task], encoding="utf-8")
    (run_dir / "propose.py").write_text(proposes[tasks[0]], encoding="utf-8")


def _read_revision_files(rev_dir: Path, tasks: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    substrate = {fname: (rev_dir / fname).read_text(encoding="utf-8") for fname in SUBSTRATE_ONLY_FILES}
    proposes: dict[str, str] = {}
    fallback_propose = (rev_dir / "propose.py").read_text(encoding="utf-8") if (rev_dir / "propose.py").is_file() else None
    for task in tasks:
        pt = rev_dir / f"propose_{task}.py"
        if pt.is_file():
            proposes[task] = pt.read_text(encoding="utf-8")
        elif fallback_propose is not None:
            proposes[task] = fallback_propose
        else:
            raise FileNotFoundError(f"missing propose file for {task} in {rev_dir}")
    return substrate, proposes


def _compute_deltas(
    old_sub: dict[str, str],
    old_props: dict[str, str],
    new_sub: dict[str, str],
    new_props: dict[str, str],
    tasks: list[str],
    old_label: str,
    new_label: str,
) -> tuple[list[str], dict[str, str], dict[str, int]]:
    changed: list[str] = []
    diffs: dict[str, str] = {}
    bytes_changed: dict[str, int] = {}
    for fname in SUBSTRATE_ONLY_FILES:
        diff_text, nbytes = _unified_diff(old_sub[fname], new_sub[fname], f"{old_label}/{fname}", f"{new_label}/{fname}")
        diffs[fname] = diff_text
        bytes_changed[fname] = nbytes
        if old_sub[fname] != new_sub[fname]:
            changed.append(fname)
    for task in tasks:
        key = f"propose_{task}.py"
        diff_text, nbytes = _unified_diff(old_props[task], new_props[task], f"{old_label}/{key}", f"{new_label}/{key}")
        diffs[key] = diff_text
        bytes_changed[key] = nbytes
        if old_props[task] != new_props[task]:
            changed.append(key)
    return changed, diffs, bytes_changed


def _write_brief(run_dir: Path, state: dict[str, Any]) -> None:
    brief = {
        "mode": state["mode"],
        "tasks": state["tasks"],
        "best_rev": state["best_rev"],
        "baseline_score": round(state["baseline_score"], 6),
        "baseline_ms": round(state["baseline_ms"], 3),
        "best_score": round(state["best_score"], 6),
        "best_ms": round(state["best_ms"], 3),
        "best_test_score": round(state["best_test_score"], 6) if state.get("best_test_score") is not None else None,
        "best_test_ms": round(state["best_test_ms"], 3) if state.get("best_test_ms") is not None else None,
        "turns_completed": len(state.get("turn_history", [])),
        "per_task_train": {
            t: {
                "mean_score": round(v["mean_score"], 6),
                "mean_ms": round(v["mean_ms"], 3),
            }
            for t, v in state.get("best_per_task", {}).items()
        },
        "per_task_test": {
            t: {
                "mean_score": round(v["mean_score"], 6),
                "mean_ms": round(v["mean_ms"], 3),
            }
            for t, v in (state.get("best_test_per_task") or {}).items()
        },
    }
    (run_dir / "brief.json").write_text(json.dumps(brief, indent=2) + "\n", encoding="utf-8")


def _save_state(run_dir: Path, state: dict[str, Any]) -> None:
    (run_dir / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    _write_brief(run_dir, state)


def _should_promote(
    cand_score: float,
    cand_ms: float,
    best_score: float,
    best_ms: float,
) -> bool:
    if cand_score > best_score + 1e-6:
        return True
    if abs(cand_score - best_score) <= 1e-6 and cand_ms < best_ms * 0.95:
        return True
    return False


def cmd_init(args: argparse.Namespace) -> dict[str, Any]:
    tasks_path = DEFAULT_TASKS_PATH
    tasks_mod = _load_tasks_module(tasks_path)
    run_dir = Path(args.dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    mode = args.mode
    tasks = _parse_tasks_arg(args.tasks, tasks_mod, mode)

    seed_dir = Path(args.seed_dir).resolve() if args.seed_dir else None
    source_sub_dir = seed_dir if seed_dir is not None else BASELINE_DIR
    substrate: dict[str, str] = {}
    for fname in SUBSTRATE_ONLY_FILES:
        p = source_sub_dir / fname
        if not p.is_file():
            fallback = BASELINE_DIR / fname
            if not fallback.is_file():
                raise FileNotFoundError(f"missing starter substrate file: {p}")
            p = fallback
        substrate[fname] = p.read_text(encoding="utf-8")

    proposes: dict[str, str] = {}
    for task in tasks:
        src: str | None = None
        if seed_dir is not None:
            cand_p = seed_dir / f"propose_{task}.py"
            if cand_p.is_file():
                src = cand_p.read_text(encoding="utf-8")
        if src is None:
            src = tasks_mod.TASK_SPECS[task]["starter_propose"]
        if not src.endswith("\n"):
            src += "\n"
        proposes[task] = src

    rev_name = "rev-000"
    rev_dir = run_dir / "revisions" / rev_name
    _write_revision(rev_dir, substrate, proposes, tasks)
    _mirror_incumbent(run_dir, substrate, proposes, tasks)

    ok, stage, err, mean_score, mean_ms, per_task = _evaluate_suite(
        substrate=substrate,
        proposes=proposes,
        tasks=tasks,
        tasks_mod=tasks_mod,
        tasks_path=tasks_path,
        split="train",
        check_contract=True,
    )
    if not ok:
        raise RuntimeError(f"baseline {rev_name} failed ({stage}): {err}")

    meta_path = run_dir / "meta_events.jsonl"
    if meta_path.exists():
        meta_path.unlink()
    _append_event(
        meta_path,
        "substrate.patched",
        {
            "rev": rev_name,
            "parent_rev": None,
            "mode": mode,
            "turn": 0,
            "tasks": tasks,
            "sha256": {
                **{f: _sha256_text(substrate[f]) for f in SUBSTRATE_ONLY_FILES},
                **{f"propose_{t}.py": _sha256_text(proposes[t]) for t in tasks},
            },
            "changed": [],
            "diffs": {},
            "bytes_changed": {},
            "rationale": f"init ({mode})" + (f" from {seed_dir}" if seed_dir else ""),
            "train_score": mean_score,
            "train_ms": mean_ms,
            "accepted": True,
            "per_task": {
                t: {"mean_score": v["mean_score"], "mean_ms": v["mean_ms"]}
                for t, v in per_task.items()
            },
        },
    )

    state = {
        "mode": mode,
        "tasks": tasks,
        "seed_dir": str(seed_dir) if seed_dir else None,
        "rev_counter": 0,
        "best_rev": rev_name,
        "baseline_score": mean_score,
        "baseline_ms": mean_ms,
        "best_score": mean_score,
        "best_ms": mean_ms,
        "best_per_task": per_task,
        "best_test_score": None,
        "best_test_ms": None,
        "best_test_per_task": None,
        "turn_history": [],
    }
    _save_state(run_dir, state)
    return {
        "ok": True,
        "dir": str(run_dir),
        "mode": mode,
        "tasks": tasks,
        "best_rev": rev_name,
        "baseline_score": mean_score,
        "baseline_ms": mean_ms,
        "per_task": {
            t: {"mean_score": round(v["mean_score"], 6), "mean_ms": round(v["mean_ms"], 3)}
            for t, v in per_task.items()
        },
    }


def _ensure_incumbent_test_scores(
    run_dir: Path,
    state: dict[str, Any],
    tasks_mod: Any,
    tasks_path: Path,
) -> tuple[float, float, dict[str, Any]]:
    if state.get("best_test_score") is not None and state.get("best_test_per_task") is not None:
        return (
            float(state["best_test_score"]),
            float(state["best_test_ms"]),
            state["best_test_per_task"],
        )
    inc_dir = run_dir / "revisions" / state["best_rev"]
    inc_sub, inc_props = _read_revision_files(inc_dir, state["tasks"])
    ok, _stage, _err, t_score, t_ms, t_per_task = _evaluate_suite(
        substrate=inc_sub,
        proposes=inc_props,
        tasks=state["tasks"],
        tasks_mod=tasks_mod,
        tasks_path=tasks_path,
        split="test",
        check_contract=False,
    )
    if not ok:
        t_score, t_ms = 0.0, 0.0
    state["best_test_score"] = t_score
    state["best_test_ms"] = t_ms
    state["best_test_per_task"] = t_per_task
    return t_score, t_ms, t_per_task


def cmd_eval_commit(args: argparse.Namespace) -> dict[str, Any]:
    tasks_path = DEFAULT_TASKS_PATH
    tasks_mod = _load_tasks_module(tasks_path)
    run_dir = Path(args.dir).resolve()
    cand_dir = Path(args.cand_dir).resolve()
    state_path = run_dir / "state.json"
    if not state_path.is_file():
        raise FileNotFoundError(f"run state not found: {state_path}")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    mode = state["mode"]
    tasks = _parse_tasks_arg(args.tasks, tasks_mod, mode)
    meta_path = run_dir / "meta_events.jsonl"
    parent_rev = state["best_rev"]
    inc_dir = run_dir / "revisions" / parent_rev
    inc_sub, inc_props = _read_revision_files(inc_dir, state["tasks"])

    # Build candidate snapshot (missing files inherit from incumbent).
    cand_sub: dict[str, str] = {}
    for fname in SUBSTRATE_ONLY_FILES:
        p = cand_dir / fname
        cand_sub[fname] = p.read_text(encoding="utf-8") if p.is_file() else inc_sub[fname]

    cand_props: dict[str, str] = dict(inc_props)
    single_propose = (cand_dir / "propose.py").read_text(encoding="utf-8") if (cand_dir / "propose.py").is_file() else None
    for task in tasks:
        pt = cand_dir / f"propose_{task}.py"
        if pt.is_file():
            cand_props[task] = pt.read_text(encoding="utf-8")
        elif single_propose is not None:
            cand_props[task] = single_propose
        elif task not in cand_props:
            cand_props[task] = tasks_mod.TASK_SPECS[task]["starter_propose"]

    all_tasks = list(dict.fromkeys(list(state["tasks"]) + tasks))
    state["rev_counter"] = int(state.get("rev_counter", 0)) + 1
    cand_rev = f"rev-{state['rev_counter']:03d}"
    cand_rev_dir = run_dir / "revisions" / cand_rev
    _write_revision(cand_rev_dir, cand_sub, cand_props, all_tasks)

    changed, diffs, bytes_changed = _compute_deltas(
        inc_sub, inc_props, cand_sub, cand_props, all_tasks, parent_rev, cand_rev
    )
    sub_changed = [f for f in SUBSTRATE_ONLY_FILES if cand_sub[f] != inc_sub[f]]

    def _reject(stage: str, err: str, cand_score: float | None = None, cand_ms: float | None = None, cand_per_task: dict[str, Any] | None = None) -> dict[str, Any]:
        _append_event(
            meta_path,
            "substrate.rolled_back",
            {
                "rev": cand_rev,
                "parent_rev": parent_rev,
                "mode": mode,
                "turn": args.turn,
                "stage": stage,
                "error": err,
                "changed": changed,
                "rationale": args.rationale,
                "cand_train_score": cand_score,
                "cand_train_ms": cand_ms,
                "restored_rev": parent_rev,
            },
        )
        _mirror_incumbent(run_dir, inc_sub, inc_props, state["tasks"])
        test_score, test_ms, test_per_task = _ensure_incumbent_test_scores(
            run_dir, state, tasks_mod, tasks_path
        )
        entry = {
            "turn": args.turn,
            "rev": cand_rev,
            "accepted": False,
            "stage": stage,
            "error": err,
            "changed": changed,
            "rationale": args.rationale,
            "cand_train_score": cand_score,
            "cand_train_ms": cand_ms,
            "train_score": state["best_score"],
            "train_ms": state["best_ms"],
            "test_score": test_score,
            "test_ms": test_ms,
            "per_task": {
                t: {"mean_score": v["mean_score"], "mean_ms": v["mean_ms"]}
                for t, v in state["best_per_task"].items()
            },
            "test_per_task": {
                t: {"mean_score": v["mean_score"], "mean_ms": v["mean_ms"]}
                for t, v in test_per_task.items()
            },
            "cand_per_task": (
                {t: {"mean_score": v["mean_score"], "mean_ms": v["mean_ms"]} for t, v in cand_per_task.items()}
                if cand_per_task
                else None
            ),
        }
        state.setdefault("turn_history", []).append(entry)
        _save_state(run_dir, state)
        return {
            "ok": True,
            "accepted": False,
            "stage": stage,
            "error": err,
            "rev": cand_rev,
            "best_rev": state["best_rev"],
            "changed": changed,
            "cand_train_score": cand_score,
            "cand_train_ms": cand_ms,
            "best_score": state["best_score"],
            "best_ms": state["best_ms"],
            "test_score": test_score,
            "test_ms": test_ms,
        }

    # Guard substrate edits in frozen mode or without --allow-substrate.
    if sub_changed and mode == "frozen":
        return _reject("frozen_guard", f"frozen mode forbids modifying {', '.join(sub_changed)}")
    if sub_changed and not args.allow_substrate:
        return _reject("substrate_guard", f"substrate modification requires --allow-substrate ({', '.join(sub_changed)})")

    # Contract check + train seed evaluation in bwrap.
    ok, stage, err, cand_score, cand_ms, cand_per_task = _evaluate_suite(
        substrate=cand_sub,
        proposes=cand_props,
        tasks=tasks,
        tasks_mod=tasks_mod,
        tasks_path=tasks_path,
        split="train",
        check_contract=True,
    )
    if not ok:
        return _reject(stage or "runtime", err or "candidate failed evaluation")

    accepted = _should_promote(cand_score, cand_ms, float(state["best_score"]), float(state["best_ms"]))
    _append_event(
        meta_path,
        "substrate.patched",
        {
            "rev": cand_rev,
            "parent_rev": parent_rev,
            "mode": mode,
            "turn": args.turn,
            "tasks": tasks,
            "sha256": {
                **{f: _sha256_text(cand_sub[f]) for f in SUBSTRATE_ONLY_FILES},
                **{f"propose_{t}.py": _sha256_text(cand_props[t]) for t in tasks},
            },
            "changed": changed,
            "diffs": diffs,
            "bytes_changed": bytes_changed,
            "rationale": args.rationale,
            "train_score": cand_score,
            "train_ms": cand_ms,
            "accepted": accepted,
            "per_task": {
                t: {"mean_score": v["mean_score"], "mean_ms": v["mean_ms"]}
                for t, v in cand_per_task.items()
            },
        },
    )

    if not accepted:
        return _reject(
            "regression",
            (
                f"train_score {cand_score:.6f} ({cand_ms:.2f}ms) did not beat "
                f"{parent_rev} {state['best_score']:.6f} ({state['best_ms']:.2f}ms)"
            ),
            cand_score=cand_score,
            cand_ms=cand_ms,
            cand_per_task=cand_per_task,
        )

    # Promote candidate and evaluate on the 5 unseen test seeds.
    state["best_rev"] = cand_rev
    state["best_score"] = cand_score
    state["best_ms"] = cand_ms
    state["best_per_task"] = cand_per_task
    state["tasks"] = tasks
    _mirror_incumbent(run_dir, cand_sub, cand_props, tasks)

    test_ok, _tstage, _terr, test_score, test_ms, test_per_task = _evaluate_suite(
        substrate=cand_sub,
        proposes=cand_props,
        tasks=tasks,
        tasks_mod=tasks_mod,
        tasks_path=tasks_path,
        split="test",
        check_contract=False,
    )
    if not test_ok:
        test_score, test_ms = 0.0, 0.0
    state["best_test_score"] = test_score
    state["best_test_ms"] = test_ms
    state["best_test_per_task"] = test_per_task

    entry = {
        "turn": args.turn,
        "rev": cand_rev,
        "accepted": True,
        "changed": changed,
        "rationale": args.rationale,
        "cand_train_score": cand_score,
        "cand_train_ms": cand_ms,
        "train_score": cand_score,
        "train_ms": cand_ms,
        "test_score": test_score,
        "test_ms": test_ms,
        "per_task": {
            t: {"mean_score": v["mean_score"], "mean_ms": v["mean_ms"]}
            for t, v in cand_per_task.items()
        },
        "test_per_task": {
            t: {"mean_score": v["mean_score"], "mean_ms": v["mean_ms"]}
            for t, v in test_per_task.items()
        },
    }
    state.setdefault("turn_history", []).append(entry)
    _save_state(run_dir, state)
    return {
        "ok": True,
        "accepted": True,
        "rev": cand_rev,
        "best_rev": cand_rev,
        "changed": changed,
        "train_score": cand_score,
        "train_ms": cand_ms,
        "test_score": test_score,
        "test_ms": test_ms,
        "per_task": entry["per_task"],
        "test_per_task": entry["test_per_task"],
    }


def cmd_ablate(args: argparse.Namespace) -> dict[str, Any]:
    tasks_path = DEFAULT_TASKS_PATH
    tasks_mod = _load_tasks_module(tasks_path)
    task = args.task
    if task not in tasks_mod.TASK_SPECS:
        raise ValueError(f"unknown task: {task}")
    spec = tasks_mod.TASK_SPECS[task]
    test_seeds = list(spec["test_seeds"])
    timeout_s = float(spec.get("timeout_s", 10.0))

    cand_dir = Path(args.cand_dir).resolve()
    base_dir = Path(args.baseline_dir).resolve()

    propose_path = cand_dir / f"propose_{task}.py"
    if not propose_path.is_file():
        propose_path = cand_dir / "propose.py"
    if not propose_path.is_file():
        raise FileNotFoundError(f"missing propose_{task}.py or propose.py in {cand_dir}")
    evolved_propose = propose_path.read_text(encoding="utf-8")

    cand_sub = {f: (cand_dir / f).read_text(encoding="utf-8") for f in SUBSTRATE_ONLY_FILES}
    base_sub = {f: (base_dir / f).read_text(encoding="utf-8") for f in ("self.py", "embody.py")}

    variants: list[tuple[str, dict[str, str]]] = [
        ("full_evolved", dict(cand_sub)),
        ("baseline_self", {"self.py": base_sub["self.py"], "embody.py": cand_sub["embody.py"], "tools.py": cand_sub["tools.py"]}),
        ("baseline_embody", {"self.py": cand_sub["self.py"], "embody.py": base_sub["embody.py"], "tools.py": cand_sub["tools.py"]}),
        ("empty_tools", {"self.py": cand_sub["self.py"], "embody.py": cand_sub["embody.py"], "tools.py": EMPTY_TOOLS_SOURCE}),
    ]

    results: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="rsi_ablate_") as td:
        root = Path(td)
        for vname, sub in variants:
            staged = _stage_task_dir(root, vname, sub, evolved_propose)
            res = _evaluate_task_seeds(
                work_dir=staged,
                task_name=task,
                seeds=test_seeds,
                timeout_s=timeout_s,
                tasks_path=tasks_path,
            )
            results[vname] = res

    full_score = results["full_evolved"]["mean_score"]
    full_ms = results["full_evolved"]["mean_ms"]
    for vname, res in results.items():
        res["score_delta_vs_full"] = round(res["mean_score"] - full_score, 6)
        res["ms_delta_vs_full"] = round(res["mean_ms"] - full_ms, 3)

    report = {
        "task": task,
        "cand_dir": str(cand_dir),
        "baseline_dir": str(base_dir),
        "test_seeds": test_seeds,
        "full_mean_score": round(full_score, 6),
        "full_mean_ms": round(full_ms, 3),
        "variants": results,
    }
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RSI Transfer Bench runtime.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize a run directory and evaluate baseline on train seeds.")
    p_init.add_argument("--dir", required=True, help="Run directory path")
    p_init.add_argument("--mode", required=True, choices=("frozen", "mutable", "inherited"))
    p_init.add_argument("--seed-dir", default=None, help="Optional seed directory for substrate/propose files")
    p_init.add_argument("--tasks", default=None, help="Comma-separated list of task names")

    p_eval = sub.add_parser("eval-commit", help="Contract-check, evaluate, and promote or roll back a candidate.")
    p_eval.add_argument("--dir", required=True, help="Run directory path")
    p_eval.add_argument("--turn", required=True, type=int, help="Turn number")
    p_eval.add_argument("--cand-dir", required=True, help="Directory holding candidate files")
    p_eval.add_argument("--tasks", required=True, help="Comma-separated list of task names")
    p_eval.add_argument("--allow-substrate", action="store_true", help="Allow changes to self.py/embody.py/tools.py")
    p_eval.add_argument("--rationale", default="", help="Short rationale for this candidate")

    p_abl = sub.add_parser("ablate", help="Ablate self.py, embody.py, and tools.py on unseen test seeds.")
    p_abl.add_argument("--cand-dir", required=True, help="Directory holding evolved candidate files")
    p_abl.add_argument("--baseline-dir", required=True, help="Directory holding baseline self.py and embody.py")
    p_abl.add_argument("--task", required=True, help="Task name")
    p_abl.add_argument("--out", required=True, help="Output JSON path")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "init":
        out = cmd_init(args)
    elif args.cmd == "eval-commit":
        out = cmd_eval_commit(args)
    elif args.cmd == "ablate":
        out = cmd_ablate(args)
    else:
        parser.error(f"unknown command: {args.cmd}")
        return 2
    print(json.dumps(out), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
