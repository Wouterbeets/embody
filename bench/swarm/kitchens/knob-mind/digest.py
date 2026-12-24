#!/usr/bin/env python3
"""Make a run's log readable: python3 digest.py RUN [FROM_S] [TO_S] [--frames N]
Prints the body's own bets with their times. Writes RUN/digest/track.csv (50 Hz: hands, pelvis, right and left hand joints, commanded and measured)
and the head camera's pictures, every Nth (default 10, so one a second), as RUN/digest/<time>.png."""
import argparse, base64, csv, json, struct, zlib
from pathlib import Path

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("a", nargs="?", type=float, default=0); ap.add_argument("b", nargs="?", type=float, default=1e9)
ap.add_argument("--frames", type=int, default=10); o = ap.parse_args()
out = Path(o.run) / "digest"; out.mkdir(exist_ok=True)


def png(path, rgb, w=320, h=240):
    raw = b"".join(b"\0" + rgb[r * w * 3:(r + 1) * w * 3] for r in range(h))
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(raw)) + part(b"IEND", b""))


seen = 0
with (out / "track.csv").open("w") as f:
    table = csv.writer(f)
    table.writerow(["t", "task", "held", "upright", "pelvis_x", "pelvis_y", "pelvis_z", "l_hand_x", "l_hand_y", "l_hand_z", "r_hand_x", "r_hand_y", "r_hand_z"]
                   + [f"q{i}" for i in range(43)] + [f"q_cmd{i}" for i in range(43)])
    for line in (Path(o.run) / "state/events.jsonl").open():
        p = json.loads(line)["payload"]
        s = p.get("state")
        if not s or not o.a <= s["t"] <= o.b:
            continue
        act = (p["bet"] or {}).get("act") or p.get("steer") or {}
        if p.get("result"):
            print(f"{s['t']:8.3f}  HARNESS BET {p['result']['id']} {'kept' if p['result']['kept'] else 'MISSED'}")
        if n := act.get("note"):
            for e in n["ended"]:
                print(f"{s['t']:8.3f}  {'kept  ' if e['kept'] else 'missed'} {e['id']}{' (failed early)' if e['failed'] else ''}")
            print(f"{s['t']:8.3f}  tries  {n['bet']} expecting {json.dumps(n['expect'])} within {n['within']}")
        if "frame" in s:
            if seen % o.frames == 0:
                png(out / f"{s['t']:08.2f}.png", zlib.decompress(base64.b64decode(s["frame"])))
            seen += 1
        if s["tick"] % 10 == 0:
            b = s["body"]
            table.writerow([s["t"], s["task"]["name"], s["held"], b["upright"], *b["pelvis_pos"], *b["l_hand"], *b["r_hand"], *s["motors"]["q"], *(act.get("q") or [""] * 43)])
