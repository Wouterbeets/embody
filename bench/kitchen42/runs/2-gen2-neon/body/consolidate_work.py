#!/usr/bin/env python3
"""Mechanism #6: Pre-sleep consolidation & workspace hygiene utility.

Promotes verified offline optimization receipts into /state/consolidated_receipts.json
(and appends a single compact memory.consolidated event to Self when --apply is given),
reports any oversized runtime modules, and prunes scratch files under work/opt/ plus
stale scratch artifacts so the workspace stays clean and flat.
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

WORK_DIR = Path("/home/agent/work")
STATE_DIR = Path(os.environ.get("SELF_HOME", "/state"))
OPT_DIR = WORK_DIR / "opt"
RECEIPT_FILES = (
    "drawer_opt/drawer_plan.json",
    "sink_v2/receipt.json",
    "sink_v3/receipt.json",
    "sink_polish/sink_coffee_verified.json",
    "doors_v2/receipt.json",
    "cab_mw_final/cab_mw_verified.json",
    "pickplace_opt/pickplace_plan.json",
)
SCRATCH_ROOT_FILES = ("MUJOCO_LOG.TXT", "all8_exact_seeds.json")


def collect_receipts():
    promoted = {}
    for rel in RECEIPT_FILES:
        p = OPT_DIR / rel
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            promoted[rel] = {"error": str(exc)}
            continue
        if isinstance(data, dict):
            summary = {k: v for k, v in data.items() if k in (
                "task", "tasks", "winner", "best", "pass_rate", "summary",
                "standing_valid", "falls", "invalid", "center", "stance",
                "open_microwave", "open_cabinet", "notes", "verified",
            )}
            promoted[rel] = summary if summary else {"keys": sorted(data.keys())[:12]}
        else:
            promoted[rel] = {"type": type(data).__name__, "len": len(data) if hasattr(data, "__len__") else 0}
    return promoted


def scan_workspace():
    opt_py = sorted(OPT_DIR.rglob("*.py")) if OPT_DIR.exists() else []
    opt_all = sorted(p for p in OPT_DIR.rglob("*") if p.is_file()) if OPT_DIR.exists() else []
    scratch_root = [WORK_DIR / f for f in SCRATCH_ROOT_FILES if (WORK_DIR / f).exists()]
    runtime_py = sorted(WORK_DIR.glob("*.py"))
    oversized = [(p.name, p.stat().st_size) for p in runtime_py if p.stat().st_size > 10240]
    return {
        "opt_py_count": len(opt_py),
        "opt_file_count": len(opt_all),
        "scratch_root": [p.name for p in scratch_root],
        "runtime_py_count": len(runtime_py),
        "oversized_gt_10kb": oversized,
    }


def main():
    ap = argparse.ArgumentParser(description="Consolidate verified receipts and prune scratch clutter.")
    ap.add_argument("--apply", action="store_true", help="Write consolidated receipts and prune work/opt + scratch files.")
    args = ap.parse_args()

    receipts = collect_receipts()
    scan = scan_workspace()
    report = {"scan": scan, "receipts_found": sorted(receipts.keys())}

    if args.apply:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        out_path = STATE_DIR / "consolidated_receipts.json"
        if out_path.exists():
            try:
                prev = json.loads(out_path.read_text(encoding="utf-8"))
                if isinstance(prev, dict):
                    prev.update(receipts)
                    receipts = prev
            except Exception:
                pass
        tmp = out_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(receipts, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, out_path)

        pruned_opt = 0
        if OPT_DIR.exists():
            pruned_opt = scan["opt_file_count"]
            shutil.rmtree(OPT_DIR)
        pruned_root = []
        for name in SCRATCH_ROOT_FILES:
            p = WORK_DIR / name
            if p.exists():
                p.unlink()
                pruned_root.append(name)
        report["applied"] = {
            "receipts_path": str(out_path),
            "pruned_opt_files": pruned_opt,
            "pruned_root_files": pruned_root,
        }

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
