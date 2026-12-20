"""Reusable visitor tools & helpers (stdlib only).

All utilities here are general-purpose, zero-dependency building blocks designed
to be imported by ``self.py``, ``embody.py``, and ``propose.py`` across both
training and unseen tasks:

- :class:`SlidingMean` — ultra-fast O(1) fixed-size ring-buffer sliding mean
  (exact for ints; use :class:`RollingWindow` when variance/std/zscore is needed).
- :class:`RollingWindow` — O(1) amortized sliding-window sum/mean/variance.
- :class:`EWMA` — lightweight scalar exponential moving average.
- :class:`EWMATrustTracker` — discounted-Beta / EWMA trust scoring with O(1)
  per-group drift-triggered soft resets and configurable ``drift_penalty``
  (fresh siblings are explored first; a drifted winner is retried before
  newly failed siblings if the trigger was a noise burst).
- :class:`DriftDetector` — Page-Hinkley online change-point detector for
  continuous residuals or binary error streams.
- :class:`IncrementalFoldCache` — bounded prefix-validated cache with a
  ``__slots__`` MRU fast path for turning O(N^2) append-only log folds into
  O(1) per-step updates.
- :class:`PendingBetTracker` — pipelined multi-bet tracker with per-subject
  deduplication by expectation, ``within`` TTL expiration, and replay support.
- :class:`OnlineSlopeEstimator` — adaptive 1D response/gain estimator
  (``dy ~= b * u``) with forgetting, outlier rejection, configurable polarity
  flip confirmation (``flip_confirm``), and fast recovery for non-stationary
  control loops.
"""

from __future__ import annotations

import math
import weakref
from collections import deque
from typing import Any, Callable, Iterable

__all__ = [
    "DriftDetector",
    "EWMA",
    "EWMATrustTracker",
    "IncrementalFoldCache",
    "OnlineSlopeEstimator",
    "PendingBetTracker",
    "RollingWindow",
    "SlidingMean",
]


class SlidingMean:
    """Fast O(1) fixed-size ring-buffer sliding-window mean.

    Avoids ``deque`` pop/append and sum-of-squares bookkeeping when only the
    rolling mean or sum is needed. Exact for integer streams; for very long
    ill-conditioned floating-point streams, call :meth:`recompute` periodically
    or use :class:`RollingWindow` for variance/std/z-score statistics.

    Example::

        win = SlidingMean(8)
        win.push(42)
        avg = win.mean(default=0.0)
    """

    __slots__ = ("maxlen", "_buf", "_idx", "_len", "_sum")

    def __init__(self, maxlen: int) -> None:
        if maxlen < 1:
            raise ValueError("maxlen must be >= 1")
        self.maxlen = maxlen
        self._buf: list[float] = [0.0] * maxlen
        self._idx: int = 0
        self._len: int = 0
        self._sum: float = 0.0

    def push(self, value: float) -> None:
        """Append ``value``, overwriting the oldest element when full."""
        i = self._idx
        buf = self._buf
        n = self._len
        m = self.maxlen
        if n < m:
            buf[i] = value
            self._sum += value
            self._len = n + 1
        else:
            self._sum += value - buf[i]
            buf[i] = value
        i += 1
        self._idx = 0 if i == m else i

    def __len__(self) -> int:
        return self._len

    def __bool__(self) -> bool:
        return self._len != 0

    @property
    def total(self) -> float:
        return self._sum

    def mean(self, default: float = 0.0) -> float:
        """Return the arithmetic mean of the window in O(1)."""
        n = self._len
        return (self._sum / n) if n else default

    def recompute(self) -> float:
        """Re-sum buffer contents to clear accumulated float rounding drift."""
        n = self._len
        if n == self.maxlen:
            self._sum = sum(self._buf)
        else:
            self._sum = sum(self._buf[:n])
        return (self._sum / n) if n else 0.0


class RollingWindow:
    """O(1) amortized sliding-window statistics tracker.

    Set ``track_variance=False`` to skip sum-of-squares updates when only
    :meth:`mean` / :attr:`total` are needed (or use :class:`SlidingMean` for
    lowest overhead).

    Example::

        win = RollingWindow(8)
        win.push(42)
        avg = win.mean(default=0.0)
    """

    __slots__ = ("maxlen", "_buf", "_sum", "_sum_sq", "_track_variance")

    def __init__(self, maxlen: int, *, track_variance: bool = True) -> None:
        if maxlen < 1:
            raise ValueError("maxlen must be >= 1")
        self.maxlen = maxlen
        self._buf: deque[float] = deque()
        self._sum: float = 0.0
        self._sum_sq: float = 0.0
        self._track_variance: bool = bool(track_variance)

    def push(self, value: float) -> None:
        """Append ``value``, evicting the oldest element if full."""
        buf = self._buf
        if self._track_variance:
            if len(buf) == self.maxlen:
                old = buf.popleft()
                self._sum -= old
                self._sum_sq -= old * old
            buf.append(value)
            self._sum += value
            self._sum_sq += value * value
        else:
            if len(buf) == self.maxlen:
                self._sum += value - buf.popleft()
            else:
                self._sum += value
            buf.append(value)

    def __len__(self) -> int:
        return len(self._buf)

    def __bool__(self) -> bool:
        return bool(self._buf)

    @property
    def total(self) -> float:
        return self._sum

    def mean(self, default: float = 0.0) -> float:
        """Return the arithmetic mean of the window in O(1)."""
        n = len(self._buf)
        return (self._sum / n) if n else default

    def variance(self, default: float = 0.0) -> float:
        """Return the population variance of the window in O(1)."""
        n = len(self._buf)
        if not n:
            return default
        m = self._sum / n
        v = (self._sum_sq / n) - m * m
        return v if v > 0.0 else 0.0

    def std(self, default: float = 0.0) -> float:
        return math.sqrt(self.variance(default=default))

    def zscore(self, value: float, eps: float = 1e-6) -> float:
        if not self._buf:
            return 0.0
        m = self.mean()
        s = self.std()
        return (value - m) / max(s, eps)


class EWMA:
    """Scalar exponential moving average with configurable smoothing factor."""

    __slots__ = ("alpha", "value", "initialized")

    def __init__(self, alpha: float = 0.2, initial: float | None = None) -> None:
        if not (0.0 < alpha <= 1.0):
            raise ValueError("alpha must be in (0, 1]")
        self.alpha = alpha
        self.value = 0.0 if initial is None else float(initial)
        self.initialized = initial is not None

    def update(self, sample: float) -> float:
        x = float(sample)
        if not self.initialized:
            self.value = x
            self.initialized = True
        else:
            a = self.alpha
            self.value = a * x + (1.0 - a) * self.value
        return self.value

    def reset(self, initial: float | None = None) -> None:
        self.value = 0.0 if initial is None else float(initial)
        self.initialized = initial is not None


class EWMATrustTracker:
    """Discounted-Beta / EWMA trust scorer with O(1) per-group drift reset.

    Each ``(group, key)`` maintains exponentially decayed pseudo-counts
    ``(alpha, beta)`` anchored to ``(prior_kept, prior_missed)``::

        alpha = prior_kept   + decay * (alpha - prior_kept)   + (1 if kept else 0)
        beta  = prior_missed + decay * (beta  - prior_missed) + (0 if kept else 1)
        trust = alpha / (alpha + beta)

    When a previously trusted key suffers ``drift_misses`` consecutive misses,
    its group's entry map is replaced in O(1), returning all sibling keys to
    the neutral prior ``prior_kept / (prior_kept + prior_missed)`` so stale
    losers can be re-explored immediately after a regime shift. The just-missed
    key is placed at ``(prior_kept, prior_missed + drift_penalty)``:

    - With default ``drift_penalty=0.5`` (and unit priors), fresh siblings
      (``0.500``) are tried first, the drifted key (``0.400``) sits second, and
      freshly failed siblings (``0.333``) sit third — so if the drift trigger
      was a rare noise burst and every sibling fails, the previous winner is
      retried first instead of churning through failed siblings.
    """

    def __init__(
        self,
        decay: float = 0.80,
        prior_kept: float = 1.0,
        prior_missed: float = 1.0,
        drift_misses: int = 2,
        min_wins_for_drift: float = 1.5,
        drift_penalty: float = 0.5,
    ) -> None:
        if not (0.0 < decay <= 1.0):
            raise ValueError("decay must be in (0, 1]")
        if prior_kept <= 0.0 or prior_missed <= 0.0:
            raise ValueError("priors must be > 0")
        if drift_penalty < 0.0:
            raise ValueError("drift_penalty must be >= 0")
        self.decay = decay
        self.prior_kept = prior_kept
        self.prior_missed = prior_missed
        self.drift_misses = max(1, int(drift_misses))
        self.min_wins_for_drift = float(min_wins_for_drift)
        self.drift_penalty = float(drift_penalty)
        self._prior_trust = prior_kept / (prior_kept + prior_missed)
        self._drift_trust = prior_kept / (prior_kept + prior_missed + self.drift_penalty)
        self.drift_count = 0
        # Maps group -> dict[key, [alpha, beta, miss_streak, trusted_flag, cached_trust]]
        self._groups: dict[Any, dict[Any, list[Any]]] = {}

    def trust(self, key: Any, group: Any = "") -> float:
        """Return current trust estimate in (0, 1) without mutating state."""
        gmap = self._groups.get(group)
        if gmap is None:
            return self._prior_trust
        ent = gmap.get(key)
        if ent is None:
            return self._prior_trust
        return ent[4]

    def update(self, key: Any, kept: bool, group: Any = "") -> tuple[float, bool]:
        """Record an outcome for ``key`` in ``group``. Returns ``(trust, drifted)``."""
        gmap = self._groups.get(group)
        if gmap is None:
            gmap = {}
            self._groups[group] = gmap
            ent = None
        else:
            ent = gmap.get(key)

        pk = self.prior_kept
        pm = self.prior_missed
        d = self.decay
        if ent is None:
            if kept:
                a = pk + 1.0
                b = pm
                tval = a / (a + b)
                gmap[key] = [a, b, 0, (a - pk) >= self.min_wins_for_drift, tval]
            else:
                a = pk
                b = pm + 1.0
                tval = a / (a + b)
                gmap[key] = [a, b, 1, False, tval]
            return tval, False

        a, b, miss_streak, trusted, _tval = ent
        if kept:
            a = pk + d * (a - pk) + 1.0
            b = pm + d * (b - pm)
            miss_streak = 0
            if not trusted and (a - pk) >= self.min_wins_for_drift:
                trusted = True
        else:
            a = pk + d * (a - pk)
            b = pm + d * (b - pm) + 1.0
            miss_streak += 1
            if trusted and miss_streak >= self.drift_misses:
                dt = self._drift_trust
                self._groups[group] = {key: [pk, pm + self.drift_penalty, 0, False, dt]}
                self.drift_count += 1
                return dt, True

        tval = a / (a + b)
        ent[0] = a
        ent[1] = b
        ent[2] = miss_streak
        ent[3] = trusted
        ent[4] = tval
        return tval, False

    def reset_group(self, group: Any = "", exclude: Any | None = None) -> None:
        """Soft-reset all keys in ``group`` to prior in O(1)."""
        if exclude is not None:
            self._groups[group] = {
                exclude: [self.prior_kept, self.prior_missed + self.drift_penalty, 0, False, self._drift_trust]
            }
        else:
            self._groups[group] = {}

    def best(self, keys: Iterable[Any], group: Any = "") -> Any | None:
        """Return the key with highest current trust (first key breaks ties)."""
        gmap = self._groups.get(group)
        if gmap is None:
            for k in keys:
                return k
            return None
        prior_t = self._prior_trust
        best_key = None
        best_val = -1.0
        gget = gmap.get
        for k in keys:
            ent = gget(k)
            v = ent[4] if ent is not None else prior_t
            if v > best_val:
                best_val = v
                best_key = k
        return best_key


class DriftDetector:
    """Two-sided Page-Hinkley change-point detector for streaming signals.

    Signals ``True`` from :meth:`update` when cumulative deviation from the
    running mean exceeds ``threshold``, then automatically resets so subsequent
    regime shifts can be detected.
    """

    __slots__ = ("delta", "threshold", "min_samples", "_n", "_mean", "_pos_sum", "_neg_sum", "_pos_min", "_neg_min")

    def __init__(self, delta: float = 0.02, threshold: float = 1.5, min_samples: int = 5) -> None:
        self.delta = float(delta)
        self.threshold = float(threshold)
        self.min_samples = max(1, int(min_samples))
        self.reset()

    def reset(self) -> None:
        self._n = 0
        self._mean = 0.0
        self._pos_sum = 0.0
        self._neg_sum = 0.0
        self._pos_min = 0.0
        self._neg_min = 0.0

    def update(self, value: float) -> bool:
        x = float(value)
        self._n += 1
        self._mean += (x - self._mean) / self._n
        diff = x - self._mean
        self._pos_sum += diff - self.delta
        self._neg_sum += -diff - self.delta
        if self._pos_sum < self._pos_min:
            self._pos_min = self._pos_sum
        if self._neg_sum < self._neg_min:
            self._neg_min = self._neg_sum
        if self._n >= self.min_samples:
            if (self._pos_sum - self._pos_min) > self.threshold or (
                self._neg_sum - self._neg_min
            ) > self.threshold:
                self.reset()
                return True
        return False


def _default_fold_answer(knowledge: Any, _args: tuple[Any, ...] = ()) -> Any:
    return knowledge


class IncrementalFoldCache:
    """Bounded prefix-validated cache for append-only history folds.

    Stores the accumulated ``knowledge`` alongside length and endpoint/midpoint
    object identities so subsequent calls only process newly appended events in
    O(1) amortized time per event. Uses ``__slots__`` and a single-slot MRU
    fast path with a dedicated single-event append path (refreshing the midpoint
    anchor only when ``len >> 1`` advances). Skips caching objects that do not
    support weak references so garbage-collected address reuse can never return
    stale state. Falls back to a clean full fold if the history is
    non-indexable, truncated, replaced, or if ``update`` raises.
    """

    __slots__ = (
        "max_entries",
        "_strong_keys",
        "_order",
        "_last_h",
        "_last_u",
        "_last_i",
        "_last_entry",
    )

    def __init__(self, max_entries: int = 32) -> None:
        self.max_entries = max(1, int(max_entries))
        self._strong_keys: dict[tuple[int, int, int], list[Any]] = {}
        self._order: deque[tuple[int, int, int]] = deque()
        self._last_h = 0
        self._last_u = 0
        self._last_i = 0
        self._last_entry: list[Any] | None = None

    def _reset_mru(self) -> None:
        self._last_h = 0
        self._last_u = 0
        self._last_i = 0
        self._last_entry = None

    def _evict_if_needed(self) -> None:
        while len(self._order) > self.max_entries:
            evicted = self._order.popleft()
            self._strong_keys.pop(evicted, None)
            if evicted == (self._last_h, self._last_u, self._last_i):
                self._reset_mru()

    def clear(self) -> None:
        self._strong_keys.clear()
        self._order.clear()
        self._reset_mru()

    def project(
        self,
        history: Any,
        initial: Callable[[], Any],
        update: Callable[[Any, Any], Any],
        answer: Callable[[Any, tuple[Any, ...]], Any] = _default_fold_answer,
        args: tuple[Any, ...] = (),
    ) -> Any:
        try:
            cur_len = len(history)
            getitem = history.__getitem__
        except (TypeError, AttributeError):
            knowledge = initial()
            for event in history:
                knowledge = update(knowledge, event)
            return answer(knowledge, args)

        h_id = id(history)
        u_id = id(update)
        i_id = id(initial)
        if h_id == self._last_h and u_id == self._last_u and i_id == self._last_i:
            entry = self._last_entry
            ck: tuple[int, int, int] | None = None
        else:
            ck = (h_id, u_id, i_id)
            entry = self._strong_keys.get(ck)

        if entry is not None:
            href, uref, iref, knowledge, cached_len, first_ev, mid_ev, last_ev = entry
            if (
                href() is history
                and uref() is update
                and iref() is initial
                and cached_len <= cur_len
                and (
                    cached_len == 0
                    or (
                        getitem(0) is first_ev
                        and getitem(cached_len - 1) is last_ev
                        and (cached_len < 3 or getitem(cached_len >> 1) is mid_ev)
                    )
                )
            ):
                if ck is not None:
                    self._last_h = h_id
                    self._last_u = u_id
                    self._last_i = i_id
                    self._last_entry = entry
                if cached_len == cur_len - 1:
                    ev = getitem(cached_len)
                    try:
                        knowledge = update(knowledge, ev)
                    except Exception:
                        self._strong_keys.pop((h_id, u_id, i_id), None)
                        self._reset_mru()
                        raise
                    entry[3] = knowledge
                    entry[4] = cur_len
                    if cur_len == 1:
                        entry[5] = ev
                    elif cur_len >= 3:
                        new_mid = cur_len >> 1
                        if new_mid != (cached_len >> 1):
                            entry[6] = getitem(new_mid)
                    entry[7] = ev
                    return answer(knowledge, args)
                if cached_len == cur_len:
                    return answer(knowledge, args)
                try:
                    for idx in range(cached_len, cur_len):
                        knowledge = update(knowledge, getitem(idx))
                except Exception:
                    self._strong_keys.pop((h_id, u_id, i_id), None)
                    self._reset_mru()
                    raise
                entry[3] = knowledge
                entry[4] = cur_len
                entry[5] = getitem(0)
                entry[6] = getitem(cur_len >> 1) if cur_len >= 3 else None
                entry[7] = getitem(cur_len - 1)
                return answer(knowledge, args)

        # Cache miss or invalidated entry: full fold from initial().
        if ck is None:
            ck = (h_id, u_id, i_id)
        knowledge = initial()
        try:
            href = weakref.ref(history)
            uref = weakref.ref(update)
            iref = weakref.ref(initial)
        except TypeError:
            for idx in range(cur_len):
                knowledge = update(knowledge, getitem(idx))
            return answer(knowledge, args)

        if cur_len:
            try:
                for idx in range(cur_len):
                    knowledge = update(knowledge, getitem(idx))
            except Exception:
                self._strong_keys.pop(ck, None)
                self._reset_mru()
                raise
            first_ev = getitem(0)
            last_ev = getitem(cur_len - 1)
            mid_ev = getitem(cur_len >> 1) if cur_len >= 3 else None
        else:
            first_ev = mid_ev = last_ev = None

        entry = [href, uref, iref, knowledge, cur_len, first_ev, mid_ev, last_ev]
        self._strong_keys[ck] = entry
        self._order.append(ck)
        self._last_h = h_id
        self._last_u = u_id
        self._last_i = i_id
        self._last_entry = entry
        self._evict_if_needed()
        return answer(knowledge, args)


def _holds_exact(state: dict[str, Any], expect: dict[str, Any], _type: Any = type) -> bool:
    try:
        for k, v in expect.items():
            sv = state[k]
            if sv != v or _type(sv) is not _type(v):
                return False
    except KeyError:
        return False
    return True


class PendingBetTracker:
    """Pipelined multi-bet tracker keyed by ``subject``.

    Allows multiple independent bets (distinct ``expect`` dicts) to remain in
    flight concurrently on the same subject up to ``max_pending``, while
    preventing duplicate retries of an expectation that is already pending.
    """

    def __init__(self, max_pending: int = 64) -> None:
        self.max_pending = max(1, int(max_pending))
        self.pending: dict[str, list[dict[str, Any]]] = {}

    def has_pending(self, subject: str) -> bool:
        return bool(self.pending.get(subject))

    def count(self, subject: str) -> int:
        bets = self.pending.get(subject)
        return len(bets) if bets else 0

    def can_add(
        self,
        subject: str,
        expect: dict[str, Any],
        *,
        pipeline: bool = True,
        allow_duplicate: bool = False,
    ) -> bool:
        bets = self.pending.get(subject)
        if not bets:
            return True
        if not pipeline or len(bets) >= self.max_pending:
            return False
        if allow_duplicate:
            return True
        for b in bets:
            if b["expect"] == expect:
                return False
        return True

    def add(self, subject: str, bet: dict[str, Any], *, copy: bool = True) -> None:
        bets = self.pending.get(subject)
        stored = bet.copy() if copy else bet
        if bets is None:
            self.pending[subject] = [stored]
        else:
            bets.append(stored)

    def observe(self, subject: str, state: dict[str, Any]) -> list[dict[str, Any]]:
        """Advance TTLs and resolve kept/expired bets for ``subject``."""
        bets = self.pending.get(subject)
        if not bets:
            return []
        if len(bets) == 1:
            bet = bets[0]
            bet["within"] -= 1
            expect = bet["expect"]
            kept = _holds_exact(state, expect)
            if not kept and bet["within"] > 0:
                return []
            del self.pending[subject]
            return [{"id": bet["id"], "expect": expect, "kept": kept}]
        resolved: list[dict[str, Any]] = []
        still: list[dict[str, Any]] = []
        for bet in bets:
            bet["within"] -= 1
            expect = bet["expect"]
            kept = _holds_exact(state, expect)
            if not kept and bet["within"] > 0:
                still.append(bet)
            else:
                resolved.append({"id": bet["id"], "expect": expect, "kept": kept})
        if still:
            self.pending[subject] = still
        else:
            del self.pending[subject]
        return resolved


class OnlineSlopeEstimator:
    """Adaptive 1D response/gain estimator for non-stationary control loops.

    Estimates the effective actuation coefficient ``b`` in::

        dy_rate = b * u + drift_term

    where ``dy_rate = (y_t - y_{t-1}) / dt``. Automatically rejects exogenous
    impulses (jumps much larger than physically explainable by ``u``) and
    snaps cleanly on sign inversions. Set ``flip_confirm > 1`` in noisy systems
    so an isolated opposite-sign sample cannot trigger a spurious polarity flip.
    """

    def __init__(
        self,
        dt: float = 0.02,
        initial_gain: float = 1.0,
        min_gain: float = 0.4,
        max_gain: float = 2.0,
        min_abs_u: float = 0.15,
        forgetting: float = 0.6,
        max_residual_rate: float = 15.0,
        flip_confirm: int = 1,
    ) -> None:
        self.dt = float(dt)
        self._initial_gain = float(initial_gain)
        self.gain = float(initial_gain)
        self.min_gain = float(min_gain)
        self.max_gain = float(max_gain)
        self.min_abs_u = float(min_abs_u)
        self.forgetting = float(forgetting)
        self.max_residual_rate = float(max_residual_rate)
        self.flip_confirm = max(1, int(flip_confirm))
        self.flipped = False
        self.updates = 0
        self._opp_streak = 0

    def reset(self, initial_gain: float | None = None) -> None:
        """Reset estimator state to initial gain."""
        self.gain = self._initial_gain if initial_gain is None else float(initial_gain)
        self.flipped = False
        self.updates = 0
        self._opp_streak = 0

    def update(self, prev_y: float, cur_y: float, prev_u: float, known_drift: float = 0.0) -> float:
        """Update the estimated slope ``b`` from one transition."""
        self.flipped = False
        if abs(prev_u) < self.min_abs_u:
            return self.gain
        dy_rate = (cur_y - prev_y) / self.dt - known_drift
        # Reject exogenous impulses/kicks that exceed plausible actuator effect.
        if abs(dy_rate) > self.max_residual_rate * max(1.0, abs(prev_u)):
            return self.gain
        sample_b = dy_rate / prev_u
        if abs(sample_b) < 1e-3:
            return self.gain
        sign = 1.0 if sample_b >= 0.0 else -1.0
        mag = max(self.min_gain, min(self.max_gain, abs(sample_b)))
        clamped_b = sign * mag
        if self.updates == 0:
            self.gain = clamped_b
            self._opp_streak = 0
        elif (clamped_b > 0.0) != (self.gain > 0.0):
            self._opp_streak += 1
            if self._opp_streak >= self.flip_confirm:
                # Polarity flip: snap immediately instead of averaging across zero.
                self.gain = clamped_b
                self.flipped = True
                self._opp_streak = 0
                self.updates += 1
            return self.gain
        else:
            self._opp_streak = 0
            f = self.forgetting
            self.gain = f * self.gain + (1.0 - f) * clamped_b
        self.updates += 1
        return self.gain
