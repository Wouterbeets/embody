#!/usr/bin/env python3
"""Log every file opened below the given folders, with the command that opened it: watch_opens.py LOG FOLDER...  (Linux, root)

A mechanical leak check: it sees reads that a search through tool calls could miss, such as a glob or a script's import.
"""
import ctypes
import os
import struct
import sys
import time

LIBC = ctypes.CDLL(None, use_errno=True)
FAN_OPEN, ADD, MOUNT, AT_FDCWD = 0x20, 0x1, 0x10, -100
fd = LIBC.fanotify_init(0, os.O_RDONLY | os.O_LARGEFILE)
if fd < 0:
    raise OSError(ctypes.get_errno(), "fanotify_init")
roots = [os.path.realpath(p) for p in sys.argv[2:]]
for p in roots:
    if LIBC.fanotify_mark(fd, ADD | MOUNT, ctypes.c_uint64(FAN_OPEN), AT_FDCWD, p.encode()):
        raise OSError(ctypes.get_errno(), f"fanotify_mark {p}")
with open(sys.argv[1], "a", buffering=1) as out:
    while True:
        buf = os.read(fd, 1 << 16)
        while buf:
            size, _, _, _, _, f, pid = struct.unpack_from("IBBHQii", buf)
            buf = buf[size:]
            if f < 0:
                continue
            path = os.readlink(f"/proc/self/fd/{f}")
            os.close(f)
            if pid == os.getpid() or not any(path.startswith(r + "/") for r in roots):
                continue
            chain, p = [], pid
            try:
                for _ in range(6):          # the command, and what started it
                    with open(f"/proc/{p}/cmdline", "rb") as c:
                        chain.append(c.read(300).replace(b"\0", b" ").decode(errors="replace").strip())
                    with open(f"/proc/{p}/stat") as c:
                        p = int(c.read().rsplit(")", 1)[1].split()[1])
                    if p <= 1:
                        break
            except OSError:
                pass
            out.write(f"{time.strftime('%H:%M:%S')}\t{path}\t{' < '.join(chain)}\n")
