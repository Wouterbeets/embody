#!/usr/bin/env python3
"""Record which mind opens which file, so that one that leaves its folder is seen. Linux, root, fanotify.

    watch.py ROOT           run in the background; appends to ROOT/private/opens.jsonl
"""
import ctypes
import json
import os
import re
import struct
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
HERE = Path(__file__).resolve()
SEEN = tuple(f"{p}/" for p in {ROOT, HERE.parents[5], Path.home() / ".claude/projects", Path("/tmp"), Path("/mnt"), Path("/home"), Path("/srv")})     # Q21's didn't cover clones in /home
libc = ctypes.CDLL(None, use_errno=True)
fd = libc.fanotify_init(0, os.O_RDONLY | os.O_LARGEFILE)
for m in ["/", *(line.split()[1] for line in Path("/proc/mounts").read_text().splitlines() if line.split()[1].startswith(("/mnt", "/home")))]:
    bad = libc.fanotify_mark(fd, 0x1 | 0x10, ctypes.c_uint64(0x20), -100, m.encode())
    print("watching" if not bad else f"NOT watching ({os.strerror(ctypes.get_errno())})", m, flush=True)


def who(pid):
    """The minds named in the command lines and folders of a process and its parents, and its own command."""
    names, first = set(), None
    for _ in range(12):
        try:
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            cwd = os.readlink(f"/proc/{pid}/cwd")
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except OSError:
            break
        if "grow.py serve" in cmd or "score.py" in cmd:
            return "server", ""
        names |= set(re.findall(r"minds/([0-9a-f]{8})", f"{cmd} {cwd}"))
        first = first or cmd[:160]
        if pid <= 1:
            break
    return ",".join(sorted(names)), first or "gone"


last, cache = {}, {}
with (ROOT / "private" / "opens.jsonl").open("a") as out:
    while True:
        b, i = os.read(fd, 65536), 0
        while i < len(b):
            size, _, _, _, _, f, pid = struct.unpack_from("IBBHQii", b, i)
            i += size
            try:
                path = os.readlink(f"/proc/self/fd/{f}")
            except OSError:
                path = "?"
            os.close(f)
            if pid == os.getpid() or not path.startswith(SEEN) or "__pycache__" in path or "/.git/" in path or path.startswith("/tmp/claude-"):
                continue
            if pid not in cache:
                cache[pid] = who(pid)
            name, cmd = cache[pid]
            if name == "server" or time.time() - last.get((name, path), 0) < 300:
                continue
            last[name, path] = time.time()
            out.write(json.dumps([time.strftime("%H:%M:%S", time.gmtime()), name, pid, path, cmd]) + "\n")
            out.flush()
