#!/usr/bin/env python3
"""Show a body's eye a recorded visit again, without a kitchen:  replay_eye.py BODY VISIT [--every 10] [--raw] [--until TICK]

VISIT is a folder that record.py filled with RECORD_EYE=1. Prints the microwave's tracks beside the truth, in the microwave's own axes seen from in front:
across (+ right), deep (+ into it), up, all in cm from the true start button. --raw prints single detections instead. The net's output is kept in VISIT/private/net.jsonl.
"""
import argparse
import json
import math
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("body")
ap.add_argument("visit")
ap.add_argument("--every", type=int, default=10)
ap.add_argument("--raw", action="store_true")
ap.add_argument("--until", type=int, default=10 ** 9)
a = ap.parse_args()
sys.path.insert(0, str(Path(a.body).resolve()))
import vision  # noqa: E402
from robot_core import Kin  # noqa: E402

priv = Path(a.visit) / "private"
truth = [json.loads(line) for line in open(priv / "truth.jsonl")]
head, truth = truth[0], [t for t in truth[1:] if "start_button" in t]
into = head["yaw"] + math.pi / 2                       # a fixture's front looks along its own -y
ux, uy = math.cos(into), math.sin(into)
B = truth[0]["start_button"]


def rel(p):
    dx, dy = p[0] - B[0], p[1] - B[1]
    return [round(100 * v, 1) for v in (dx * uy - dy * ux, dx * ux + dy * uy, p[2] - B[2])]


def frames():
    with open(priv / "eye.jsonl") as f, open(priv / "eye.bin", "rb") as pix:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                return                                  # the visit is still running
            pix.seek(e["at"])
            yield e["state"], pix.read(e["n"])


def detections():
    """[seq, dets, own body as hex] for every frame; run the net once and keep what it said"""
    kept = priv / "net.jsonl"
    if kept.exists():
        yield from map(json.loads, open(kept))
        return
    with tempfile.NamedTemporaryFile() as shm, open(str(kept) + ".part", "w") as out:
        shm.write(struct.pack("<IIQIIIIQ24s", 0x41544552, 1, 0, 320, 240, 3, 0, 0, b"") + bytes(320 * 240 * 3))
        shm.flush()
        net, done = vision.Net(shm.name), 0
        while not net.h:
            assert not net.error, net.error
            time.sleep(0.01)
        for n, (s, z) in enumerate(frames(), 1):
            shm.seek(8); shm.write(struct.pack("<Q", 1 << 63 | n)); shm.flush()
            shm.seek(64); shm.write(zlib.decompress(z)); shm.flush()
            shm.seek(8); shm.write(struct.pack("<Q", n)); shm.flush()
            while not (got := net.get(done)):
                time.sleep(0.001)
            done = got[0]
            row = [s["retina"]["seq"], got[1], got[2].hex()]
            out.write(json.dumps(row) + "\n")
            yield row
        net.close()
    Path(str(kept) + ".part").rename(kept)


if __name__ == "__main__":
    print("xml", head["xml"][-12:], "stop", rel(truth[0]["stop_button"]) if "stop_button" in truth[0] else None, "handle", rel(truth[0]["handle"]), "z", B[2], "size", head["size"])
    eye = vision.Eye()
    for i, ((s, _), (seq, dets, own)) in enumerate(zip(frames(), detections())):
        tick, b, m = s["tick"], s["body"], s["motors"]
        if tick > a.until:
            break
        if not (b["upright"] > 0.8 and b["pelvis_pos"][2] > 0.5 and b.get("valid", True)):
            continue
        cam = vision.Camera(Kin(m["q"], b["pelvis_quat"], b["pelvis_pos"]))
        eye.own = bytes.fromhex(own)
        dets = [(d[0], d[1], d[2], d[3], d[4], tuple(d[5]), d[6]) for d in dets]
        eye.see(dets, cam, tick)
        eye.out = eye.view(tick)
        if i % a.every:
            continue
        if a.raw:
            t = [cam.project((B[0], B[1], B[2])), cam.project(truth[0]["handle"])] + ([cam.project(truth[0]["stop_button"])] if "stop_button" in truth[0] else [])
            print(tick, "cam", rel(cam.C), "true px", [x and [round(v, 2) for v in x] for x in t],
                  [(vision.CLASSES[d[0]], round(d[1], 2), round(d[2]), round(d[3]), round(d[4], 2)) for d in dets if vision.CLASSES[d[0]].startswith("mw")])
        else:
            print(tick, "cam", rel(cam.C), [(t["cls"][3:], *rel((t["x"], t["y"], t["z"])), "v", t["votes"], "d", t["doubt"]) for t in eye.out if t["cls"].startswith("mw")])
