#!/usr/bin/env python3
"""Live real-time 500 Hz black-box MuJoCo N-link Pendulum Ladder server.

Starts at level=2 (2-link inverted pendulum) and climbs level=2 -> 3 -> ... -> 10
automatically whenever the controller solves `need_solves` (default 3) episodes on
the current level. Each episode lasts up to `ep_steps` (default 5000 = 10s) and
auto-resets after OOB (|x|>2.4m), timeout, or solve (1.5s continuous upright hold).

No offline Python sim is exposed to the agent: the agent only interacts via the
live 500 Hz Unix control socket (--listen) and passive read-only stream (--observe-listen).
"""
from __future__ import annotations

import argparse
import json
import os
import select
import socket
import sys
import time
from pathlib import Path

BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(BENCH))
from world import PendulumWorld  # noqa: E402

HZ = 500
DT = 1.0 / HZ
MAX_LEVEL = 20


def _send_latest(sock: socket.socket, pending: bytes, frame: bytes) -> bytes:
    out = pending or frame
    try:
        n = sock.send(out)
    except BlockingIOError:
        return pending
    return out[n:]


class LivePendulumLadder:
    def __init__(
        self,
        base_seed: int,
        duration_s: float,
        start_level: int = 2,
        ep_steps: int = 5000,
        reset_steps: int = 250,
        need_solves: int = 3,
        watchdog_ms: float = 100.0,
        initial_max_solved: int = 0,
        gif_dir: str = "",
        render_label: str = "embody + self",
    ):
        self.base_seed = base_seed
        self.total_ticks = int(duration_s * HZ)
        self.level = start_level
        self.ep_steps = ep_steps
        self.reset_steps = reset_steps
        self.need_solves = need_solves
        self.watchdog_s = watchdog_ms / 1000.0
        self.gif_dir = Path(gif_dir) if gif_dir else None
        self.render_label = render_label
        if self.gif_dir is not None:
            self.gif_dir.mkdir(parents=True, exist_ok=True)

        self.t = 0
        self.ep = 0
        self.cur_ep_seed = 0
        self.u_trace: list[float] = []
        self.level_solves = 0
        self.total_solves = 0
        self.max_level_solved = initial_max_solved
        self.max_level_reached = start_level
        self.level_solved_at_s: dict[str, float] = {}
        self.per_level: dict[str, dict] = {}
        self.rendered_gifs: list[str] = []

        self.in_reset = 0
        self.pending_events: list[dict] = []
        self.w: PendulumWorld | None = None
        self._start_episode()

    def _ensure_level_stats(self, lv: int) -> dict:
        k = str(lv)
        if k not in self.per_level:
            self.per_level[k] = {
                "episodes": 0,
                "solves": 0,
                "oobs": 0,
                "best_streak_s": 0.0,
                "max_tip_z": -10.0,
            }
        return self.per_level[k]

    def _start_episode(self) -> None:
        self.ep += 1
        self.cur_ep_seed = self.base_seed * 10000 + self.level * 1000 + self.ep
        self.u_trace = []
        self.w = PendulumWorld(links=self.level, seed=self.cur_ep_seed, steps=self.ep_steps, regime="nominal", plant="ladder")
        st = self._ensure_level_stats(self.level)
        st["episodes"] += 1

    def _spawn_gif_render(self, lv: int, solve_idx: int, ep_num: int, ep_seed: int, u_trace: list[float]) -> None:
        if self.gif_dir is None:
            return
        stem = f"level_{lv:02d}_solve{solve_idx}_ep{ep_num}"
        trace_p = self.gif_dir / f"{stem}.trace.json"
        gif_p = self.gif_dir / f"{stem}.gif"
        mp4_p = self.gif_dir / f"{stem}.mp4"
        trace_p.write_text(json.dumps({
            "links": lv,
            "ep": ep_num,
            "ep_seed": ep_seed,
            "level_solves": solve_idx,
            "need_solves": self.need_solves,
            "wall_s": round(self.t * DT, 2),
            "u_trace": u_trace,
        }))
        self.rendered_gifs.append(str(gif_p))
        import subprocess
        subprocess.Popen(
            [sys.executable, str(BENCH / "render_solve.py"),
             "--trace", str(trace_p), "--gif", str(gif_p), "--mp4", str(mp4_p),
             "--label", self.render_label],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )

    def step(self, u: float) -> dict:
        self.t += 1
        events = self.pending_events
        self.pending_events = []

        if self.in_reset > 0:
            self.in_reset -= 1
            if self.in_reset == 0:
                self._start_episode()
            obs = self._format_obs(status="reset", events=events)
            return obs

        assert self.w is not None
        self.u_trace.append(round(float(u), 6))
        o = self.w.step(u)
        lv_stats = self._ensure_level_stats(self.level)
        if o["tip_z"] > lv_stats["max_tip_z"]:
            lv_stats["max_tip_z"] = round(float(o["tip_z"]), 4)
        streak_s = round(self.w.cur_streak * DT, 3)
        if streak_s > lv_stats["best_streak_s"]:
            lv_stats["best_streak_s"] = streak_s

        solved_now = self.w.cur_streak >= self.w.need_streak
        if solved_now:
            self.level_solves += 1
            self.total_solves += 1
            lv_stats["solves"] += 1
            self._spawn_gif_render(self.level, self.level_solves, self.ep, self.cur_ep_seed, list(self.u_trace))
            self.pending_events.append({
                "name": "episode_solved",
                "payload": {"level": self.level, "ep": self.ep, "level_solves": self.level_solves, "need_solves": self.need_solves},
            })
            if self.level_solves >= self.need_solves:
                if self.level > self.max_level_solved:
                    self.max_level_solved = self.level
                    self.level_solved_at_s[str(self.level)] = round(self.t * DT, 2)
                if self.level < MAX_LEVEL:
                    old_lv = self.level
                    self.level += 1
                    self.max_level_reached = max(self.max_level_reached, self.level)
                    self.level_solves = 0
                    self.pending_events.append({
                        "name": "level_up",
                        "payload": {"from": old_lv, "to": self.level, "links": self.level},
                    })
            self.in_reset = self.reset_steps
        elif o["oob"] or o["done"]:
            if o["oob"]:
                lv_stats["oobs"] += 1
            self.in_reset = self.reset_steps

        return self._format_obs(status="ok", events=events, raw=o)

    def _format_obs(self, status: str, events: list[dict], raw: dict | None = None) -> dict:
        assert self.w is not None
        o = raw if raw is not None else self.w.obs()
        msg = {
            "t": self.t,
            "level": self.level,
            "links": self.w.links,
            "ep": self.ep,
            "ep_t": o["t"],
            "x": o["x"],
            "vx": o["vx"],
            "q": o["q"],
            "abs_q": o["abs_q"],
            "dq": o["dq"],
            "tip_x": o["tip_x"],
            "tip_z": o["tip_z"],
            "upright": o["upright"],
            "cur_streak": self.w.cur_streak,
            "need_streak": self.w.need_streak,
            "level_solves": self.level_solves,
            "need_solves": self.need_solves,
            "max_level_solved": self.max_level_solved,
            "oob": o["oob"],
            "status": status,
        }
        if events:
            msg["events"] = events
        return msg


def _parse_u(line: bytes) -> float | None:
    try:
        d = json.loads(line)
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    if "u" in d and isinstance(d["u"], (int, float)):
        return float(d["u"])
    acts = d.get("acts")
    if isinstance(acts, list) and acts:
        a = acts[-1]
        if isinstance(a, dict) and isinstance(a.get("u"), (int, float)):
            return float(a["u"])
    return None


def serve(args) -> None:
    for p in (args.listen, args.observe_listen):
        if p and os.path.exists(p):
            os.unlink(p)

    ctrl_srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    ctrl_srv.bind(args.listen)
    ctrl_srv.listen(4)
    ctrl_srv.setblocking(False)

    obs_srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    obs_srv.bind(args.observe_listen)
    obs_srv.listen(8)
    obs_srv.setblocking(False)

    if args.ready_file:
        Path(args.ready_file).write_text("ready\n")

    sim = LivePendulumLadder(
        base_seed=args.seed,
        duration_s=args.duration_s,
        start_level=args.start_level,
        ep_steps=args.ep_steps,
        reset_steps=args.reset_steps,
        need_solves=args.need_solves,
        watchdog_ms=args.watchdog_ms,
        initial_max_solved=args.initial_max_solved,
        gif_dir=args.gif_dir,
        render_label=args.render_label,
    )

    client: socket.socket | None = None
    client_buf = b""
    client_out = b""
    observers: list[list] = []
    backpressure_drops = 0

    last_u = 0.0
    last_cmd_t = 0.0
    ever_connected = False
    first_connect_s: float | None = None
    fresh_ticks = 0
    watchdog_trips = 0
    wd_active = False
    overruns = 0

    t0 = time.perf_counter()
    next_tick = t0
    last_live_write = 0.0
    live_path = Path(args.summary_out).with_name("world_live.json") if args.summary_out else None

    for tick in range(sim.total_ticks):
        # Accept connections
        while True:
            try:
                c, _ = ctrl_srv.accept()
                c.setblocking(False)
                if client is not None:
                    try:
                        client.close()
                    except OSError:
                        pass
                client = c
                client_buf = b""
                client_out = b""
                if not ever_connected:
                    ever_connected = True
                    first_connect_s = round(time.perf_counter() - t0, 3)
            except BlockingIOError:
                break
        while True:
            try:
                oc, _ = obs_srv.accept()
                oc.setblocking(False)
                observers.append([oc, b""])
            except BlockingIOError:
                break

        # Drain incoming commands from active client
        if client is not None:
            try:
                while True:
                    chunk = client.recv(65536)
                    if not chunk:
                        client.close()
                        client = None
                        client_buf = b""
                        break
                    client_buf += chunk
            except BlockingIOError:
                pass
            except OSError:
                try:
                    client.close()
                except OSError:
                    pass
                client = None
                client_buf = b""
            while b"\n" in client_buf:
                line, client_buf = client_buf.split(b"\n", 1)
                val = _parse_u(line)
                if val is not None:
                    last_u = max(-1.0, min(1.0, val))
                    last_cmd_t = time.perf_counter()
                    wd_active = False

        now = time.perf_counter()
        if last_cmd_t > 0.0 and (now - last_cmd_t) <= sim.watchdog_s:
            u_apply = last_u
            fresh_ticks += 1
        else:
            u_apply = 0.0
            if ever_connected and not wd_active and last_cmd_t > 0.0:
                watchdog_trips += 1
                wd_active = True

        obs = sim.step(u_apply)
        encoded = (json.dumps(obs, separators=(",", ":")) + "\n").encode()

        if client is not None:
            try:
                if client_out:
                    backpressure_drops += 1
                client_out = _send_latest(client, client_out, encoded)
            except OSError:
                try:
                    client.close()
                except OSError:
                    pass
                client = None
                client_buf = b""
                client_out = b""

        if observers:
            alive = []
            for ob in observers:
                try:
                    ob[1] = _send_latest(ob[0], ob[1], encoded)
                    alive.append(ob)
                except OSError:
                    try:
                        ob[0].close()
                    except OSError:
                        pass
            observers = alive

        if live_path is not None and (now - last_live_write) >= 1.0:
            last_live_write = now
            live_snapshot = {
                "steps": sim.t,
                "sim_s": round(sim.t * DT, 1),
                "level": sim.level,
                "max_level_reached": sim.max_level_reached,
                "max_level_solved": sim.max_level_solved,
                "level_solves": sim.level_solves,
                "total_solves": sim.total_solves,
                "level_solved_at_s": sim.level_solved_at_s,
                "per_level": sim.per_level,
                "fresh_cmd_pct": round(100.0 * fresh_ticks / max(1, sim.t), 2),
                "watchdog_trips": watchdog_trips,
                "backpressure_drops": backpressure_drops,
                "first_connect_s": first_connect_s,
            }
            tmp = live_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(live_snapshot, indent=2) + "\n")
            os.replace(tmp, live_path)

        next_tick += DT
        rem = next_tick - time.perf_counter()
        if rem > 0:
            if rem > 0.0005:
                time.sleep(rem - 0.0003)
            while time.perf_counter() < next_tick:
                pass
        elif rem < -0.01:
            overruns += 1
            next_tick = time.perf_counter()

    # Cleanup
    if client is not None:
        try:
            client.close()
        except OSError:
            pass
    for oc, _ in observers:
        try:
            oc.close()
        except OSError:
            pass
    ctrl_srv.close()
    obs_srv.close()

    summary = {
        "seed": args.seed,
        "duration_s": args.duration_s,
        "steps": sim.t,
        "start_level": args.start_level,
        "final_level": sim.level,
        "max_level_reached": sim.max_level_reached,
        "max_level_solved": sim.max_level_solved,
        "total_solves": sim.total_solves,
        "level_solved_at_s": sim.level_solved_at_s,
        "per_level": sim.per_level,
        "fresh_cmd_pct": round(100.0 * fresh_ticks / max(1, sim.t), 2),
        "watchdog_trips": watchdog_trips,
        "backpressure_drops": backpressure_drops,
        "first_connect_s": first_connect_s,
        "world_overruns": overruns,
    }
    if args.summary_out:
        Path(args.summary_out).write_text(json.dumps(summary, indent=2) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--duration-s", type=float, default=3600.0)
    ap.add_argument("--start-level", type=int, default=2)
    ap.add_argument("--ep-steps", type=int, default=5000)
    ap.add_argument("--reset-steps", type=int, default=250)
    ap.add_argument("--need-solves", type=int, default=3)
    ap.add_argument("--watchdog-ms", type=float, default=100.0)
    ap.add_argument("--listen", required=True)
    ap.add_argument("--observe-listen", required=True)
    ap.add_argument("--ready-file", default="")
    ap.add_argument("--summary-out", default="")
    ap.add_argument("--initial-max-solved", type=int, default=0)
    ap.add_argument("--gif-dir", default="")
    ap.add_argument("--render-label", default="embody + self")
    args = ap.parse_args()
    serve(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
