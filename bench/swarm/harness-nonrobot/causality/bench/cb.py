FORMATS = ("A", "B", "C")


class Breaker:
    def __init__(self, alpha=0.3, theta=0.3, cooldown=40, backoff=2.0, max_cooldown=400,
                 canaries=1, canary_timeout=8, min_samples=3, prior=0.02):
        self.alpha, self.theta, self.base = alpha, theta, cooldown
        self.backoff, self.max_cooldown = backoff, max_cooldown
        self.canaries, self.canary_timeout = canaries, canary_timeout
        self.min_samples, self.prior = min_samples, prior
        self.f = {f: self._fresh() for f in FORMATS}
        self.trips = 0

    def _fresh(self):
        return {"state": "closed", "ewma": self.prior, "n": 0, "cool": self.base,
                "until": 0, "probe": None, "probe_t": 0, "passed": 0}

    def _trip(self, s, t):
        s["state"], s["until"], s["probe"], s["passed"] = "open", t + s["cool"], None, 0
        self.trips += 1

    def observe(self, obs):
        t = obs["tick"]
        for r in obs.get("receipts") or []:
            if r.get("impl") != "fast":
                continue
            s = self.f[r["format"]]
            fail = 0.0 if r["ok"] else 1.0
            if s["state"] == "closed":
                s["ewma"] = (1 - self.alpha) * s["ewma"] + self.alpha * fail
                s["n"] += 1
                if s["n"] >= self.min_samples and s["ewma"] > self.theta:
                    self._trip(s, t)
            elif s["state"] == "half" and r["job"] == s["probe"]:
                s["probe"] = None
                if r["ok"]:
                    s["passed"] += 1
                    if s["passed"] >= self.canaries:
                        s.update(state="closed", ewma=self.prior, n=self.min_samples, cool=self.base, passed=0)
                else:
                    s["cool"] = min(s["cool"] * self.backoff, self.max_cooldown)
                    self._trip(s, t)
        for s in self.f.values():
            if s["state"] == "open" and t >= s["until"]:
                s.update(state="half", probe=None, passed=0)
            elif s["state"] == "half" and s["probe"] is not None and t - s["probe_t"] > self.canary_timeout:
                s["probe"] = None

    def route(self, fmt, job, t):
        s = self.f[fmt]
        if s["state"] == "closed":
            return "fast"
        if s["state"] == "half" and s["probe"] is None:
            s["probe"], s["probe_t"] = job, t
            return "fast"
        return "safe"
