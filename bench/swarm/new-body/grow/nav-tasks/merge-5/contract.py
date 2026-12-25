"""What a skill promises, phase by phase, and who checks it.

A skill may carry PHASES, data near the top of its file:

    PHASES = {"grip": {"expect": {"gripped": True}, "until": {"jaws_shut": True}, "void": {"down": True}, "within": 1500, "hold": 25}, ...}

expect  facts that show the phase worked          until   facts that end it: what is expected must be true by then
void    facts that make it not count              within  ticks it may take            hold  ticks in a row that expect must be true (1)
soft    True: a miss is written down, the try goes on

and three things on the skill itself: `phase`, the name of the phase it is in; `facts()`, flat JSON compared with ==, as the kernel does;
`numbers()`, what it measured, for the log line of a miss. A phase that is left before its expectation held is a miss too.
"""
from embody import Loop, holds


class Watch:
    def __init__(self, phases):
        self.phases, self.kernel, self.phase, self.run = phases or {}, Loop(), None, 0

    def tick(self, phase, facts):
        """-> None, or {"phase", "kept", "why", "soft"} once for each phase that settled."""
        out = None
        if phase != self.phase:
            if "it" in self.kernel.pending:                                  # moved on before it was shown to work
                out = self._told(False, "left early")
            self.phase, self.run = phase, 0
            c = self.phases.get(phase)
            if c:
                self.kernel.pending["it"] = {"id": phase, "expect": {"_held": True}, "within": c.get("within", 5000), **{k: c[k] for k in ("until", "void") if k in c}}
        if "it" not in self.kernel.pending:
            return out
        c = self.phases[phase]
        self.run = self.run + 1 if holds(facts, c["expect"]) else 0
        r = self.kernel.observe("it", {**facts, "_held": self.run >= c.get("hold", 1)})
        return self._told(r["kept"], "" if r["kept"] else "until came first" if holds(facts, c.get("until") or {"_": 0}) else "time") if r else out

    def _told(self, kept, why):
        self.kernel.pending.pop("it", None)
        return {"phase": self.phase, "kept": kept, "why": why, "soft": bool(self.phases[self.phase].get("soft"))}
