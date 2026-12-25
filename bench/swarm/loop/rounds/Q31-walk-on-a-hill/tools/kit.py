"""Score a body in the real kit: kit.py BODY_DIR OUT.json [first seed offset] [trials per family] [LOG_DIR] [--v3]

With offset 0 the seeds are the standard practice trials. Finished trials are kept, so the same command continues a stopped run.
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KIT = Path(__file__).resolve().parents[3] / "kit"
FAMILIES = ("weak_knee", "shove", "payload", "ice", "imu_bias", "new_firmware", "two_at_once", "strange")


def table(rows):
    mean = lambda f, r: sum(map(f, r)) / max(1, len(r))
    cells = " ".join(f"{f} {mean(lambda x: x['score'], [x for x in rows if x['family'] == f]):.3f}" for f in FAMILIES)
    g = {k: round(mean(lambda x: x["guards"].get(k, 0), rows), 3) for k in ("falls", "slide", "effort")}
    return f"{len(rows)} trials: {mean(lambda x: x['score'], rows):.4f} {g} | {cells}"


def main():
    v3 = "--v3" in sys.argv
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    body, out, first, n = a[0], Path(a[1]), int(a[2]) if len(a) > 2 else 0, int(a[3]) if len(a) > 3 else 20
    logs = Path(a[4]) if len(a) > 4 else None
    rows = json.loads(out.read_text()) if out.exists() else []
    done = {(r["family"], r["seed"]) for r in rows}

    def one(t):
        log = str(logs / f"{t[0]}-{t[1]}.jsonl") if logs else "/dev/null"
        play = [KIT / "robo12/play.py", body, *map(str, t), log, "3"] if v3 else [KIT / "robo12rough/play.py", body, *map(str, t), log]
        r = subprocess.run([sys.executable, *play], capture_output=True, text=True)
        got = json.loads(r.stdout.strip().splitlines()[-1])
        if "body_error" in got:
            got = {"family": t[0], "seed": t[1], "score": 0., "guards": {"falls": 20, "slide": 2, "effort": 1}, "error": got["body_error"]}
        rows.append(got)
        out.write_text(json.dumps(rows))

    todo = [(f, 1000 * i + first + s) for s in range(n) for i, f in enumerate(FAMILIES, 1)]
    if logs:
        logs.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [t for t in todo if t not in done]))
    print(table(rows))


if __name__ == "__main__":
    main()
