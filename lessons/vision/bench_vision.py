import argparse
import json
import math
import mmap
import os
import random
import shlex
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WARM = 12
LAYERS = ("motion", "edges", "blobs")
HEADER = struct.Struct("<IIQIIIIQ24s")


def image(w, h, phase):
    scale = max(math.ceil(w / 480), math.ceil(h / 360))
    horizon = (h // (2 * scale) + phase) * scale
    rng = random.Random(17)
    data = bytearray(3 * w * h)
    for y in range(h):
        base = 16 if y < horizon else 192
        row = bytes(base + (v & 31) for v in rng.randbytes(w))
        offset = phase * scale
        row = row[-offset:] + row[:-offset]
        for channel in range(3):
            data[3 * y * w + channel : 3 * (y + 1) * w : 3] = row
    for x, color in [(20 + phase, b"\xff\0\0"), (64 + phase, b"\0\xff\0")]:
        for y in range(12 * scale, 24 * scale):
            start = (y * w + x * scale) * 3
            data[start : start + 60 * scale] = color * (20 * scale)
    return data


def world(width, height, frames):
    path = Path("retina").resolve()
    images = [image(width, height, phase) for phase in range(2)]
    scale = max(math.ceil(width / 480), math.ceil(height / 360))
    rows = []
    state = {"retina": str(path)}
    with path.open("w+b") as file:
        file.truncate(HEADER.size + len(images[0]))
        with mmap.mmap(file.fileno(), 0) as mem:
            for seq in range(1, frames + WARM + 1):
                phase = seq % 2
                HEADER.pack_into(
                    mem,
                    0,
                    0x41544552,
                    1,
                    seq | (1 << 63),
                    width,
                    height,
                    3,
                    0,
                    time.monotonic_ns() // 1000000,
                    b"",
                )
                mem[64:] = images[phase]
                struct.pack_into("<Q", mem, 8, seq)
                line = json.dumps(dict(state, t=seq, seq=seq))
                start = time.perf_counter_ns()
                print(line, flush=True)
                reply = input()
                elapsed = (time.perf_counter_ns() - start) / 1000
                (act,) = json.loads(reply)["acts"]
                for key in LAYERS:
                    if act[key]["seq"] != seq or act[key]["scale"] != scale:
                        raise RuntimeError((seq, act))
                x = (20 if seq == 1 else 64) + phase
                blob = act["blobs"]["top"]
                if (
                    len(blob) != 1
                    or blob[0]["box"] != [x, 12, x + 19, 23]
                    or blob[0]["area"] != 240
                    or act["tune"]["h_min"] != 100
                    or act["edges"]["horizon"]
                    not in (
                        height // (2 * scale) + phase - 1,
                        height // (2 * scale) + phase,
                    )
                    or (
                        seq > 1
                        and (
                            act["motion"]["diff"] <= 0
                            or abs(act["motion"]["flow_x"] - (2 * phase - 1)) > 0.2
                        )
                    )
                ):
                    raise RuntimeError((seq, act))
                state["vision_tune"] = act["tune"]
                if seq > WARM:
                    rows.append([act[k]["us"] for k in LAYERS] + [elapsed])
    Path("samples.json").write_text(json.dumps(rows))


def trial(binary, path, w, h, frames):
    path.mkdir()
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("EMBODY_", "SELF_"))
    }
    env["SELF_HOME"] = str(path / "home")

    def install(name, script):
        subprocess.run(
            ["self", "make", "command", name, name, "--resident", "jsonl"],
            input=script,
            text=True,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )

    for name in ("v1_motion", "v1_edges", "v4_blobs"):
        install(
            name,
            subprocess.check_output(
                [
                    binary,
                    "pack",
                    name,
                    HERE / (name + ".c"),
                    "--resident",
                    "jsonl",
                    "--sense",
                    "always",
                    "--build",
                    'cc -std=c99 -O3 -Wall -Wextra -Werror -o "$OUT" "$SRC" -lm',
                ],
                text=True,
            ),
        )
    install(
        "green",
        """#!/bin/sh
# owns: tune
# when: always
while read -r line; do echo '{"acts":[{"h_min":100,"h_max":140}]}'; done
""",
    )
    install(
        "observe",
        f"""#!{sys.executable}
# when: always
# after: tune
import sys,json
for line in sys.stdin:
    s=json.loads(line)
    print(json.dumps(dict(acts=[{{k:s.get(k) for k in ('motion','edges','blobs','tune')}}])),flush=True)
""",
    )
    (path / "off-mind").touch()
    cmd = shlex.join(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--world",
            str(w),
            str(h),
            str(frames),
        ]
    )
    (path / "world").write_text("#!/bin/sh\nexec " + cmd + "\n")
    (path / "world").chmod(0o755)
    run = subprocess.run(
        [binary, "run", path],
        check=False,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    events = (path / "home/events.jsonl").read_text().splitlines()
    failures = [line for line in events if json.loads(line)["name"] == "embody.failed"]
    if run.returncode or failures or not (path / "samples.json").exists():
        raise RuntimeError((run.stderr, run.stdout, failures[:2]))
    trace = [
        json.loads(line)
        for line in (path / "runs/trace.jsonl").read_text().splitlines()
    ]
    rows = json.loads((path / "samples.json").read_text())
    if (
        len(trace) != frames + WARM
        or len(rows) != frames
        or any(t["skipped"] for t in trace)
    ):
        raise RuntimeError("incomplete or skipped frames")
    print(f"{w}x{h} {frames} measured, {WARM} warm, 0 dropped; p50/p95/p99 us")
    for key, samples in zip((*LAYERS, "roundtrip"), zip(*rows)):
        ordered = sorted(samples)
        print(
            key,
            *(round(ordered[math.ceil(frames * q / 100) - 1], 1) for q in (50, 95, 99)),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=int, default=500)
    parser.add_argument("--world", type=int, nargs=3)
    args = parser.parse_args()
    if args.world:
        world(*args.world)
    elif args.frames < 1:
        parser.error("frames must be positive")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "embody"
            subprocess.run(
                ["go", "build", "-o", binary, "."], cwd=HERE.parents[1], check=True
            )
            for width, height in [(320, 240), (480, 360), (1280, 720)]:
                trial(binary, Path(tmp) / str(width), width, height, args.frames)
