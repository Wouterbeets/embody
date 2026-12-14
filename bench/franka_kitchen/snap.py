#!/usr/bin/env python3
"""Snapshot the live 480x360 Franka Kitchen RGB24 SHM retina to a JPEG image."""
import argparse
import mmap
import os
import struct
import sys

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
    args = ap.parse_args()
    from PIL import Image

    seq, w, h, c, t_ms, raw = grab_frame(args.retina)
    img = Image.frombytes("RGB", (w, h), raw)
    img.save(args.out, quality=88)
    print(f"saved {args.out} ({w}x{h} seq={seq} t_ms={t_ms})")


if __name__ == "__main__":
    main()
