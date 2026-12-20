"""Reusable pure-Python concurrency, caching, and date-ordinal tools."""

from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
import datetime as _dt
import threading
from typing import Any, Iterator


class RWLock:
    """Writer-preferring pure-Python reader-writer lock."""

    def __init__(self) -> None:
        self._cond = threading.Condition(threading.Lock())
        self._readers = 0
        self._writer = False
        self._waiting_writers = 0

    def acquire_read(self) -> None:
        with self._cond:
            while self._writer or self._waiting_writers > 0:
                self._cond.wait()
            self._readers += 1

    def release_read(self) -> None:
        with self._cond:
            self._readers -= 1
            if self._readers == 0:
                self._cond.notify_all()

    def acquire_write(self) -> None:
        with self._cond:
            self._waiting_writers += 1
            try:
                while self._writer or self._readers > 0:
                    self._cond.wait()
                self._writer = True
            finally:
                self._waiting_writers -= 1

    def release_write(self) -> None:
        with self._cond:
            self._writer = False
            self._cond.notify_all()

    def __enter__(self) -> "RWLock":
        self.acquire_write()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.release_write()

    @contextmanager
    def read(self) -> Iterator[None]:
        self.acquire_read()
        try:
            yield
        finally:
            self.release_read()

    @contextmanager
    def write(self) -> Iterator[None]:
        self.acquire_write()
        try:
            yield
        finally:
            self.release_write()


class ByteLRU:
    """Thread-safe bounded LRU cache for pre-encoded response bytes."""

    def __init__(self, max_entries: int = 2048) -> None:
        self._max = max(64, int(max_entries))
        self._lock = threading.Lock()
        self._od: OrderedDict[Any, bytes] = OrderedDict()

    def get(self, key: Any) -> bytes | None:
        with self._lock:
            val = self._od.get(key)
            if val is not None:
                self._od.move_to_end(key)
            return val

    def put(self, key: Any, val: bytes) -> None:
        with self._lock:
            self._od[key] = val
            self._od.move_to_end(key)
            while len(self._od) > self._max:
                self._od.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._od.clear()


_DATE_FROMISO = _dt.date.fromisoformat
_DATE_FROMORD = _dt.date.fromordinal

# Cache date string -> ordinal (0 for empty/invalid)
_STR_TO_ORD: dict[str, int] = {"": 0}
_ORD_TO_ISO: dict[int, str] = {0: ""}
_ORD_TO_RFC: dict[int, str] = {0: "0001-01-01T00:00:00Z"}
_ORD_TO_WD: dict[int, int] = {}
_ORD_TO_WS: dict[int, int] = {}


def date_ord(s: str) -> int:
    """Parse YYYY-MM-DD (or longer RFC3339 prefix) to date ordinal; 0 if empty/invalid."""
    o = _STR_TO_ORD.get(s)
    if o is not None:
        return o
    text = s.strip() if s else ""
    if len(text) < 10:
        if len(_STR_TO_ORD) < 8192:
            _STR_TO_ORD[s] = 0
        return 0
    cand = text[:10]
    o = _STR_TO_ORD.get(cand)
    if o is not None:
        if len(_STR_TO_ORD) < 8192:
            _STR_TO_ORD[s] = o
        return o
    try:
        d = _DATE_FROMISO(cand)
        o = d.toordinal()
        wd = d.isoweekday()
        ws = o - (wd - 1)
    except ValueError:
        if len(_STR_TO_ORD) < 8192:
            _STR_TO_ORD[s] = 0
        return 0
    if len(_STR_TO_ORD) < 8192:
        _STR_TO_ORD[cand] = o
        _STR_TO_ORD[s] = o
    if len(_ORD_TO_ISO) < 8192:
        _ORD_TO_ISO[o] = cand
        _ORD_TO_RFC[o] = f"{cand}T00:00:00Z"
        _ORD_TO_WD[o] = wd
        _ORD_TO_WS[o] = ws
    return o


def ord_to_iso(o: int) -> str:
    s = _ORD_TO_ISO.get(o)
    if s is not None:
        return s
    s = _DATE_FROMORD(o).isoformat()
    if len(_ORD_TO_ISO) < 8192:
        _ORD_TO_ISO[o] = s
        _ORD_TO_RFC[o] = f"{s}T00:00:00Z"
    return s


def ord_to_rfc(o: int) -> str:
    s = _ORD_TO_RFC.get(o)
    if s is not None:
        return s
    if o <= 0:
        return "0001-01-01T00:00:00Z"
    iso = ord_to_iso(o)
    rfc = f"{iso}T00:00:00Z"
    if len(_ORD_TO_RFC) < 8192:
        _ORD_TO_RFC[o] = rfc
    return rfc


def ord_weekday(o: int) -> int:
    wd = _ORD_TO_WD.get(o)
    if wd is not None:
        return wd
    wd = _DATE_FROMORD(o).isoweekday()
    if len(_ORD_TO_WD) < 8192:
        _ORD_TO_WD[o] = wd
        _ORD_TO_WS[o] = o - (wd - 1)
    return wd


def ord_week_start(o: int) -> int:
    ws = _ORD_TO_WS.get(o)
    if ws is not None:
        return ws
    wd = ord_weekday(o)
    ws = o - (wd - 1)
    if len(_ORD_TO_WS) < 8192:
        _ORD_TO_WS[o] = ws
    return ws
