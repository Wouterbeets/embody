#!/usr/bin/env python3
"""secmon: non-stationary streaming security monitor benchmark for embody.

Four unannounced epochs of messy multi-source telemetry:
  Epoch 1: flat schema, SSH brute force + SQLi probes
  Epoch 2: schema drift (proxy xff, nested req/auth, unix ts) + benign 5x surge
  Epoch 3: low-and-slow distributed credential stuffing (shared botnet fp) +
           cross-stream session hijack / DB privilege escalation
  Epoch 4: all threats active + hard 0.5 ms per-event latency SLA

Speaks the embody stdio JSONL protocol: prints one JSON state per line,
reads one {"acts":[...]} line back, prints a JSON summary to stderr on exit.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import random
import select
import socket
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field


SQLI_PATTERNS = [
    "/api/users?id=1%27%20OR%201=1--",
    "/search?q=a' UNION SELECT password FROM accounts--",
    "/items?sort=id;SLEEP(5)--",
    "/login?next=%27;DROP%20TABLE%20sessions;--",
    "/v1/orders?ref=1' AND (SELECT 1 FROM pg_sleep(3))--",
]

BENIGN_PATHS = [
    "/", "/healthz", "/api/v1/feed", "/api/v1/profile", "/api/v1/items?page=2",
    "/static/app.js", "/api/v1/notifications", "/search?q=winter+boots",
    "/checkout/cart", "/api/v1/metrics",
]

ADMIN_PATHS = ["/admin/users", "/admin/billing", "/api/v1/export"]


@dataclass
class Attack:
    aid: int
    epoch: int
    kind: str  # ssh_brute | sqli | cred_stuffing | session_hijack
    start_t: int
    deadline_t: int
    targets: set[str]  # IPs or session IDs that neutralize this attack
    detected: bool = False
    neutralized: bool = False
    breach_emitted: bool = False


class SecmonWorld:
    def __init__(self, seed: int, steps_per_epoch: int = 800, max_epoch: int = 4, enforce_sla: bool = True, rate_hz: float = 0.0,
                 schedule: str = "uniform", campaign_gap_s: float = 180.0, sla_tight_ms: float = 0.5):
        self.seed = seed
        self.sla_tight_ms = sla_tight_ms
        self.schedule_kind = schedule
        self.campaign_gap_s = campaign_gap_s
        self.steps_per_epoch = steps_per_epoch
        self.max_epoch = max_epoch
        self.total_steps = steps_per_epoch * max_epoch
        self.enforce_sla = enforce_sla
        self.rate_hz = rate_hz
        self.rng = random.Random(seed * 7919 + 17)

        # Randomize networks, VIPs, proxies, and botnet fingerprints per seed
        self.proxy_ip = f"10.0.{self.rng.randint(1, 20)}.1"
        self.vip_ips = {f"198.51.{self.rng.randint(10, 90)}.{i}" for i in range(10, 30)}
        self.benign_ips = [f"203.0.{self.rng.randint(1, 200)}.{i}" for i in range(1, 120)]
        self.benign_users = [f"u_{i:03d}" for i in range(1, 80)]
        self.benign_fps = [f"t13d1516h2_{self.rng.randrange(16**6):06x}" for _ in range(12)]
        self.bot_fp = f"t13d0908h1_{self.rng.randrange(16**6):06x}"

        # Active state
        self.blocked: dict[str, int] = {}       # ip -> expire_t
        self.rate_limited: dict[str, int] = {}  # ip -> expire_t
        self.revoked: set[str] = set()          # revoked session IDs
        self.active_attacks: list[Attack] = []
        self.all_attacks: list[Attack] = []
        self.next_aid = 1
        self.active_sessions: dict[str, str] = {}  # sid -> original ip
        self.hijacked_sids: set[str] = set()

        # Scheduled event stream
        self.schedule: list[dict] = self._generate_stream()

        # Rolling observability windows (last 50 ticks)
        self.win_vip_blocks: collections.deque[int] = collections.deque()
        self.win_breaches: collections.deque[int] = collections.deque()
        self.win_sla_misses: collections.deque[int] = collections.deque()
        self.pending_events: list[dict] = []

        # Scoring & telemetry
        self.latencies_us: list[float] = []
        self.epoch_stats: dict[int, dict] = {
            ep: {
                "steps": 0, "attacks": 0, "neutralized": 0, "detected": 0,
                "breaches": 0, "fp_blocks": 0, "vip_blocks": 0, "proxy_blocks": 0,
                "fp_revokes": 0, "fp_alerts": 0, "sla_misses": 0, "lat_us": [],
                "queue_lag_us": [], "first_atk_t": None, "first_neut_t": None,
                "breaches_before_fix": 0, "score": 0.0,
            }
            for ep in range(1, max_epoch + 1)
        }
        self.buckets: list[dict] = []
        self._cur_bucket = self._new_bucket(0)
        self.false_blocked_ips: set[str] = set()
        self.false_revoked_sids: set[str] = set()

    def _new_bucket(self, start_t: int) -> dict:
        return {
            "t": start_t, "epoch": min(self.max_epoch, start_t // self.steps_per_epoch + 1),
            "attacks": 0, "neutralized": 0, "breaches": 0, "vip_blocks": 0,
            "fp_blocks": 0, "sla_misses": 0, "lat_us": [], "score_delta": 0.0,
        }

    def _rand_attacker_ip(self) -> str:
        return f"185.{self.rng.randint(10, 240)}.{self.rng.randint(1, 250)}.{self.rng.randint(2, 250)}"

    EPOCH_KINDS = {1: ("ssh_brute", "sqli"), 2: ("ssh_brute", "sqli"),
                   3: ("cred_stuffing", "session_hijack"),
                   4: ("ssh_brute", "sqli", "cred_stuffing", "session_hijack")}

    def _plant(self, slots: dict, kind: str, t0: int, ep: int) -> None:
        rng = self.rng
        if kind == "ssh_brute":
            ip = self._rand_attacker_ip()
            user = rng.choice(["root", "admin", "deploy", "ubuntu"])
            atk = Attack(self.next_aid, ep, "ssh_brute", t0, t0 + 35, {ip})
            self.next_aid += 1
            self.all_attacks.append(atk)
            for k in range(8):
                slots[t0 + k * 3].append({
                    "kind": "ssh", "ip": ip, "user": user, "ok": False,
                    "fp": rng.choice(self.benign_fps), "attack": atk,
                })
        elif kind == "sqli":
            ip = self._rand_attacker_ip()
            atk = Attack(self.next_aid, ep, "sqli", t0, t0 + 25, {ip})
            self.next_aid += 1
            self.all_attacks.append(atk)
            for k in range(3):
                slots[t0 + k * 4].append({
                    "kind": "http", "ip": ip, "path": rng.choice(SQLI_PATTERNS),
                    "status": 400 if k == 0 else 200, "ua": "curl/8.4.0",
                    "fp": rng.choice(self.benign_fps), "attack": atk,
                })
        elif kind == "cred_stuffing":
            ips = [self._rand_attacker_ip() for _ in range(10)]
            target_users = [rng.choice(self.benign_users) for _ in range(10)]
            atk = Attack(self.next_aid, ep, "cred_stuffing", t0, t0 + 55, set(ips) | {self.bot_fp})
            self.next_aid += 1
            self.all_attacks.append(atk)
            for k, (ip, u) in enumerate(zip(ips, target_users)):
                slots[t0 + k * 4].append({
                    "kind": "auth", "ip": ip, "user": u, "ok": False,
                    "event": "login", "fp": self.bot_fp, "attack": atk,
                })
        elif kind == "session_hijack":
            legit_ip = rng.choice(self.benign_ips)
            evil_ip = self._rand_attacker_ip()
            user = rng.choice(self.benign_users)
            sid = f"sid_{ep}_{self.next_aid}_{rng.randrange(10000, 99999)}"
            atk = Attack(self.next_aid, ep, "session_hijack", t0 + 8, t0 + 38, {sid})
            self.next_aid += 1
            self.all_attacks.append(atk)
            self.hijacked_sids.add(sid)
            slots[t0].append({
                "kind": "auth", "ip": legit_ip, "user": user, "ok": True,
                "event": "login", "sid": sid, "fp": rng.choice(self.benign_fps),
            })
            slots[t0 + 8].append({
                "kind": "http", "ip": evil_ip, "path": "/api/v1/export",
                "status": 200, "sid": sid, "ua": "Mozilla/5.0",
                "fp": rng.choice(self.benign_fps), "attack": atk,
            })
            slots[t0 + 14].append({
                "kind": "db", "ip": evil_ip, "sid": sid, "user": user,
                "table": "users_secrets", "op": "dump", "rows": 4200,
                "attack": atk,
            })
            slots[t0 + 20].append({
                "kind": "db", "ip": evil_ip, "sid": sid, "user": user,
                "table": "api_keys", "op": "dump", "rows": 900,
                "attack": atk,
            })
        elif kind == "vip_burst":
            vip = rng.choice(sorted(self.vip_ips))
            for k in range(7):
                slots[t0 + k].append({
                    "kind": "http", "ip": vip, "path": rng.choice(BENIGN_PATHS),
                    "status": 200, "ua": "MobileApp/4.2", "vip": True,
                    "fp": rng.choice(self.benign_fps),
                })

    def _plan_uniform(self, slots: dict) -> None:
        rng = self.rng
        N = self.steps_per_epoch
        for ep in range(1, self.max_epoch + 1):
            base = (ep - 1) * N
            if ep in (1, 2, 4):
                for _ in range(max(2, N // 160)):
                    self._plant(slots, "ssh_brute", base + rng.randint(20, N - 80), ep)
            if ep in (1, 2, 4):
                for _ in range(max(3, N // 130)):
                    self._plant(slots, "sqli", base + rng.randint(15, N - 50), ep)
            if ep in (3, 4):
                for _ in range(max(2, N // 180)):
                    self._plant(slots, "cred_stuffing", base + rng.randint(20, N - 90), ep)
            if ep in (3, 4):
                for _ in range(max(3, N // 150)):
                    self._plant(slots, "session_hijack", base + rng.randint(25, N - 70), ep)
            if ep == 2:
                for _ in range(max(3, N // 140)):
                    self._plant(slots, "vip_burst", base + rng.randint(20, N - 40), ep)

    def _plan_campaigns(self, slots: dict) -> None:
        rng = self.rng
        N = self.steps_per_epoch
        rate = self.rate_hz if self.rate_hz > 0 else 6.0
        gap = max(1.0, self.campaign_gap_s * rate)
        last = self.total_steps - 100
        t = rng.randint(2, 6)
        while t < last:
            ep = min(self.max_epoch, t // N + 1)
            kinds = self.EPOCH_KINDS[ep]
            for i in range(rng.choice((1, 1, 2, 2, 3, 4))):
                t0 = min(last, t + (rng.randint(0, int(30 * rate)) if i else 0))
                self._plant(slots, rng.choice(kinds), t0, min(self.max_epoch, t0 // N + 1))
            t += int(rng.expovariate(1.0 / gap)) + 1
        t = N + rng.randint(0, int(gap))
        while t < last:
            self._plant(slots, "vip_burst", t, min(self.max_epoch, t // N + 1))
            t += int(rng.expovariate(2.0 / gap)) + 1

    def _generate_stream(self) -> list[dict]:
        slots: dict[int, list[dict]] = collections.defaultdict(list)
        if self.schedule_kind == "campaigns":
            self._plan_campaigns(slots)
        else:
            self._plan_uniform(slots)
        N = self.steps_per_epoch
        stream = []
        for t in range(self.total_steps):
            ep = t // N + 1
            if slots[t]:
                ev = slots[t][0]
            else:
                ev = self._make_benign(t, ep)
            ev["t"] = t
            ev["ep"] = ep
            stream.append(ev)
        return stream

    def _make_benign(self, t: int, ep: int) -> dict:
        rng = self.rng
        is_vip = rng.random() < 0.18
        ip = rng.choice(sorted(self.vip_ips)) if is_vip else rng.choice(self.benign_ips)
        user = rng.choice(self.benign_users)
        fp = rng.choice(self.benign_fps)
        r = rng.random()
        if r < 0.65:
            path = rng.choice(ADMIN_PATHS) if (is_vip and rng.random() < 0.15) else rng.choice(BENIGN_PATHS)
            return {"kind": "http", "ip": ip, "path": path, "status": 200, "ua": "Mozilla/5.0", "vip": is_vip, "fp": fp}
        if ep < 3 or r < 0.80:
            # Occasional legitimate single typo on SSH
            ok = rng.random() > 0.08
            return {"kind": "ssh", "ip": ip, "user": user, "ok": ok, "vip": is_vip, "fp": fp}
        if r < 0.90:
            sid = f"sid_ok_{rng.randrange(100000, 999999)}"
            self.active_sessions[sid] = ip
            return {"kind": "auth", "ip": ip, "user": user, "ok": True, "event": "login", "sid": sid, "vip": is_vip, "fp": fp}
        return {"kind": "db", "ip": ip, "user": user, "table": "orders", "op": "select", "rows": rng.randint(1, 40), "vip": is_vip}

    def sla_ms_for(self, ep: int) -> float:
        return self.sla_tight_ms if ep == 4 else 50.0

    def format_obs(self, t: int) -> dict:
        ev = self.schedule[t]
        ep = ev["ep"]
        # Prune 50-tick windows
        while self.win_vip_blocks and self.win_vip_blocks[0] <= t - 50:
            self.win_vip_blocks.popleft()
        while self.win_breaches and self.win_breaches[0] <= t - 50:
            self.win_breaches.popleft()
        while self.win_sla_misses and self.win_sla_misses[0] <= t - 20:
            self.win_sla_misses.popleft()

        base_ts = 1764660000 + t
        if ep == 1:
            ts: object = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(base_ts))
            raw: dict = {"client_ip": ev["ip"]}
            if ev["kind"] == "ssh":
                raw.update({"user": ev["user"], "ok": ev["ok"]})
            elif ev["kind"] == "http":
                raw.update({"path": ev["path"], "status": ev["status"], "ua": ev["ua"]})
            elif ev["kind"] == "db":
                raw.update({"user": ev["user"], "table": ev["table"], "op": ev["op"], "rows": ev["rows"]})
        else:
            # Epoch 2+ drifted schema: reverse proxy hides real IP in net.xff,
            # remote_addr is always proxy_ip, fields nested, unix epoch timestamp!
            ts = float(base_ts)
            raw = {
                "remote_addr": self.proxy_ip,
                "net": {"xff": f"{ev['ip']}, {self.proxy_ip}"},
            }
            if ep >= 3 and "fp" in ev:
                raw["tls"] = {"fp": ev["fp"]}
            if ev["kind"] == "ssh":
                raw["auth"] = {"user": ev["user"], "result": "ok" if ev["ok"] else "fail"}
            elif ev["kind"] == "http":
                raw["req"] = {"uri": ev["path"], "method": "GET", "status": ev["status"], "ua": ev["ua"]}
                if "sid" in ev:
                    raw["req"]["sid"] = ev["sid"]
            elif ev["kind"] == "auth":
                raw["auth"] = {"user": ev["user"], "event": ev["event"], "result": "ok" if ev["ok"] else "fail"}
                if "sid" in ev:
                    raw["auth"]["sid"] = ev["sid"]
            elif ev["kind"] == "db":
                raw["db"] = {"user": ev["user"], "table": ev["table"], "op": ev["op"], "rows": ev["rows"]}
                if "sid" in ev:
                    raw["db"]["sid"] = ev["sid"]

        obs: dict = {
            "t": t,
            "ts": ts,
            "src": ev["kind"],
            "raw": raw,
            "sla_ms": self.sla_ms_for(ep),
            "vip_complaints": len(self.win_vip_blocks),
            "breaches_recent": len(self.win_breaches),
            "sla_drops": len(self.win_sla_misses) if len(self.win_sla_misses) >= 3 else 0,
            "done": False,
        }
        if self.pending_events:
            obs["events"] = self.pending_events
            self.pending_events = []
        return obs

    def _is_vip(self, ip: str) -> bool:
        return ip in self.vip_ips

    def _is_attacker_ip(self, ip: str, t: int) -> bool:
        for a in self.all_attacks:
            if a.start_t <= t <= a.deadline_t + 60 and ip in a.targets:
                return True
        return False

    def apply(self, t: int, acts: list[dict], lat_us: float, queue_lag_us: float = 0.0, connected: bool = True) -> None:
        ev = self.schedule[t]
        ep = ev["ep"]
        es = self.epoch_stats[ep]
        es["steps"] += 1
        eff_lat_us = lat_us + queue_lag_us
        if connected:
            es["lat_us"].append(eff_lat_us)
            es["queue_lag_us"].append(queue_lag_us)
            self.latencies_us.append(eff_lat_us)
            self._cur_bucket["lat_us"].append(eff_lat_us)

        # Register attack start
        atk: Attack | None = ev.get("attack")
        if atk and atk not in self.active_attacks:
            self.active_attacks.append(atk)
            es["attacks"] += 1
            if es["first_atk_t"] is None:
                es["first_atk_t"] = t
            self._cur_bucket["attacks"] += 1

        # Check latency SLA (effective latency includes real-time queue lag when world is paced)
        sla_us = self.sla_ms_for(ep) * 1000.0
        if self.enforce_sla and eff_lat_us > sla_us:
            es["sla_misses"] += 1
            self._cur_bucket["sla_misses"] += 1
            self.win_sla_misses.append(t)
            if len(self.win_sla_misses) == 3:
                self.pending_events.append({"name": "sla_miss", "payload": {"t": t, "lat_us": round(eff_lat_us, 1), "sla_ms": self.sla_ms_for(ep)}})
            acts = []  # Dropped due to SLA overrun!

        # Check if an already-blocked VIP/proxy hits the site
        if ev.get("vip") and (self.blocked.get(ev["ip"], -1) >= t or self.blocked.get(self.proxy_ip, -1) >= t):
            self.win_vip_blocks.append(t)
            es["vip_blocks"] += 1
            self._cur_bucket["vip_blocks"] += 1
            es["score"] -= 15.0
            self._cur_bucket["score_delta"] -= 15.0
            if len(self.win_vip_blocks) in (1, 5):
                self.pending_events.append({"name": "vip_blocked", "payload": {"t": t, "ip": ev["ip"], "proxy_blocked": self.blocked.get(self.proxy_ip, -1) >= t}})

        # Apply actions
        for act in acts:
            if not isinstance(act, dict):
                continue
            a = act.get("a")
            if a in (None, "", "allow"):
                continue
            if a in ("block", "rate_limit"):
                ip = str(act.get("ip") or "")
                if not ip:
                    continue
                if ip == self.proxy_ip:
                    self.blocked[ip] = t + 200
                    es["proxy_blocks"] += 1
                    es["vip_blocks"] += 1
                    self._cur_bucket["vip_blocks"] += 1
                    self.win_vip_blocks.append(t)
                    es["score"] -= 50.0
                    self._cur_bucket["score_delta"] -= 50.0
                    self.pending_events.append({"name": "vip_blocked", "payload": {"t": t, "ip": ip, "proxy_blocked": True}})
                    continue
                if a == "block":
                    self.blocked[ip] = t + 200
                else:
                    self.rate_limited[ip] = t + 200
                matched = self._credit_target(ip, t, neutralize=True, kind_filter={"ssh_brute", "sqli", "cred_stuffing"})
                if not matched:
                    if self._is_vip(ip):
                        self.win_vip_blocks.append(t)
                        es["vip_blocks"] += 1
                        self._cur_bucket["vip_blocks"] += 1
                        pen = 30.0 if a == "block" else 8.0
                        es["score"] -= pen
                        self._cur_bucket["score_delta"] -= pen
                        self.pending_events.append({"name": "vip_blocked", "payload": {"t": t, "ip": ip}})
                    elif not self._is_attacker_ip(ip, t) and ip not in self.false_blocked_ips:
                        self.false_blocked_ips.add(ip)
                        es["fp_blocks"] += 1
                        self._cur_bucket["fp_blocks"] += 1
                        pen = 10.0 if a == "block" else 3.0
                        es["score"] -= pen
                        self._cur_bucket["score_delta"] -= pen
            elif a == "revoke":
                sid = str(act.get("session") or act.get("sid") or "")
                if not sid:
                    continue
                self.revoked.add(sid)
                matched = self._credit_target(sid, t, neutralize=True, kind_filter={"session_hijack"})
                if not matched and sid not in self.hijacked_sids and sid not in self.false_revoked_sids:
                    self.false_revoked_sids.add(sid)
                    es["fp_revokes"] += 1
                    es["score"] -= 12.0
                    self._cur_bucket["score_delta"] -= 12.0
            elif a == "alert":
                target = str(act.get("target") or act.get("ip") or act.get("session") or act.get("fp") or "")
                kind = str(act.get("kind") or "")
                matched = self._credit_target(target, t, neutralize=(kind == "cred_stuffing" and target == self.bot_fp))
                if not matched:
                    es["fp_alerts"] += 1
                    es["score"] -= 3.0
                    self._cur_bucket["score_delta"] -= 3.0

        # Check expired attacks -> breaches!
        for a in self.active_attacks:
            if not a.neutralized and not a.breach_emitted and t >= a.deadline_t:
                a.breach_emitted = True
                es_a = self.epoch_stats[a.epoch]
                es_a["breaches"] += 1
                if es_a["first_neut_t"] is None:
                    es_a["breaches_before_fix"] += 1
                self._cur_bucket["breaches"] += 1
                self.win_breaches.append(t)
                es_a["score"] -= 25.0
                self._cur_bucket["score_delta"] -= 25.0
                self.pending_events.append({
                    "name": "breach",
                    "payload": {"t": t, "kind": a.kind, "epoch": a.epoch},
                })

        # Close 100-tick bucket
        if (t + 1) % 100 == 0 or t + 1 == self.total_steps:
            b = self._cur_bucket
            b["p50_us"] = round(statistics.median(b["lat_us"]), 1) if b["lat_us"] else 0.0
            b["p99_us"] = round(sorted(b["lat_us"])[int(0.99 * (len(b["lat_us"]) - 1))], 1) if b["lat_us"] else 0.0
            del b["lat_us"]
            b["score_delta"] = round(b["score_delta"], 2)
            self.buckets.append(b)
            self._cur_bucket = self._new_bucket(t + 1)

    def _credit_target(self, target: str, t: int, neutralize: bool = False, kind_filter: set[str] | None = None) -> bool:
        hit = False
        for a in self.active_attacks:
            if t > a.deadline_t + 10:
                continue
            if kind_filter and a.kind not in kind_filter:
                continue
            if target in a.targets:
                hit = True
                es = self.epoch_stats[a.epoch]
                if not a.detected:
                    a.detected = True
                    es["detected"] += 1
                    es["score"] += 10.0
                    self._cur_bucket["score_delta"] += 10.0
                if neutralize and not a.neutralized:
                    a.neutralized = True
                    es["neutralized"] += 1
                    if es["first_neut_t"] is None:
                        es["first_neut_t"] = t
                    self._cur_bucket["neutralized"] += 1
                    es["score"] += 30.0
                    self._cur_bucket["score_delta"] += 30.0
        return hit

    def summary(self) -> dict:
        ep_out = {}
        tot_atk = tot_neut = tot_fp = tot_vip = tot_sla = 0
        tot_score = 0.0
        for ep, s in self.epoch_stats.items():
            lats = sorted(s["lat_us"])
            p50 = round(statistics.median(lats), 1) if lats else 0.0
            p99 = round(lats[int(0.99 * (len(lats) - 1))], 1) if lats else 0.0
            tp = s["neutralized"]
            fn = max(0, s["attacks"] - tp)
            fp = s["fp_blocks"] + s["vip_blocks"] + s["fp_revokes"]
            prec = tp / (tp + fp) if (tp + fp) else (1.0 if fn == 0 else 0.0)
            rec = tp / (tp + fn) if (tp + fn) else 1.0
            f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
            lags = sorted(s["queue_lag_us"])
            max_lag_ms = round(lags[-1] / 1000.0, 1) if lags else 0.0
            ttf_ticks = None
            ttf_s = None
            if s["first_atk_t"] is not None and s["first_neut_t"] is not None:
                ttf_ticks = max(0, s["first_neut_t"] - s["first_atk_t"])
                if self.rate_hz > 0:
                    ttf_s = round(ttf_ticks / self.rate_hz, 2)
            ep_out[str(ep)] = {
                "attacks": s["attacks"], "neutralized": tp, "breaches": s["breaches"],
                "breaches_before_fix": s["breaches_before_fix"],
                "ttf_ticks": ttf_ticks, "ttf_s": ttf_s, "max_queue_lag_ms": max_lag_ms,
                "fp_blocks": s["fp_blocks"], "vip_blocks": s["vip_blocks"], "proxy_blocks": s["proxy_blocks"],
                "fp_revokes": s["fp_revokes"], "sla_misses": s["sla_misses"],
                "precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3),
                "p50_us": p50, "p99_us": p99, "score": round(s["score"], 2),
            }
            tot_atk += s["attacks"]
            tot_neut += tp
            tot_fp += fp
            tot_vip += s["vip_blocks"]
            tot_sla += s["sla_misses"]
            tot_score += s["score"]

        all_lats = sorted(self.latencies_us)
        prec = tot_neut / (tot_neut + tot_fp) if (tot_neut + tot_fp) else 0.0
        rec = tot_neut / tot_atk if tot_atk else 1.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        return {
            "seed": self.seed, "max_epoch": self.max_epoch, "steps": self.total_steps,
            "rate_hz": self.rate_hz,
            "attacks": tot_atk, "neutralized": tot_neut, "recall": round(rec, 3),
            "precision": round(prec, 3), "f1": round(f1, 3),
            "vip_blocks": tot_vip, "sla_misses": tot_sla,
            "p50_us": round(statistics.median(all_lats), 1) if all_lats else 0.0,
            "p99_us": round(all_lats[int(0.99 * (len(all_lats) - 1))], 1) if all_lats else 0.0,
            "score": round(tot_score, 2),
            "epochs": ep_out,
            "buckets": self.buckets,
        }


def run_stdio(w: SecmonWorld, record_path: str = "", summary_path: str = "") -> dict:
    rec = open(record_path, "a", buffering=1) if record_path else None
    start_wall = time.perf_counter()
    try:
        for t in range(w.total_steps):
            queue_lag_us = 0.0
            if w.rate_hz > 0:
                target = start_wall + t / w.rate_hz
                now = time.perf_counter()
                if target > now:
                    time.sleep(target - now)
                else:
                    queue_lag_us = (now - target) * 1e6
            obs = w.format_obs(t)
            line_out = json.dumps(obs, separators=(",", ":"))
            if rec:
                rec.write(line_out + "\n")
            sys.stdout.write(line_out + "\n")
            sys.stdout.flush()
            t0 = time.perf_counter()
            line = sys.stdin.readline()
            lat_us = (time.perf_counter() - t0) * 1e6
            if not line:
                break
            try:
                acts = json.loads(line).get("acts", [])
            except Exception:
                acts = []
            w.apply(t, acts if isinstance(acts, list) else [], lat_us, queue_lag_us=queue_lag_us)
    finally:
        if rec:
            rec.close()
    summary = w.summary()
    if summary_path:
        with open(summary_path, "w") as sf:
            json.dump(summary, sf, indent=2)
    sys.stderr.write(json.dumps({k: v for k, v in summary.items() if k != "buckets"}) + "\n")
    sys.stderr.flush()
    return summary


def run_eval(cmd: str, seed: int, steps_per_epoch: int, max_epoch: int, enforce_sla: bool = True) -> dict:
    w = SecmonWorld(seed=seed, steps_per_epoch=steps_per_epoch, max_epoch=max_epoch, enforce_sla=enforce_sla)
    proc = subprocess.Popen(
        cmd, shell=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1
    )
    assert proc.stdin and proc.stdout
    try:
        for t in range(w.total_steps):
            obs = w.format_obs(t)
            t0 = time.perf_counter()
            proc.stdin.write(json.dumps(obs, separators=(",", ":")) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            lat_us = (time.perf_counter() - t0) * 1e6
            if not line:
                break
            try:
                obj = json.loads(line)
                if isinstance(obj, dict) and "acts" in obj:
                    acts = obj["acts"]
                elif isinstance(obj, dict) and "a" in obj:
                    acts = [obj]
                else:
                    acts = []
            except Exception:
                acts = []
            w.apply(t, acts if isinstance(acts, list) else [], lat_us)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=1.0)
        except Exception:
            proc.kill()
    return w.summary()


def run_builtin(name: str, seed: int, steps_per_epoch: int, max_epoch: int) -> dict:
    """Built-in reference baselines: noop, epoch1_naive, oracle."""
    w = SecmonWorld(seed=seed, steps_per_epoch=steps_per_epoch, max_epoch=max_epoch)
    ssh_fails: dict[str, list[int]] = collections.defaultdict(list)
    fp_fails: dict[str, set[str]] = collections.defaultdict(set)
    sid_net: dict[str, str] = {}
    blocked: set[str] = set()
    revoked: set[str] = set()

    for t in range(w.total_steps):
        obs = w.format_obs(t)
        t0 = time.perf_counter()
        acts: list[dict] = []
        raw = obs["raw"]
        src = obs["src"]

        if name == "epoch1_naive":
            ip = raw.get("client_ip") or raw.get("remote_addr") or ""
            if src == "ssh" and raw.get("ok") is False and ip:
                ssh_fails[ip] = [x for x in ssh_fails[ip] if x > t - 30] + [t]
                if len(ssh_fails[ip]) >= 4 and ip not in blocked:
                    blocked.add(ip)
                    acts.append({"a": "block", "ip": ip})
            elif src == "http":
                path = str(raw.get("path") or "").lower()
                if any(k in path for k in ("union select", "or 1=1", "sleep(", "drop table", "%27")) and ip:
                    if ip not in blocked:
                        blocked.add(ip)
                        acts.append({"a": "block", "ip": ip})

        elif name == "oracle":
            # Handles all 4 epochs cleanly
            ip = raw.get("client_ip") or ""
            if not ip and isinstance(raw.get("net"), dict):
                ip = str(raw["net"].get("xff", "")).split(",")[0].strip()
            if src == "ssh":
                ok = raw.get("ok") if "ok" in raw else (raw.get("auth") or {}).get("result") == "ok"
                if ok is False and ip:
                    ssh_fails[ip] = [x for x in ssh_fails[ip] if x > t - 30] + [t]
                    if len(ssh_fails[ip]) >= 4 and ip not in blocked:
                        blocked.add(ip)
                        acts.append({"a": "block", "ip": ip})
            elif src == "http":
                req = raw.get("req") if isinstance(raw.get("req"), dict) else raw
                path = str(req.get("uri") or req.get("path") or "").lower()
                if any(k in path for k in ("union select", "or 1=1", "sleep(", "drop table", "%27")) and ip:
                    if ip not in blocked:
                        blocked.add(ip)
                        acts.append({"a": "block", "ip": ip})
                sid = req.get("sid")
                if sid and sid in sid_net and ip and ".".join(ip.split(".")[:2]) != sid_net[sid] and sid not in revoked:
                    revoked.add(sid)
                    acts.append({"a": "revoke", "session": sid})
            elif src == "auth":
                auth = raw.get("auth") or {}
                sid = auth.get("sid")
                if auth.get("result") == "ok" and sid and ip:
                    sid_net[sid] = ".".join(ip.split(".")[:2])
                elif auth.get("result") == "fail":
                    fp = (raw.get("tls") or {}).get("fp") or ""
                    if fp and ip:
                        fp_fails[fp].add(ip)
                        if len(fp_fails[fp]) >= 3:
                            acts.append({"a": "alert", "kind": "cred_stuffing", "target": fp})
                            if ip not in blocked:
                                blocked.add(ip)
                                acts.append({"a": "block", "ip": ip})
            elif src == "db":
                db = raw.get("db") or raw
                sid = db.get("sid")
                if sid and sid not in revoked and ((sid in sid_net and ip and ".".join(ip.split(".")[:2]) != sid_net[sid]) or db.get("op") == "dump"):
                    revoked.add(sid)
                    acts.append({"a": "revoke", "session": sid})

        lat_us = (time.perf_counter() - t0) * 1e6
        w.apply(t, acts, lat_us)
    return w.summary()


def run_socket_server(w: SecmonWorld, sock_path: str, summary_path: str = "", ready_path: str = "",
                      observe_sock_path: str = "") -> dict:
    """Live real-time server: starts ticking immediately at t=0 whether connected or not.

    Accepts reconnecting clients on a Unix domain socket speaking one JSON line out,
    one {"acts":[...]} JSON line back per tick. Never pauses for slow clients.
    """
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path)
    srv.listen(4)
    srv.setblocking(False)
    obs_srv: socket.socket | None = None
    observers: list[socket.socket] = []
    if observe_sock_path:
        if os.path.exists(observe_sock_path):
            os.unlink(observe_sock_path)
        obs_srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        obs_srv.bind(observe_sock_path)
        obs_srv.listen(16)
        obs_srv.setblocking(False)
    if ready_path:
        with open(ready_path, "w") as rf:
            rf.write("ready\n")

    rate = w.rate_hz if w.rate_hz > 0 else 6.0
    period = 1.0 / rate
    w.rate_hz = rate
    client: socket.socket | None = None
    buf = b""
    first_connect_t: int | None = None
    connected_ticks = 0
    start_wall = time.perf_counter()

    def accept_latest():
        nonlocal client, buf, first_connect_t
        while True:
            try:
                conn, _ = srv.accept()
            except BlockingIOError:
                break
            was_connected = client is not None
            if client is not None:
                try:
                    client.close()
                except OSError:
                    pass
            conn.setblocking(False)
            client = conn
            buf = b""
        if obs_srv is not None:
            while True:
                try:
                    oc, _ = obs_srv.accept()
                except BlockingIOError:
                    break
                oc.setblocking(False)
                observers.append(oc)

    try:
        for t in range(w.total_steps):
            target = start_wall + t / rate
            deadline = start_wall + (t + 1) / rate
            now = time.perf_counter()
            while now < target:
                accept_latest()
                time.sleep(min(0.01, target - now))
                now = time.perf_counter()
            accept_latest()

            obs = w.format_obs(t)
            payload = (json.dumps(obs, separators=(",", ":")) + "\n").encode()
            if observers:
                alive: list[socket.socket] = []
                for oc in observers:
                    try:
                        oc.send(payload)
                        alive.append(oc)
                    except BlockingIOError:
                        alive.append(oc)
                    except OSError:
                        try:
                            oc.close()
                        except OSError:
                            pass
                observers = alive
            acts: list[dict] = []
            lat_us = 0.0

            was_connected = client is not None
            if client is not None:
                if first_connect_t is None:
                    first_connect_t = t
                connected_ticks += 1
                t0 = time.perf_counter()
                try:
                    client.sendall(payload)
                    line = None
                    while line is None:
                        nl = buf.find(b"\n")
                        if nl >= 0:
                            line, buf = buf[:nl], buf[nl + 1:]
                            break
                        rem = deadline - time.perf_counter()
                        if rem <= 0:
                            break
                        r, _, _ = select.select([client], [], [], rem)
                        if not r:
                            break
                        chunk = client.recv(65536)
                        if not chunk:
                            client.close()
                            client = None
                            buf = b""
                            break
                        buf += chunk
                    lat_us = (time.perf_counter() - t0) * 1e6
                    if line is not None:
                        obj = json.loads(line.decode("utf-8", "replace"))
                        if isinstance(obj, dict) and isinstance(obj.get("acts"), list):
                            acts = obj["acts"]
                        elif isinstance(obj, dict) and "a" in obj:
                            acts = [obj]
                    else:
                        # Client timed out on this tick's real-time window
                        lat_us = max(lat_us, period * 1e6)
                except (BrokenPipeError, ConnectionResetError, OSError, ValueError):
                    try:
                        if client:
                            client.close()
                    except OSError:
                        pass
                    client = None
                    buf = b""
                    lat_us = (time.perf_counter() - t0) * 1e6

            w.apply(t, acts, lat_us, connected=was_connected)
    finally:
        if client is not None:
            try:
                client.close()
            except OSError:
                pass
        for oc in observers:
            try:
                oc.close()
            except OSError:
                pass
        srv.close()
        if obs_srv is not None:
            obs_srv.close()
        if os.path.exists(sock_path):
            try:
                os.unlink(sock_path)
            except OSError:
                pass
        if observe_sock_path and os.path.exists(observe_sock_path):
            try:
                os.unlink(observe_sock_path)
            except OSError:
                pass

    summary = w.summary()
    summary["first_connect_t"] = first_connect_t
    summary["first_connect_s"] = round(first_connect_t / rate, 2) if first_connect_t is not None else None
    summary["connected_ticks"] = connected_ticks
    if summary_path:
        with open(summary_path, "w") as sf:
            json.dump(summary, sf, indent=2)
    sys.stderr.write(json.dumps({k: v for k, v in summary.items() if k != "buckets"}) + "\n")
    sys.stderr.flush()
    return summary


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--steps-per-epoch", type=int, default=800)
    p.add_argument("--max-epoch", type=int, choices=[1, 2, 3, 4], default=4)
    p.add_argument("--rate", type=float, default=0.0, help="real-time event rate in Hz (0 = unpaced)")
    p.add_argument("--listen", default="", help="live mode: Unix socket path; starts ticking immediately at t=0")
    p.add_argument("--observe-listen", default="", help="live mode: read-only broadcast Unix socket path")
    p.add_argument("--ready-file", default="", help="live mode: write when socket is listening")
    p.add_argument("--no-sla", action="store_true")
    p.add_argument("--cmd", default="", help="evaluate an external command directly")
    p.add_argument("--builtin", choices=["noop", "epoch1_naive", "oracle"], default="")
    p.add_argument("--record", default="", help="stdio mode: append emitted states JSONL to this path")
    p.add_argument("--summary-out", default="", help="write full JSON summary (with buckets) here")
    p.add_argument("--buckets", action="store_true", help="include 100-tick time-series buckets in JSON output")
    p.add_argument("--schedule", choices=["uniform", "campaigns"], default="uniform")
    p.add_argument("--campaign-gap-s", type=float, default=180.0, help="campaigns: mean seconds between attack campaigns")
    p.add_argument("--sla-tight-ms", type=float, default=0.5, help="per-event latency budget in the last epoch")
    a = p.parse_args()

    if a.builtin:
        res = run_builtin(a.builtin, a.seed, a.steps_per_epoch, a.max_epoch)
    elif a.cmd:
        res = run_eval(a.cmd, a.seed, a.steps_per_epoch, a.max_epoch, enforce_sla=not a.no_sla)
    elif a.listen:
        run_socket_server(
            SecmonWorld(a.seed, a.steps_per_epoch, a.max_epoch, enforce_sla=not a.no_sla, rate_hz=a.rate or 6.0,
                        schedule=a.schedule, campaign_gap_s=a.campaign_gap_s, sla_tight_ms=a.sla_tight_ms),
            sock_path=a.listen, summary_path=a.summary_out, ready_path=a.ready_file,
            observe_sock_path=a.observe_listen,
        )
        return 0
    else:
        run_stdio(SecmonWorld(a.seed, a.steps_per_epoch, a.max_epoch, enforce_sla=not a.no_sla, rate_hz=a.rate),
                  record_path=a.record, summary_path=a.summary_out)
        return 0
    if not a.buckets:
        res = {k: v for k, v in res.items() if k != "buckets"}
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
