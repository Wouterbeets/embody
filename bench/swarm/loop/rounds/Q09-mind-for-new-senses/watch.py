#!/usr/bin/env python3
"""Record every file opened below a folder: watch.py FOLDER LOG. Nobody but a curious mind should open the world's code while minds are awake."""
import ctypes
import os
import struct
import sys
import time

OPEN, ISDIR = 0x20, 0x40000000
libc = ctypes.CDLL(None, use_errno=True)
fd, folders = libc.inotify_init(), {}
for base, dirs, _ in os.walk(sys.argv[1]):
    dirs[:] = [d for d in dirs if d != ".git"]
    wd = libc.inotify_add_watch(fd, os.fsencode(base), OPEN)
    if wd < 0:
        raise SystemExit(f"can't watch {base}: {os.strerror(ctypes.get_errno())}")
    folders[wd] = base
print(f"watching {len(folders)} folders", flush=True)
with open(sys.argv[2], "a", buffering=1) as log:
    while True:
        data, i = os.read(fd, 1 << 16), 0
        while i < len(data):
            wd, mask, _, n = struct.unpack_from("iIII", data, i)
            name = data[i + 16:i + 16 + n].rstrip(b"\0").decode(errors="replace")
            i += 16 + n
            if name and not mask & ISDIR and name != "mindbox.py":
                log.write(f"{time.strftime('%H:%M:%S')} {folders[wd]}/{name}\n")
