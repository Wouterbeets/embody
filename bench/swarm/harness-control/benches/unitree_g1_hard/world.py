#!/usr/bin/env python3
"""hh stdio adapter for embody bench/unitree_g1_hard. Physics is the ORIGINAL HardUnitreeG1, imported unchanged.

env: EMBODY (repo root), SEED, SECONDS, LOCKSTEP=1|0, SEQ=1 adds "n" (count of lines really emitted).
Summary is printed on stderr as one line `HHOUT {json}` (the world jail has no writable host path).

LOCKSTEP=1: the world waits for the act of every tick.
LOCKSTEP=0: 500 Hz wall clock with run_stdio_world's rules (latest act received before the tick deadline wins, a
tick without an act holds 3 ticks and then goes to zero torque inside HardUnitreeG1). TWO deliberate changes:
  - output is non-blocking and drop-on-full (a frame that does not fit in the 4 KiB pipe is dropped whole);
    the original writes with a blocking flush;
  - stdin is polled at least once per tick even when the world is behind schedule; the original skips the read then,
    so a blocked harness could deadlock it.
"""
import fcntl, json, os, select, shutil, sys, tempfile, time

ROOT = os.environ.get("EMBODY", "/home/user/embody")
# physics regenerates g1_arena.xml next to the assets on import/reset, so it runs from a private copy (the mount is read-only;
# hh's own --world-overlay needs a newer bwrap than this host has: "Unknown option --overlay-src")
TMP = tempfile.mkdtemp()
for d in ("unitree_g1", "unitree_g1_hard"):
    shutil.copytree(f"{ROOT}/bench/{d}", f"{TMP}/{d}")
sys.path.insert(0, f"{TMP}/unitree_g1_hard")
import physics  # noqa: E402  (original, unmodified)

SEED, SECONDS = int(os.environ.get("SEED", "501")), float(os.environ.get("SECONDS", "60"))
LOCKSTEP, SEQ = os.environ.get("LOCKSTEP", "1") == "1", os.environ.get("SEQ", "0") == "1"
DT = 1.0 / physics.HZ


def pct(xs, q):
    return round(sorted(xs)[int(q * (len(xs) - 1))], 3) if xs else None


def finish(world, st, lat, wall0):
    res = world.summary()
    t_total = world.total_ticks
    res.update(st, wall_s=round(time.perf_counter() - wall0, 2), lockstep=LOCKSTEP, fresh_pct=round(100 * st["fresh"] / t_total, 2),
               valid_pct=round(100 * sum(w["valid"] for w in res["windows"]) / t_total, 2),
               lat_p50=pct(lat, .5), lat_p95=pct(lat, .95), lat_p99=pct(lat, .99), lat_max=pct(lat, 1.0))
    sys.stderr.write("\nHHOUT " + json.dumps(res, separators=(",", ":")) + "\n")
    sys.stderr.flush()


def lockstep(world):
    st, lat, wall0 = dict(fresh=0, null_acts=0, dropped_frames=0, late=0), [], time.perf_counter()
    for n in range(world.total_ticks):
        obs = world.observe()
        if SEQ:
            obs["n"] = n
        t0 = time.perf_counter()
        sys.stdout.write(json.dumps(obs, separators=(",", ":")) + "\n")
        sys.stdout.flush()
        line = sys.stdin.readline()
        if not line:
            break
        lat.append((time.perf_counter() - t0) * 1e3)
        act = json.loads(line)
        st["fresh"] += isinstance(act, dict)
        st["null_acts"] += act is None
        world.step(act)
    finish(world, st, lat, wall0)


def wallclock(world):
    fi, fo = sys.stdin.fileno(), sys.stdout.fileno()
    os.set_blocking(fo, False)
    try:
        fcntl.fcntl(fo, 1031, 4096)  # F_SETPIPE_SZ: keep the backlog to about two frames
    except OSError:
        pass
    st, lat, sent = dict(fresh=0, null_acts=0, dropped_frames=0, late=0, stale_acts=0, behind=0), [], {}
    pend, buf, n, eof = b"", b"", 0, False
    wall0 = time.perf_counter()

    def flush_out():
        nonlocal pend
        while pend:
            try:
                pend = pend[os.write(fo, pend):]
            except BlockingIOError:
                return
            except BrokenPipeError:
                pend = b""

    for tick in range(world.total_ticks):
        obs = world.observe()
        if SEQ:
            obs["n"] = n
        flush_out()
        if pend:
            st["dropped_frames"] += 1
        else:
            pend = json.dumps(obs, separators=(",", ":")).encode() + b"\n"
            n += 1
            sent[tick] = time.perf_counter()
            flush_out()
        # tick 0 gets 5 s, as in the original (process start-up)
        deadline = time.perf_counter() + 5.0 if tick == 0 else wall0 + (tick + 1) * DT
        act, first = None, True
        while not eof:
            rem = deadline - time.perf_counter()
            if rem <= 0 and not first:
                break
            if first and rem <= 0:
                st["behind"] += 1
            first = False
            r, w, _ = select.select([fi], [fo] if pend else [], [], max(0.0, rem))
            if w:
                flush_out()
            if not r:
                if w:
                    continue
                break
            chunk = os.read(fi, 65536)
            if not chunk:
                eof = True
                break
            *lines, buf = (buf + chunk).split(b"\n")
            current = False
            for line in lines:
                a = json.loads(line) if line else None
                if isinstance(a, dict) and "acts" in a:  # embody's own runtime sends a list
                    a = next((x for x in reversed(a["acts"] or []) if isinstance(x, dict)), None)
                if not isinstance(a, dict):
                    st["null_acts"] += 1
                    continue
                o = a.get("origin")
                if o in sent:
                    ms = (time.perf_counter() - sent.pop(o)) * 1e3
                    if tick:
                        lat.append(ms)
                        st["late"] += ms > 2.0
                current |= o == tick
                act = a
            if current:
                break
        if act is not None:
            st["fresh" if act.get("origin") == tick else "stale_acts"] += 1
        if tick == 0:
            wall0 = time.perf_counter()
            deadline = wall0 + DT
        world.step(act)
        rem = deadline - time.perf_counter()
        if rem > 0.00015:
            time.sleep(rem)
    st["missing"] = max(0, world.total_ticks - 1 - len(lat))
    finish(world, st, lat, wall0)


if __name__ == "__main__":
    w = physics.HardUnitreeG1(seed=SEED, seconds=SECONDS)
    (lockstep if LOCKSTEP else wallclock)(w)
