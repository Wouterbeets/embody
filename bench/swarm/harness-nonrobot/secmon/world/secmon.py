#!/usr/bin/env python3
"""Thin adapter: `hh run` cannot pass argv to a world, so options arrive as env vars.
The world itself (secmon_core.py) is a byte-for-byte copy of bench/secmon/world.py."""
import json, os, sys
import secmon_core as core

E = os.environ.get
w = core.SecmonWorld(int(E("SM_SEED", "1")), int(E("SM_STEPS", "800")), 4, enforce_sla=True, rate_hz=float(E("SM_RATE", "0")),
                     schedule=E("SM_SCHEDULE", "uniform"), campaign_gap_s=float(E("SM_GAP", "180")), sla_tight_ms=float(E("SM_SLA", "0.5")))
core.run_stdio(w)
# referee-side telemetry for the bench report only; stderr is never shown to the reflex or mind
sys.stderr.write("SM_LAT " + json.dumps([round(x) for x in w.latencies_us]) + "\n")
sys.stderr.write("SM_BREACH " + json.dumps([[a.kind, a.epoch, a.start_t, a.neutralized] for a in w.all_attacks]) + "\n")
sys.stderr.flush()
