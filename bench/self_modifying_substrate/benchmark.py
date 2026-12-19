#!/usr/bin/env python3
"""Run head-to-head FROZEN vs MUTABLE substrate benchmarks and write RESULTS.md + results.json."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import time
from pathlib import Path
from typing import Any

from mutable_runtime import run_adaptation
from tasks import TASK_SPECS

ARMS = ("FROZEN", "MUTABLE")


def _fmt_bytes(bytes_changed: dict[str, int] | None) -> str:
    if not bytes_changed:
        return "none"
    parts = []
    for fname in ("self.py", "embody.py", "propose.py"):
        nbytes = int(bytes_changed.get(fname, 0) or 0)
        if nbytes > 0:
            parts.append(f"{fname} ({nbytes}B)")
    return ", ".join(parts) if parts else "none"


def _fmt_score_ms(score: float | None, avg_ms: float | None) -> str:
    if score is None or avg_ms is None:
        return "n/a"
    return f"{score:.3f} ({avg_ms:.1f}ms)"


def _render_markdown(
    task_names: list[str],
    records: dict[tuple[str, str], dict[str, Any]],
    model: str,
    turns: int,
    elapsed_s: float,
) -> str:
    lines: list[str] = [
        "# Mutable Substrate Benchmark Results",
        "",
        f"- **Model:** `{model}`",
        f"- **Turns:** `{turns}`",
        f"- **Tasks:** {', '.join(f'`{t}`' for t in task_names)}",
        f"- **Wall time:** `{elapsed_s:.1f}s`",
        "",
        "## Head-to-Head Summary",
        "",
        "| Task | Baseline (ms) | FROZEN Test (ms) | MUTABLE Test (ms) | Delta | Rollbacks (F/M) | Files Changed (FROZEN) | Files Changed (MUTABLE) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |",
    ]

    for task in task_names:
        fr = records.get((task, "FROZEN"))
        mu = records.get((task, "MUTABLE"))
        base_ref = mu if (mu and "error" not in mu) else fr
        if base_ref and "error" not in base_ref:
            base_str = _fmt_score_ms(base_ref.get("baseline_train_score"), base_ref.get("baseline_avg_ms"))
        else:
            base_str = "error"

        if fr and "error" not in fr:
            fr_str = _fmt_score_ms(fr.get("test_score"), fr.get("test_avg_ms"))
            fr_rb = str(fr.get("rollbacks", 0))
            fr_files = _fmt_bytes(fr.get("bytes_changed"))
        else:
            fr_str = f"ERR"
            fr_rb = "-"
            fr_files = (fr or {}).get("error", "error")[:60].replace("|", "/")

        if mu and "error" not in mu:
            mu_str = _fmt_score_ms(mu.get("test_score"), mu.get("test_avg_ms"))
            mu_rb = str(mu.get("rollbacks", 0))
            mu_files = _fmt_bytes(mu.get("bytes_changed"))
        else:
            mu_str = f"ERR"
            mu_rb = "-"
            mu_files = (mu or {}).get("error", "error")[:60].replace("|", "/")

        if fr and mu and "error" not in fr and "error" not in mu:
            delta = float(mu["test_score"]) - float(fr["test_score"])
            delta_str = f"{delta:+.3f}"
        else:
            delta_str = "n/a"

        lines.append(
            f"| `{task}` | {base_str} | {fr_str} | {mu_str} | {delta_str} | {fr_rb}/{mu_rb} | {fr_files} | {mu_files} |"
        )

    lines.extend(["", "## Accepted Substrate Mutations (`self.py` & `embody.py`)", ""])
    any_diff = False
    for task in task_names:
        for arm in ARMS:
            rec = records.get((task, arm))
            if not rec or "error" in rec:
                continue
            diffs = rec.get("diffs") or {}
            for fname in ("self.py", "embody.py"):
                diff_text = (diffs.get(fname) or "").strip()
                if not diff_text:
                    continue
                any_diff = True
                nbytes = (rec.get("bytes_changed") or {}).get(fname, 0)
                lines.extend(
                    [
                        f"### `{task}` · `{arm}` · `{fname}` ({nbytes}B changed, `{rec.get('best_rev')}`)",
                        "",
                        "```diff",
                        diff_text,
                        "```",
                        "",
                    ]
                )
    if not any_diff:
        lines.append("_No accepted `self.py` or `embody.py` mutations recorded._")
        lines.append("")

    # Surface any runtime errors concisely.
    errs = [
        (task, arm, records[(task, arm)]["error"])
        for task in task_names
        for arm in ARMS
        if (task, arm) in records and "error" in records[(task, arm)]
    ]
    if errs:
        lines.extend(["## Errors", ""])
        for task, arm, msg in errs:
            lines.append(f"- `{task}` / `{arm}`: `{msg}`")
        lines.append("")

    return "\n".join(lines)


def _parse_tasks(raw: str) -> list[str]:
    if raw.strip().lower() == "all":
        return list(TASK_SPECS.keys())
    selected = [item.strip() for item in raw.split(",") if item.strip()]
    if not selected:
        raise ValueError("--tasks must be 'all' or a comma-separated list of task names")
    unknown = [t for t in selected if t not in TASK_SPECS]
    if unknown:
        raise ValueError(f"unknown task(s): {', '.join(unknown)} (valid: {', '.join(TASK_SPECS)})")
    return selected


def _run_job(task: str, arm: str, out_dir: Path, turns: int, model: str) -> tuple[str, str, dict[str, Any]]:
    run_dir = out_dir / task / arm.lower()
    t0 = time.perf_counter()
    print(f"[start] {task} / {arm} (turns={turns}, model={model})", file=sys.stderr, flush=True)
    try:
        res = run_adaptation(
            task_name=task,
            arm=arm,
            run_dir=run_dir,
            turns=turns,
            model=model,
        )
        dt = time.perf_counter() - t0
        print(
            f"[done ] {task} / {arm} in {dt:.1f}s | base={res['baseline_train_score']:.3f} "
            f"test={res['test_score']:.3f} ({res['test_avg_ms']:.1f}ms) "
            f"acc={res['patches_accepted']} rb={res['rollbacks']} changed={_fmt_bytes(res['bytes_changed'])}",
            file=sys.stderr,
            flush=True,
        )
        return task, arm, res
    except Exception as exc:
        dt = time.perf_counter() - t0
        err_msg = f"{type(exc).__name__}: {exc}"
        print(f"[error] {task} / {arm} in {dt:.1f}s | {err_msg}", file=sys.stderr, flush=True)
        return task, arm, {"task": task, "arm": arm, "model": model, "turns": turns, "error": err_msg}


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run FROZEN vs MUTABLE substrate benchmarks.")
    parser.add_argument("--tasks", default="all", help="'all' or comma-separated task names")
    parser.add_argument("--turns", type=int, default=3, help="Adaptation turns per (task, arm)")
    parser.add_argument("--workers", type=int, default=4, help="Max concurrent workers")
    parser.add_argument("--model", default="Gemini Helium (Medium)", help="Model identifier passed to mutable_runtime")
    parser.add_argument("--out", default="runs/helium-bench", help="Output directory for results and artifacts")
    args = parser.parse_args(argv)

    task_names = _parse_tasks(args.tasks)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [(task, arm) for task in task_names for arm in ARMS]
    print(
        f"[bench] running {len(jobs)} job(s) across {len(task_names)} task(s) with workers={args.workers} -> {out_dir}",
        file=sys.stderr,
        flush=True,
    )

    t0 = time.perf_counter()
    records: dict[tuple[str, str], dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {
            pool.submit(_run_job, task, arm, out_dir, args.turns, args.model): (task, arm)
            for task, arm in jobs
        }
        for fut in concurrent.futures.as_completed(future_map):
            task, arm, rec = fut.result()
            records[(task, arm)] = rec

    elapsed_s = time.perf_counter() - t0
    payload = {
        "model": args.model,
        "turns": args.turns,
        "workers": args.workers,
        "tasks": task_names,
        "elapsed_s": round(elapsed_s, 3),
        "results": [
            records[(task, arm)]
            for task in task_names
            for arm in ARMS
            if (task, arm) in records
        ],
    }

    results_json = out_dir / "results.json"
    results_md = out_dir / "RESULTS.md"
    results_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    md_text = _render_markdown(task_names, records, args.model, args.turns, elapsed_s)
    results_md.write_text(md_text + "\n", encoding="utf-8")
    print(f"[bench] finished in {elapsed_s:.1f}s -> {results_json}, {results_md}", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
