#!/usr/bin/env python3
"""Direct Unix-socket world bridge for embody run on the 500 Hz humanoid.

Connects straight to /run/robot/robot.sock (no middleman subprocess), drains
telemetry continuously so embody always sees the freshest tick, and forwards
embody's {"acts":[...]} replies back to the robot without re-parsing JSON on
the hot path. If EMBODY_BOOT_WAKE is set (or a boot_wake file sits next to this
script), injects a one-shot wake_mind on the very first state so the mind boots
immediately while any starter reflex keeps the robot upright.
"""
import json
import os
import socket
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SOCK = os.environ.get("ROBOT_SOCK", "/run/robot/robot.sock")
BOOT_FILE = os.path.join(HERE, "boot_wake")

cv = threading.Condition()
latest = [None]
sock_ref = [None]
eof = [False]


def reader():
    while True:
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(SOCK)
        except OSError:
            if not os.path.exists(SOCK):
                with cv:
                    eof[0] = True
                    cv.notify_all()
                return
            time.sleep(0.05)
            continue
        sock_ref[0] = s
        buf = b""
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
                if b"\n" in buf:
                    lines = buf.split(b"\n")
                    buf = lines[-1]
                    last_line = lines[-2]
                    if last_line:
                        with cv:
                            latest[0] = last_line + b"\n"
                            cv.notify()
        except OSError:
            pass
        finally:
            try:
                s.close()
            except OSError:
                pass
            sock_ref[0] = None
        if not os.path.exists(SOCK):
            with cv:
                eof[0] = True
                cv.notify_all()
            return
        time.sleep(0.05)


boot_why = os.environ.get("EMBODY_BOOT_WAKE", "").strip()
if not boot_why and os.path.exists(BOOT_FILE):
    try:
        boot_why = open(BOOT_FILE).read().strip()
        os.unlink(BOOT_FILE)
    except OSError:
        boot_why = ""

threading.Thread(target=reader, daemon=True).start()
last_sent = None
out = sys.stdout.buffer
inp = sys.stdin.buffer
first = True

while True:
    with cv:
        while (latest[0] is None or latest[0] is last_sent) and not eof[0]:
            cv.wait()
        if eof[0] and (latest[0] is None or latest[0] is last_sent):
            break
        line = latest[0]
    last_sent = line
    if first and boot_why:
        first = False
        try:
            obj = json.loads(line)
            obj["wake_mind"] = boot_why
            line = (json.dumps(obj, separators=(",", ":")) + "\n").encode()
        except ValueError:
            pass
    else:
        first = False
    try:
        out.write(line)
        out.flush()
    except BrokenPipeError:
        break
    reply = inp.readline()
    if not reply:
        break
    if b'"u"' in reply or b'"u.0"' in reply or b'"torque"' in reply:
        s = sock_ref[0]
        if s is not None:
            try:
                s.sendall(reply)
            except OSError:
                pass
