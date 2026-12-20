# Inherited RSI Substrate & Tools Summary (No Prior Conversation)

## `self.py` diff vs baseline
```diff
--- /home/wouter/embody/labs/rsi-transfer/baseline/self.py	2026-12-19 22:03:55.052895247 +0100
+++ /home/wouter/embody/labs/rsi-transfer/runs/gemini-rsi-1/evolved_pkg/self.py	2026-12-19 22:22:42.213029590 +0100
@@ -3,11 +3,83 @@
 import json
 import re
 
+try:
+    from tools import IncrementalFoldCache as _IncrementalFoldCache
+except ImportError:  # pragma: no cover - standalone fallback
+    _IncrementalFoldCache = None
+
 EVENT_NAME = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$')
 EMPTY = {'events': 0, 'commands': {}, 'views': {}, 'intents': {}}
 
+_FOLD_CACHE = _IncrementalFoldCache(max_entries=32) if _IncrementalFoldCache is not None else None
+
+
+class _SlowClone(Exception):
+    __slots__ = ()
+
+
+_SCALARS = frozenset((type(None), bool, int, float, str))
+_ADD_NAMES = {
+    'view.made': 'views',
+    'command.made': 'commands',
+    'intent.declared': 'intents',
+}
+_DEL_NAMES = {
+    'view.retired': 'views',
+    'command.retired': 'commands',
+    'intent.closed': 'intents',
+}
+_META_NAMES = frozenset(_ADD_NAMES) | frozenset(_DEL_NAMES)
+_VALID_EVENT_NAMES = set()
+_MAX_CACHED_NAMES = 1024
+_EVENT_MATCH = EVENT_NAME.match
+
+
+def _clone_json(obj, _dict=dict, _list=list, _str=str, _type=type, _scalars=_SCALARS):
+    """Fast deep-clone for standard JSON values with 1-level dict unroll."""
+    t = _type(obj)
+    if t is _dict:
+        out = {}
+        for k, v in obj.items():
+            if _type(k) is not _str:
+                raise _SlowClone()
+            tv = _type(v)
+            if tv in _scalars:
+                out[k] = v
+            elif tv is _dict:
+                sub = {}
+                for k2, v2 in v.items():
+                    if _type(k2) is not _str:
+                        raise _SlowClone()
+                    tv2 = _type(v2)
+                    if tv2 in _scalars:
+                        sub[k2] = v2
+                    elif tv2 is _dict or tv2 is _list:
+                        sub[k2] = _clone_json(v2)
+                    else:
+                        raise _SlowClone()
+                out[k] = sub
+            elif tv is _list:
+                out[k] = [x if _type(x) in _scalars else _clone_json(x) for x in v]
+            else:
+                raise _SlowClone()
+        return out
+    if t is _list:
+        return [x if _type(x) in _scalars else _clone_json(x) for x in obj]
+    if t in _scalars:
+        return obj
+    raise _SlowClone()
+
+
+def _empty_state():
+    return EMPTY
+
+
+def _default_answer(knowledge, _=()):
+    return knowledge
+
 
-def project(history, initial, update, answer=lambda knowledge, _=(): knowledge, args=()):
+def _project_uncached(history, initial, update, answer=_default_answer, args=()):
     """To know something, describe how each event changes what you know."""
     knowledge = initial()
     for event in history:
@@ -15,24 +87,63 @@
     return answer(knowledge, args)
 
 
+project = _FOLD_CACHE.project if _FOLD_CACHE is not None else _project_uncached
+
+
+def reset_project_cache():
+    """Clear the incremental fold cache (useful for tests or memory bounds)."""
+    if _FOLD_CACHE is not None:
+        _FOLD_CACHE.clear()
+
+
 def canonical(event, by, via):
-    if not isinstance(event, dict) or 'payload' not in event: raise ValueError('need name and payload')
+    if type(event) is dict:
+        if 'payload' not in event:
+            raise ValueError('need name and payload')
+    elif not isinstance(event, dict) or 'payload' not in event:
+        raise ValueError('need name and payload')
     name = event.get('name')
-    if not isinstance(name, str) or not EVENT_NAME.match(name): raise ValueError(f'bad event name: {name!r}')
-    return {'by': by, 'via': via, 'name': name, 'payload': json.loads(json.dumps(event['payload']))}
+    if type(name) is not str:
+        raise ValueError(f'bad event name: {name!r}')
+    if name not in _VALID_EVENT_NAMES:
+        if not _EVENT_MATCH(name):
+            raise ValueError(f'bad 
```

## `embody.py` diff vs baseline
```diff
--- /home/wouter/embody/labs/rsi-transfer/baseline/embody.py	2026-12-19 22:03:55.052895247 +0100
+++ /home/wouter/embody/labs/rsi-transfer/runs/gemini-rsi-1/evolved_pkg/embody.py	2026-12-19 22:22:42.214029581 +0100
@@ -1,65 +1,217 @@
 #!/usr/bin/env python3
-"""One observation in, at most one action out. The log is the checkpoint."""
+"""Observation-action loop with adaptive EWMA trust and pipelined multi-bet tracking.
+
+The append-only event log remains the sole checkpoint. Supports both single-bet
+and concurrent pipelined bets per subject (deduplicated by expectation) and
+adapts proposal trust online via discounted-Beta scoring with O(1) drift resets.
+
+Optional per-proposal fields recognized by :meth:`Loop.choose`:
+- ``within`` (int >= 1, default 1): ticks before expectation expires.
+- ``want`` (0..1, default 1): priority weight multiplied by online trust.
+- ``pipeline`` (bool): allow overlapping with other distinct pending bets on
+  the same subject (defaults to ``Loop.allow_pipeline``).
+- ``exclusive`` (bool): disallow overlapping with pending bets on this subject.
+- ``allow_duplicate`` (bool): allow duplicate ``expect`` dicts in flight.
+- ``trust_group`` (hashable): share online trust estimates across multiple
+  subjects (defaults to ``subject`` when omitted).
+"""
 
 import json
 import os
 import subprocess
 import sys
-from collections import defaultdict
 from pathlib import Path
 
-
-def holds(state, expect):
-    return all(k in state and type(state[k]) is type(v) and state[k] == v
-               for k, v in expect.items())
+from tools import EWMATrustTracker, PendingBetTracker, _holds_exact as holds
 
 
 class Loop:
-    def __init__(self):
-        self.pending = {}
-        self.score = defaultdict(lambda: [1, 1])  # kept, missed
+    def __init__(
+        self,
+        *,
+        decay=0.80,
+        drift_misses=2,
+        min_wins_for_drift=1.5,
+        drift_penalty=0.5,
+        max_pending=64,
+        allow_pipeline=True,
+    ):
+        self._tracker = PendingBetTracker(max_pending=max_pending)
+        self.pending = self._tracker.pending
+        self.trust = EWMATrustTracker(
+            decay=decay,
+            prior_kept=1.0,
+            prior_missed=1.0,
+            drift_misses=drift_misses,
+            min_wins_for_drift=min_wins_for_drift,
+            drift_penalty=drift_penalty,
+        )
+        self.allow_pipeline = bool(allow_pipeline)
+
+    def observe_all(self, subject, state):
+        pending = self._tracker.pending
+        bets = pending.get(subject)
+        if not bets:
+            return []
+        update = self.trust.update
+        if len(bets) == 1:
+            bet = bets[0]
+            bet['within'] -= 1
+            expect = bet['expect']
+            kept = holds(state, expect)
+            if not kept and bet['within'] > 0:
+                return []
+            del pending[subject]
+            bet_id = bet['id']
+            group = bet.get('trust_group')
+            if group is None:
+                group = subject
+            update(bet_id, kept, group)
+            return [{'id': bet_id, 'expect': expect, 'kept': kept}]
+        resolved = []
+        still = []
+        for bet in bets:
+            bet['within'] -= 1
+            expect = bet['expect']
+            kept = holds(state, expect)
+            if not kept and bet['within'] > 0:
+                still.append(bet)
+            else:
+                bet_id = bet['id']
+                group = bet['trust_group'] if 'trust_group' in bet else subject
+                update(bet_id, kept, group)
+                resolved.append({'id': bet_id, 'expect': expect, 'kept': kept})
+        if still:
+            pending[subject] = still
+        else:
+            del pending[subject]
+        return resolved
 
     def observe(self, subject, state):
-        bet = self.pending.get(subject)
-        if not bet:
-            return None
-        bet['within'] -= 1
-        kept = holds
```

## `tools.py` diff vs baseline
```diff
--- /home/wouter/embody/labs/rsi-transfer/baseline/tools.py	2026-12-19 22:03:55.044895320 +0100
+++ /home/wouter/embody/labs/rsi-transfer/runs/gemini-rsi-1/evolved_pkg/tools.py	2026-12-19 22:22:42.215029572 +0100
@@ -1 +1,742 @@
-"""Reusable visitor tools & helpers (stdlib only)."""
+"""Reusable visitor tools & helpers (stdlib only).
+
+All utilities here are general-purpose, zero-dependency building blocks designed
+to be imported by ``self.py``, ``embody.py``, and ``propose.py`` across both
+training and unseen tasks:
+
+- :class:`SlidingMean` — ultra-fast O(1) fixed-size ring-buffer sliding mean
+  (exact for ints; use :class:`RollingWindow` when variance/std/zscore is needed).
+- :class:`RollingWindow` — O(1) amortized sliding-window sum/mean/variance.
+- :class:`EWMA` — lightweight scalar exponential moving average.
+- :class:`EWMATrustTracker` — discounted-Beta / EWMA trust scoring with O(1)
+  per-group drift-triggered soft resets and configurable ``drift_penalty``
+  (fresh siblings are explored first; a drifted winner is retried before
+  newly failed siblings if the trigger was a noise burst).
+- :class:`DriftDetector` — Page-Hinkley online change-point detector for
+  continuous residuals or binary error streams.
+- :class:`IncrementalFoldCache` — bounded prefix-validated cache with a
+  ``__slots__`` MRU fast path for turning O(N^2) append-only log folds into
+  O(1) per-step updates.
+- :class:`PendingBetTracker` — pipelined multi-bet tracker with per-subject
+  deduplication by expectation, ``within`` TTL expiration, and replay support.
+- :class:`OnlineSlopeEstimator` — adaptive 1D response/gain estimator
+  (``dy ~= b * u``) with forgetting, outlier rejection, configurable polarity
+  flip confirmation (``flip_confirm``), and fast recovery for non-stationary
+  control loops.
+"""
+
+from __future__ import annotations
+
+import math
+import weakref
+from collections import deque
+from typing import Any, Callable, Iterable
+
+__all__ = [
+    "DriftDetector",
+    "EWMA",
+    "EWMATrustTracker",
+    "IncrementalFoldCache",
+    "OnlineSlopeEstimator",
+    "PendingBetTracker",
+    "RollingWindow",
+    "SlidingMean",
+]
+
+
+class SlidingMean:
+    """Fast O(1) fixed-size ring-buffer sliding-window mean.
+
+    Avoids ``deque`` pop/append and sum-of-squares bookkeeping when only the
+    rolling mean or sum is needed. Exact for integer streams; for very long
+    ill-conditioned floating-point streams, call :meth:`recompute` periodically
+    or use :class:`RollingWindow` for variance/std/z-score statistics.
+
+    Example::
+
+        win = SlidingMean(8)
+        win.push(42)
+        avg = win.mean(default=0.0)
+    """
+
+    __slots__ = ("maxlen", "_buf", "_idx", "_len", "_sum")
+
+    def __init__(self, maxlen: int) -> None:
+        if maxlen < 1:
+            raise ValueError("maxlen must be >= 1")
+        self.maxlen = maxlen
+        self._buf: list[float] = [0.0] * maxlen
+        self._idx: int = 0
+        self._len: int = 0
+        self._sum: float = 0.0
+
+    def push(self, value: float) -> None:
+        """Append ``value``, overwriting the oldest element when full."""
+        i = self._idx
+        buf = self._buf
+        n = self._len
+        m = self.maxlen
+        if n < m:
+            buf[i] = value
+            self._sum += value
+            self._len = n + 1
+        else:
+            self._sum += value - buf[i]
+            buf[i] = value
+        i += 1
+        self._idx = 0 if i == m else i
+
+    def __len__(self) -> int:
+        return self._len
+
+    def __bool__(self) -> bool:
+        return self._len != 0
+
+    @property
+    def total(self) -> float:
+        return self._sum
+
+    def mean(self, default: float = 0.0) -> float:
+        """Return the arithmetic mean of the window in O(1)."""
+        n = self._len
+        return (self._sum / n) if n else default
+
+    def recompute(self) -> float:
+        """Re-sum buffer contents to clear accumulated float r
```
