#!/usr/bin/env python3
"""Read the live RGB24 tracking camera framebuffer from /run/robot/retina.bin into JPEG/PNG(s).

Usage:
  ./snap.py [out.jpg]                         Save current frame as JPEG/PNG (default: snap.jpg)
  ./snap.py --strip 4 --interval 0.35 out.jpg Capture 4 frames into a 2x2 filmstrip + motion MAD
  ./snap.py --raw out.rgb                     Save raw RGB24 bytes for offline C testing
"""
import argparse
import os
import struct
import time
from PIL import Image, ImageDraw

SHM_PATH = os.environ.get("G1_RETINA_SHM", "/run/robot/retina.bin")
HDR_FMT = "<IIQIIIIQ24s"
HDR_SIZE = struct.calcsize(HDR_FMT)


def read_frame(path=SHM_PATH):
    with open(path, "rb") as f:
        hdr = f.read(HDR_SIZE)
        magic, ver, seq, w, h, ch, _res, t_ms, _pad = struct.unpack(HDR_FMT, hdr)
        raw = f.read(w * h * ch)
    return seq, w, h, t_ms, raw


def _save_img(img, path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        img.save(path, format="JPEG", quality=85)
    else:
        img.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="snap.jpg")
    ap.add_argument("--strip", type=int, default=0, help="Capture N frames into a grid filmstrip")
    ap.add_argument("--interval", type=float, default=0.35, help="Seconds between strip frames")
    ap.add_argument("--raw", action="store_true", help="Write raw RGB24 bytes instead of JPEG/PNG")
    args = ap.parse_args()

    if args.raw:
        seq, w, h, t_ms, raw = read_frame()
        with open(args.out, "wb") as f:
            f.write(raw)
        print(f"saved raw {w}x{h} seq={seq} t_ms={t_ms} -> {args.out}")
        return

    if args.strip > 1:
        frames = []
        for i in range(args.strip):
            if i > 0:
                time.sleep(args.interval)
            frames.append(read_frame())
        cols = 2
        rows = (len(frames) + 1) // 2
        w, h = frames[0][1], frames[0][2]
        grid = Image.new("RGB", (w * cols, h * rows))
        draw = ImageDraw.Draw(grid)
        diffs = []
        for i, (seq, fw, fh, t_ms, raw) in enumerate(frames):
            img = Image.frombytes("RGB", (fw, fh), raw)
            gx, gy = (i % cols) * w, (i // cols) * h
            grid.paste(img, (gx, gy))
            draw.rectangle([gx, gy, gx + 140, gy + 16], fill=(0, 0, 0))
            draw.text((gx + 4, gy + 2), f"#{i} seq={seq}", fill=(255, 255, 0))
            if i > 0:
                prev = frames[i - 1][4]
                mad = sum(abs(a - b) for a, b in zip(raw[::12], prev[::12])) / (len(raw) / 12)
                diffs.append(round(mad, 2))
        _save_img(grid, args.out)
        print(f"saved {len(frames)}-frame strip -> {args.out} (seqs={[f[0] for f in frames]}, mad_diffs={diffs})")
        return

    seq, w, h, t_ms, raw = read_frame()
    img = Image.frombytes("RGB", (w, h), raw)
    _save_img(img, args.out)
    print(f"saved {w}x{h} seq={seq} t_ms={t_ms} -> {args.out}")


if __name__ == "__main__":
    main()
