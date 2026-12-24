"""Coordinator utility. Validates data without importing contributed study modules."""

import argparse
import json
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import campaign as c


def inspect(lab):
    folder = c.ROOT / "out" / lab
    dev, lock, final = [folder / k for k in ("discovery.json", "freeze.json", "confirmation.json")]
    if not c.module_path(lab).is_file():
        c.require(not any(x.exists() for x in (dev, lock, final)), "missing study source")
        return {"state": "DESIGN"}
    if not dev.exists():
        c.require(not lock.exists() and not final.exists(), "missing discovery")
        return {"state": "CODE"}
    d = c.read(dev)
    h = c.make_header(lab)
    rows = c.validate(d, h)
    if len(rows) != len(list(c.keys(h))):
        c.require(not lock.exists() and not final.exists(), "incomplete frozen dataset")
        return {"state": "PARTIAL", "pairs": len(rows)}
    info = {"state": "REVIEW", "discovery": c.ranking(rows)[0]}
    if not lock.exists():
        c.require(not final.exists(), "confirmation without freeze")
        return info
    header = c.read(lock)
    c.require(header == c.make_header(lab, d, header["nonce"]), "freeze no longer matches")
    info["state"] = "FROZEN"
    if final.exists():
        more = c.validate(c.read(final), header)
        if len(more) == len(list(c.keys(header))):
            info["state"] = "RECEIVED"
            info["confirmation"] = c.ranking(more)[0]
        else:
            info["state"] = "CONFIRMING"
            info["pairs"] = len(more)
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="action", required=True)
    for action in ["card", "freeze", "command"]:
        p = sub.add_parser(action)
        p.add_argument("lab", choices=c.LABS)
    sub.add_parser("status")
    args = ap.parse_args()
    if args.action == "status":
        errors = 0
        for lab in c.LABS:
            try:
                print(lab, json.dumps(inspect(lab), sort_keys=True))
            except (ValueError, KeyError, TypeError, OSError) as e:
                errors += 1
                print(lab, "QUARANTINE", e)
        if errors:
            raise SystemExit(1)
        return
    lab = args.lab
    if args.action == "card":
        print(lab, json.dumps(c.LABS[lab], indent=2))
        return
    path = c.ROOT / "out" / lab
    if args.action == "freeze":
        c.require(
            inspect(lab)["state"] == "REVIEW", "only a complete, reviewed discovery may be frozen once"
        )
        h = c.make_header(lab, c.read(path / "discovery.json"), secrets.token_hex(12))
        with (path / "freeze.json").open("x") as f:
            f.write(json.dumps(h, indent=2) + "\n")
    c.require(inspect(lab)["state"] in ("FROZEN", "CONFIRMING"), "not awaiting confirmation")
    h = c.read(path / "freeze.json")
    print(
        f"python3 -I -B campaign.py run {lab} out/{lab}/confirmation.json --discovery out/{lab}/discovery.json --nonce {h['nonce']}"
    )


if __name__ == "__main__":
    main()
