#!/usr/bin/env python3
"""Snapshot the live 640x240 RoboCasa dual-camera RGB24 SHM retina to JPEG."""
import argparse
import mmap
import os
import struct

HDR_FMT = "<IIQIIIIQ24s"
HDR_SIZE = struct.calcsize(HDR_FMT)
BUSY_BIT = 1 << 63


def grab_frame(path: str):
    fd = os.open(path, os.O_RDONLY)
    try:
        st = os.fstat(fd)
        mm = mmap.mmap(fd, st.st_size, mmap.MAP_SHARED, mmap.PROT_READ)
        try:
            for _ in range(32):
                magic, ver, seq1, w, h, c, _, t_ms, _ = struct.unpack_from(HDR_FMT, mm, 0)
                if magic != 0x41544552 or ver != 1 or (seq1 & BUSY_BIT):
                    continue
                raw = bytes(mm[HDR_SIZE : HDR_SIZE + w * h * c])
                seq2 = struct.unpack_from("<Q", mm, 8)[0]
                if seq1 == seq2:
                    return seq1, w, h, c, t_ms, raw
        finally:
            mm.close()
    finally:
        os.close(fd)
    raise RuntimeError("could not grab coherent retina frame")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--retina", default="/run/robot/retina.bin")
    ap.add_argument("-o", "--out", default="snap.jpg")
    ap.add_argument("--panel", choices=["all", "both", "head", "view", "birdeye"], default="all")
    args = ap.parse_args()
    from PIL import Image

    seq, w, h, c, t_ms, raw = grab_frame(args.retina)
    img = Image.frombytes("RGB", (w, h), raw)
    n_panels = 3 if w >= 900 else 2
    pw = w // n_panels
    if args.panel == "head":
        img = img.crop((0, 0, pw, h))
    elif args.panel == "view":
        img = img.crop((pw, 0, pw * 2, h))
    elif args.panel == "birdeye" and n_panels >= 3:
        img = img.crop((pw * 2, 0, w, h))
    img.save(args.out, quality=88)
    print(f"saved {args.out} ({img.width}x{img.height} seq={seq} t_ms={t_ms})")


if __name__ == "__main__":
    main()
