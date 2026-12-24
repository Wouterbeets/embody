#!/usr/bin/env python3
"""Mutable-substrate runtime: event-sourced revisions, bwrap sandbox, rollback, agy loop."""

from __future__ import annotations

import difflib
import hashlib
import importlib.util
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

LAB_DIR = Path(__file__).resolve().parent
BASELINE_SELF = LAB_DIR / "self.py"
BASELINE_EMBODY = LAB_DIR / "embody.py"
DEFAULT_TASKS_PATH = LAB_DIR / "tasks.py"
SUBSTRATE_FILES = ("self.py", "embody.py", "propose.py")
IMMUTABLE_IN_FROZEN = ("self.py", "embody.py")

CONTRACT_SCRIPT = r"""
import importlib.util
import json
import sys
import traceback
from pathlib import Path

WORK = Path("/work")
sys.path.insert(0, str(WORK))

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

# 1. Syntax check
for fname in ("self.py", "embody.py", "propose.py"):
    p = WORK / fname
    if not p.is_file():
        fail("contract", f"missing required file: {fname}")
    try:
        compile(p.read_text(encoding="utf-8"), fname, "exec")
    except SyntaxError as exc:
        fail("syntax", f"{fname}:{exc.lineno}: {exc.msg}")

# 2. Import check
try:
    self_mod = load_mod("cand_self", WORK / "self.py")
    embody_mod = load_mod("cand_embody", WORK / "embody.py")
    propose_mod = load_mod("cand_propose", WORK / "propose.py")
except SyntaxError as exc:
    fail("syntax", f"{exc.filename}:{exc.lineno}: {exc.msg}")
except Exception as exc:
    fail("import", f"{type(exc).__name__}: {exc}")

# 3. Contract check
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

try:
    if not hasattr(self_mod, "Self"):
        raise AssertionError("self.py must define Self")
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
    first_event = list(s.history)[0]
    s.hear({"name": "contract.ping", "payload": {"seq": 2}})
    n2 = len(list(s.history))
    if n2 <= n1:
        raise AssertionError(f"Self.hear must be append-only (len {n1} -> {n2})")
    if list(s.history)[0] != first_event:
        raise AssertionError("Self.hear mutated or reordered earlier history")
    if not hasattr(embody_mod, "Loop"):
        raise AssertionError("embody.py must define Loop")
    loop = embody_mod.Loop()
    for attr in ("tick", "replay"):
        if not callable(getattr(loop, attr, None)):
            raise AssertionError(f"Loop.{attr} must be callable")
    loop.replay([])
    for attr in ("initial", "update", "answer"):
        if not callable(getattr(propose_mod, attr, None)):
            raise AssertionError(f"propose.py must expose callable {attr}")
except Exception as exc:
    fail("contract", f"{type(exc).__name__}: {exc}")

print(json.dumps({"ok": True}), flush=True)
"""

_FENCE_RE = re.compile(r"```([^\n]*)\n(.*?)```", re.DOTALL)
_FILE_TOKEN_RE = re.compile(
    r"(?:(?:file|path|filename)\s*[:=]\s*['\"]?|#\s*(?:---\s*)?)?"
    r"(self\.py|embody\.py|propose\.py)"
    r"(?:\s*---|['\"]?)",
    re.IGNORECASE,
)
_RATIONALE_RE = re.compile(r"^\s*RATIONALE\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)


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


def _write_revision(rev_dir: Path, files: dict[str, str]) -> None:
    rev_dir.mkdir(parents=True, exist_ok=True)
    for fname in SUBSTRATE_FILES:
        (rev_dir / fname).write_text(files[fname], encoding="utf-8")


def _compute_file_deltas(
    base_files: dict[str, str],
    cand_files: dict[str, str],
    base_label: str,
    cand_label: str,
) -> tuple[list[str], dict[str, str], dict[str, int]]:
    changed: list[str] = []
    diffs: dict[str, str] = {}
    bytes_changed: dict[str, int] = {}
    for fname in SUBSTRATE_FILES:
        diff_text, nbytes = _unified_diff(
            base_files[fname],
            cand_files[fname],
            f"{base_label}/{fname}",
            f"{cand_label}/{fname}",
        )
        diffs[fname] = diff_text
        bytes_changed[fname] = nbytes
        if base_files[fname] != cand_files[fname]:
            changed.append(fname)
    return changed, diffs, bytes_changed


def _load_task_specs(tasks_path: Path) -> dict[str, dict[str, Any]]:
    spec = importlib.util.spec_from_file_location("embody_mutable_tasks", tasks_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load tasks module from {tasks_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "TASK_SPECS"):
        raise AttributeError(f"{tasks_path} must define TASK_SPECS")
    return mod.TASK_SPECS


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
        "--symlink", "usr/lib64", "/lib64",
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


def check_contract_in_sandbox(cand_dir: Path, timeout_s: float = 5.0) -> dict[str, Any]:
    """Validate syntax, imports, and API/append-only contracts inside networkless bwrap."""
    cand_dir = Path(cand_dir)
    return _run_bwrap(
        cand_dir=cand_dir,
        inner_cmd=["/usr/bin/python3.13", "-B", "-c", CONTRACT_SCRIPT],
        timeout_s=timeout_s,
    )


def evaluate_in_sandbox(
    cand_dir: Path,
    task_name: str,
    seed: int,
    timeout_s: float = 10.0,
    tasks_path: Path | None = None,
) -> dict[str, Any]:
    """Run one task seed inside networkless bwrap against candidate revision."""
    cand_dir = Path(cand_dir)
    ref_path = Path(tasks_path) if tasks_path is not None else DEFAULT_TASKS_PATH
    if not ref_path.is_file():
        return {
            "ok": False,
            "stage": "runtime",
            "error": f"tasks referee not found: {ref_path}",
            "elapsed_ms": 0.0,
            "score": 0.0,
        }
    return _run_bwrap(
        cand_dir=cand_dir,
        inner_cmd=[
            "/usr/bin/python3.13", "-B", "/ref/tasks.py", "run", task_name, str(seed), "--work", "/work"
        ],
        timeout_s=timeout_s,
        extra_binds=["--ro-bind", str(ref_path.resolve()), "/ref/tasks.py"],
    )


def call_agy(
    prompt: str,
    model: str = "Gemini Helium (Medium)",
    timeout_s: float = 120.0,
) -> str:
    """Invoke headless agy CLI and return text output."""
    env = dict(os.environ)
    env["SELF_RECALL_SKIP"] = "1"
    cmd = [
        "agy",
        "--model", model,
        "--disable-slash-commands",
        "--output-format", "text",
        "-p", prompt,
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired as exc:
        _kill_process_group(proc)
        raise RuntimeError(f"agy timed out after {timeout_s}s") from exc
    if proc.returncode != 0:
        err = (stderr or stdout or "").strip()[:800]
        raise RuntimeError(f"agy failed (exit {proc.returncode}): {err}")
    return stdout


def _identify_target_file(info: str, body: str) -> str | None:
    match = _FILE_TOKEN_RE.search(info)
    if match:
        return match.group(1).lower()
    for line in body.splitlines()[:3]:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            m = _FILE_TOKEN_RE.search(stripped)
            if m:
                return m.group(1).lower()
        break
    return None


def parse_candidate_response(text: str) -> tuple[str, dict[str, str]]:
    """Extract RATIONALE and replacement file blocks from LLM output."""
    rat_match = _RATIONALE_RE.search(text)
    rationale = rat_match.group(1).strip() if rat_match else ""
    updates: dict[str, str] = {}
    for match in _FENCE_RE.finditer(text):
        info = match.group(1).strip()
        body = match.group(2)
        target = _identify_target_file(info, body)
        if target in SUBSTRATE_FILES:
            content = body if body.endswith("\n") else body + "\n"
            updates[target] = content
    return rationale, updates


def _compact_episode(ep: dict[str, Any], include_trace: bool = False) -> dict[str, Any]:
    out = {
        k: ep[k]
        for k in ("ok", "task", "seed", "score", "elapsed_ms", "steps", "metrics", "stage", "error")
        if k in ep
    }
    if include_trace and "trace" in ep and isinstance(ep["trace"], list):
        trace = ep["trace"]
        if len(trace) <= 6:
            out["trace_sample"] = trace
        else:
            out["trace_sample"] = trace[:3] + trace[-3:]
    return out


def build_prompt(
    task_name: str,
    spec: dict[str, Any],
    arm: str,
    turn: int,
    total_turns: int,
    best_rev: str,
    best_files: dict[str, str],
    best_train_score: float,
    best_avg_ms: float,
    best_episodes: list[dict[str, Any]],
    last_feedback: str | None = None,
) -> str:
    if arm == "FROZEN":
        arm_rules = (
            "ARM: FROZEN\n"
            "- You MUST NOT modify `self.py` or `embody.py`. Any edit to either file is automatically rejected.\n"
            "- You may ONLY modify `propose.py` (must expose `initial()`, `update(knowledge, event)`, `answer(knowledge, args)`).\n"
            "- Focus all optimization inside `propose.py` within the constraints of the frozen runtime."
        )
    else:
        arm_rules = (
            "ARM: MUTABLE\n"
            "- You MAY modify `self.py`, `embody.py`, and/or `propose.py`.\n"
            "- Reshaping the harness lets you remove structural bottlenecks when the task demands it:\n"
            "  * In `self.py`: incremental fold caching/cursors (keeping `Self.hear` strictly append-only with `Self` methods `hear`, `view`, `run`, `make`, `brief`).\n"
            "  * In `embody.py`: continuous/tolerance or predicate expectations, discounted/recency bandit scoring, pipelined multi-in-flight bets, fast in-process loop mechanics (keeping `Loop` with `tick` and `replay`).\n"
            "  * In `propose.py`: domain logic (`initial`, `update`, `answer`).\n"
            "- The external referee and grading are immutable; do not attempt to bypass or spoof grading."
        )

    budget_line = f"Latency budget: {spec['budget_s']}s" if spec.get("budget_s") is not None else "Latency budget: none"
    ep_summaries = json.dumps(
        [_compact_episode(ep, include_trace=True) for ep in best_episodes],
        indent=2,
        default=str,
    )
    if len(ep_summaries) > 4000:
        ep_summaries = ep_summaries[:4000] + "\n... (truncated)"

    feedback_block = ""
    if last_feedback:
        feedback_block = f"\n## Previous Turn Feedback / Rollback\n{last_feedback}\n"

    return (
        f"You are optimizing an embodied agent substrate on task `{task_name}` "
        f"(turn {turn}/{total_turns}).\n\n"
        f"## Task Description\n{spec['description']}\n"
        f"Timeout per seed: {spec.get('timeout_s', 10.0)}s | {budget_line}\n\n"
        f"## Arm Rules\n{arm_rules}\n\n"
        f"## Current Best Revision: `{best_rev}`\n"
        f"Mean train score: {best_train_score:.6f} | Mean elapsed_ms: {best_avg_ms:.2f}\n"
        f"Train episodes:\n```json\n{ep_summaries}\n```\n"
        f"{feedback_block}\n"
        f"## Current Files (`{best_rev}`)\n\n"
        f"### self.py\n```python file=self.py\n{best_files['self.py']}```\n\n"
        f"### embody.py\n```python file=embody.py\n{best_files['embody.py']}```\n\n"
        f"### propose.py\n```python file=propose.py\n{best_files['propose.py']}```\n\n"
        f"## Required Output Format\n"
        f"Respond with an optional single-line `RATIONALE: ...` followed by complete replacement "
        f"fenced code blocks for each file you want to change (omit unchanged files):\n\n"
        f"RATIONALE: brief summary of your change and hypothesis\n\n"
        f"```python file=self.py\n<complete updated self.py>\n```\n"
        f"```python file=embody.py\n<complete updated embody.py>\n```\n"
        f"```python file=propose.py\n<complete updated propose.py>\n```\n\n"
        f"Emit COMPLETE file contents (not partial diffs or ellipses)."
    )


def _build_parse_retry_prompt(raw_response: str) -> str:
    snippet = raw_response[:1000]
    return (
        "Your previous response did not contain any valid replacement code blocks for "
        "`self.py`, `embody.py`, or `propose.py`.\n\n"
        "Re-emit your change strictly using this exact format (complete file contents):\n\n"
        "RATIONALE: <one line>\n\n"
        "```python file=propose.py\n<complete file>\n```\n\n"
        "(Use `file=self.py`, `file=embody.py`, and/or `file=propose.py` as needed.)\n\n"
        f"Previous output snippet:\n{snippet}"
    )


def _evaluate_seeds(
    cand_dir: Path,
    task_name: str,
    seeds: list[int],
    timeout_s: float,
    tasks_path: Path,
) -> list[dict[str, Any]]:
    episodes: list[dict[str, Any]] = []
    for seed in seeds:
        ep = evaluate_in_sandbox(
            cand_dir=cand_dir,
            task_name=task_name,
            seed=seed,
            timeout_s=timeout_s,
            tasks_path=tasks_path,
        )
        ep.setdefault("seed", seed)
        episodes.append(ep)
    return episodes


def _summarize_episodes(episodes: list[dict[str, Any]]) -> tuple[float, float]:
    if not episodes:
        return 0.0, 0.0
    mean_score = sum(float(ep.get("score", 0.0)) for ep in episodes) / len(episodes)
    mean_ms = sum(float(ep.get("elapsed_ms", 0.0)) for ep in episodes) / len(episodes)
    return mean_score, mean_ms


def run_adaptation(
    task_name: str,
    arm: str,
    run_dir: str | Path,
    turns: int = 3,
    model: str = "Gemini Helium (Medium)",
    llm_fn: Callable[[str], str] | None = None,
    tasks_path: str | Path | None = None,
    task_specs: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run FROZEN or MUTABLE adaptation loop and evaluate best revision on test seeds."""
    if arm not in ("FROZEN", "MUTABLE"):
        raise ValueError(f"invalid arm: {arm!r} (expected 'FROZEN' or 'MUTABLE')")

    ref_path = Path(tasks_path) if tasks_path is not None else DEFAULT_TASKS_PATH
    specs = task_specs if task_specs is not None else _load_task_specs(ref_path)
    if task_name not in specs:
        raise KeyError(f"unknown task: {task_name!r}")
    spec = specs[task_name]

    run_path = Path(run_dir)
    revs_dir = run_path / "revisions"
    meta_path = run_path / "meta_events.jsonl"
    revs_dir.mkdir(parents=True, exist_ok=True)

    train_seeds = list(spec["train_seeds"])
    test_seeds = list(spec["test_seeds"])
    timeout_s = float(spec.get("timeout_s", 10.0))
    starter_propose = spec["starter_propose"]
    if not starter_propose.endswith("\n"):
        starter_propose += "\n"

    baseline_files = {
        "self.py": BASELINE_SELF.read_text(encoding="utf-8"),
        "embody.py": BASELINE_EMBODY.read_text(encoding="utf-8"),
        "propose.py": starter_propose,
    }

    best_rev = "rev-000"
    best_dir = revs_dir / best_rev
    best_files = dict(baseline_files)
    _write_revision(best_dir, baseline_files)

    base_contract = check_contract_in_sandbox(best_dir, timeout_s=min(5.0, timeout_s))
    if not base_contract.get("ok"):
        raise RuntimeError(
            f"baseline {best_rev} failed contract ({base_contract.get('stage')}): "
            f"{base_contract.get('error')}"
        )

    baseline_episodes = _evaluate_seeds(best_dir, task_name, train_seeds, timeout_s, ref_path)
    baseline_failed = [ep for ep in baseline_episodes if not ep.get("ok")]
    if baseline_failed:
        ep = baseline_failed[0]
        raise RuntimeError(
            f"baseline {best_rev} failed train seed {ep.get('seed')} "
            f"({ep.get('stage')}): {ep.get('error')}"
        )
    baseline_train_score, baseline_avg_ms = _summarize_episodes(baseline_episodes)

    best_train_score = baseline_train_score
    best_avg_ms = baseline_avg_ms
    best_episodes = baseline_episodes

    _append_event(
        meta_path,
        "substrate.patched",
        {
            "rev": best_rev,
            "parent_rev": None,
            "arm": arm,
            "turn": 0,
            "sha256": {f: _sha256_text(baseline_files[f]) for f in SUBSTRATE_FILES},
            "changed": [],
            "diffs": {f: "" for f in SUBSTRATE_FILES},
            "bytes_changed": {f: 0 for f in SUBSTRATE_FILES},
            "rationale": "baseline",
            "train_score": baseline_train_score,
            "avg_ms": baseline_avg_ms,
            "accepted": True,
            "episodes": [_compact_episode(ep) for ep in baseline_episodes],
        },
    )

    invoke_llm = llm_fn if llm_fn is not None else (lambda p: call_agy(p, model=model))
    patches_accepted = 0
    rollbacks = 0
    rev_counter = 0
    last_feedback: str | None = None
    history: list[dict[str, Any]] = []

    for turn in range(1, turns + 1):
        prompt = build_prompt(
            task_name=task_name,
            spec=spec,
            arm=arm,
            turn=turn,
            total_turns=turns,
            best_rev=best_rev,
            best_files=best_files,
            best_train_score=best_train_score,
            best_avg_ms=best_avg_ms,
            best_episodes=best_episodes,
            last_feedback=last_feedback,
        )

        try:
            raw_reply = invoke_llm(prompt)
        except Exception as exc:
            rollbacks += 1
            err_msg = f"llm_error: {exc}"
            _append_event(
                meta_path,
                "substrate.rolled_back",
                {
                    "rev": None,
                    "parent_rev": best_rev,
                    "arm": arm,
                    "turn": turn,
                    "stage": "llm_error",
                    "error": err_msg,
                    "changed": [],
                    "restored_rev": best_rev,
                },
            )
            last_feedback = err_msg
            history.append({"turn": turn, "rev": None, "accepted": False, "stage": "llm_error", "error": err_msg})
            continue

        rationale, updates = parse_candidate_response(raw_reply)
        if not updates:
            try:
                retry_reply = invoke_llm(_build_parse_retry_prompt(raw_reply))
                rationale, updates = parse_candidate_response(retry_reply)
            except Exception as exc:
                raw_reply = f"{raw_reply}\n(retry failed: {exc})"

        if not updates:
            rollbacks += 1
            err_msg = "failed to parse any replacement code block after 1 retry"
            _append_event(
                meta_path,
                "substrate.rolled_back",
                {
                    "rev": None,
                    "parent_rev": best_rev,
                    "arm": arm,
                    "turn": turn,
                    "stage": "parse_error",
                    "error": err_msg,
                    "changed": [],
                    "restored_rev": best_rev,
                },
            )
            last_feedback = err_msg
            history.append({"turn": turn, "rev": None, "accepted": False, "stage": "parse_error", "error": err_msg})
            continue

        rev_counter += 1
        cand_rev = f"rev-{rev_counter:03d}"
        cand_dir = revs_dir / cand_rev
        parent_rev = best_rev
        cand_files = dict(best_files)
        for fname, content in updates.items():
            cand_files[fname] = content
        _write_revision(cand_dir, cand_files)

        changed, diffs, bytes_changed = _compute_file_deltas(
            best_files, cand_files, parent_rev, cand_rev
        )

        # Check FROZEN guard against baseline rev-000
        if arm == "FROZEN":
            frozen_violations = [
                f for f in IMMUTABLE_IN_FROZEN if cand_files[f] != baseline_files[f]
            ]
            if frozen_violations:
                rollbacks += 1
                err_msg = f"FROZEN arm forbids modifying {', '.join(frozen_violations)}"
                _append_event(
                    meta_path,
                    "substrate.rolled_back",
                    {
                        "rev": cand_rev,
                        "parent_rev": parent_rev,
                        "arm": arm,
                        "turn": turn,
                        "stage": "frozen_guard",
                        "error": err_msg,
                        "changed": changed,
                        "restored_rev": best_rev,
                    },
                )
                last_feedback = f"Candidate {cand_rev} rejected ({err_msg}). Only modify `propose.py`."
                history.append({"turn": turn, "rev": cand_rev, "accepted": False, "stage": "frozen_guard", "error": err_msg, "changed": changed})
                continue

        if not changed:
            rollbacks += 1
            err_msg = "candidate produced no changes relative to current best revision"
            _append_event(
                meta_path,
                "substrate.rolled_back",
                {
                    "rev": cand_rev,
                    "parent_rev": parent_rev,
                    "arm": arm,
                    "turn": turn,
                    "stage": "no_change",
                    "error": err_msg,
                    "changed": [],
                    "restored_rev": best_rev,
                },
            )
            last_feedback = f"Candidate {cand_rev} rejected ({err_msg})."
            history.append({"turn": turn, "rev": cand_rev, "accepted": False, "stage": "no_change", "error": err_msg, "changed": []})
            continue

        # Sandbox contract check
        contract = check_contract_in_sandbox(cand_dir, timeout_s=min(5.0, timeout_s))
        if not contract.get("ok"):
            rollbacks += 1
            stage = contract.get("stage", "contract")
            err_msg = contract.get("error", "contract check failed")
            _append_event(
                meta_path,
                "substrate.rolled_back",
                {
                    "rev": cand_rev,
                    "parent_rev": parent_rev,
                    "arm": arm,
                    "turn": turn,
                    "stage": stage,
                    "error": err_msg,
                    "changed": changed,
                    "restored_rev": best_rev,
                },
            )
            last_feedback = f"Candidate {cand_rev} rolled back at {stage}: {err_msg}"
            history.append({"turn": turn, "rev": cand_rev, "accepted": False, "stage": stage, "error": err_msg, "changed": changed})
            continue

        # Train seed evaluation
        episodes = _evaluate_seeds(cand_dir, task_name, train_seeds, timeout_s, ref_path)
        failed_eps = [ep for ep in episodes if not ep.get("ok")]
        if failed_eps:
            rollbacks += 1
            ep = failed_eps[0]
            stage = ep.get("stage", "runtime")
            err_msg = f"train seed {ep.get('seed')} failed ({stage}): {ep.get('error', '')}"
            _append_event(
                meta_path,
                "substrate.rolled_back",
                {
                    "rev": cand_rev,
                    "parent_rev": parent_rev,
                    "arm": arm,
                    "turn": turn,
                    "stage": stage,
                    "error": err_msg,
                    "changed": changed,
                    "restored_rev": best_rev,
                },
            )
            last_feedback = f"Candidate {cand_rev} rolled back: {err_msg}"
            history.append({"turn": turn, "rev": cand_rev, "accepted": False, "stage": stage, "error": err_msg, "changed": changed})
            continue

        train_score, avg_ms = _summarize_episodes(episodes)
        improved_score = train_score > best_train_score + 1e-9
        tied_score = abs(train_score - best_train_score) <= 1e-9
        substrate_changed = any(f in IMMUTABLE_IN_FROZEN for f in changed)
        faster_substrate = tied_score and substrate_changed and avg_ms < best_avg_ms
        accepted = improved_score or faster_substrate

        _append_event(
            meta_path,
            "substrate.patched",
            {
                "rev": cand_rev,
                "parent_rev": parent_rev,
                "arm": arm,
                "turn": turn,
                "sha256": {f: _sha256_text(cand_files[f]) for f in SUBSTRATE_FILES},
                "changed": changed,
                "diffs": diffs,
                "bytes_changed": bytes_changed,
                "rationale": rationale,
                "train_score": train_score,
                "avg_ms": avg_ms,
                "accepted": accepted,
                "episodes": [_compact_episode(ep) for ep in episodes],
            },
        )

        if accepted:
            patches_accepted += 1
            best_rev = cand_rev
            best_dir = cand_dir
            best_files = cand_files
            best_train_score = train_score
            best_avg_ms = avg_ms
            best_episodes = episodes
            last_feedback = (
                f"Candidate {cand_rev} ACCEPTED: train_score={train_score:.6f}, "
                f"avg_ms={avg_ms:.2f}, changed={changed}."
            )
            history.append({
                "turn": turn,
                "rev": cand_rev,
                "accepted": True,
                "train_score": train_score,
                "avg_ms": avg_ms,
                "changed": changed,
                "rationale": rationale,
            })
        else:
            rollbacks += 1
            err_msg = (
                f"train_score {train_score:.6f} ({avg_ms:.2f}ms) did not beat "
                f"{best_rev} {best_train_score:.6f} ({best_avg_ms:.2f}ms)"
            )
            _append_event(
                meta_path,
                "substrate.rolled_back",
                {
                    "rev": cand_rev,
                    "parent_rev": parent_rev,
                    "arm": arm,
                    "turn": turn,
                    "stage": "regression",
                    "error": err_msg,
                    "changed": changed,
                    "restored_rev": best_rev,
                },
            )
            last_feedback = f"Candidate {cand_rev} rolled back ({err_msg})."
            history.append({
                "turn": turn,
                "rev": cand_rev,
                "accepted": False,
                "stage": "regression",
                "error": err_msg,
                "train_score": train_score,
                "avg_ms": avg_ms,
                "changed": changed,
                "rationale": rationale,
            })

    # Final held-out test evaluation on best_rev
    test_episodes_raw = _evaluate_seeds(best_dir, task_name, test_seeds, timeout_s, ref_path)
    test_score, test_avg_ms = _summarize_episodes(test_episodes_raw)
    test_episodes = [_compact_episode(ep) for ep in test_episodes_raw]

    total_changed, total_diffs, total_bytes = _compute_file_deltas(
        baseline_files, best_files, "rev-000", best_rev
    )

    return {
        "task": task_name,
        "arm": arm,
        "model": model,
        "turns": turns,
        "baseline_train_score": baseline_train_score,
        "baseline_avg_ms": baseline_avg_ms,
        "best_rev": best_rev,
        "best_train_score": best_train_score,
        "best_avg_ms": best_avg_ms,
        "test_score": test_score,
        "test_avg_ms": test_avg_ms,
        "test_episodes": test_episodes,
        "patches_accepted": patches_accepted,
        "rollbacks": rollbacks,
        "changed_files": total_changed,
        "bytes_changed": total_bytes,
        "diffs": total_diffs,
        "history": history,
    }
