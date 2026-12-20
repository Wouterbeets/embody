#!/usr/bin/env python3
"""Pure-Python self.py-backed event-log Veldt HTTP server.

Uses a single-threaded non-blocking selectors (epoll/kqueue) HTTP/1.1 keep-alive
loop to eliminate CPython GIL contention, thread context switches, email.parser
header overhead, and SimpleCookie regex overhead.
"""

from __future__ import annotations

import argparse
from http import HTTPStatus
import json
from pathlib import Path
import selectors
import signal
import socket
import sys
import time
from urllib.parse import parse_qs, urlsplit

_APP_DIR = Path(__file__).resolve().parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

from veldt_views import (  # noqa: E402
    READ_OPS,
    WRITE_OPS,
    NotFoundError,
    VeldtError,
    VeldtStore,
)

SESSION_COOKIE_NAME = "veldt_session"
_COOKIE_PREFIX = SESSION_COOKIE_NAME + "="
MAX_JSON_BODY = 2 << 20
MAX_FORM_BODY = 65536
XLSX_CONTENT_TYPE = b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
JSON_CONTENT_TYPE = b"application/json; charset=utf-8"
TEXT_CONTENT_TYPE = b"text/plain; charset=utf-8"

_READ_OP_SET = frozenset(READ_OPS)
_WRITE_OP_SET = frozenset(WRITE_OPS)
_JSON_DUMPS = json.dumps
_JSON_LOADS = json.loads

_STATUS_LINE_CACHE: dict[int, bytes] = {
    200: b"HTTP/1.1 200 OK\r\n",
    303: b"HTTP/1.1 303 See Other\r\n",
    400: b"HTTP/1.1 400 Bad Request\r\n",
    401: b"HTTP/1.1 401 Unauthorized\r\n",
    403: b"HTTP/1.1 403 Forbidden\r\n",
    404: b"HTTP/1.1 404 Not Found\r\n",
    405: b"HTTP/1.1 405 Method Not Allowed\r\n",
    409: b"HTTP/1.1 409 Conflict\r\n",
    413: b"HTTP/1.1 413 Content Too Large\r\n",
    500: b"HTTP/1.1 500 Internal Server Error\r\n",
}

_HEALTHZ_RESP = (
    b"HTTP/1.1 200 OK\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"Content-Length: 2\r\n"
    b"\r\nok"
)
_HEALTHZ_CLOSE_RESP = (
    b"HTTP/1.1 200 OK\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"Content-Length: 2\r\n"
    b"Connection: close\r\n"
    b"\r\nok"
)


def _status_line(status: int) -> bytes:
    line = _STATUS_LINE_CACHE.get(status)
    if line is not None:
        return line
    try:
        phrase = HTTPStatus(status).phrase
    except ValueError:
        phrase = "OK"
    line = f"HTTP/1.1 {status} {phrase}\r\n".encode("latin-1")
    _STATUS_LINE_CACHE[status] = line
    return line


def _origin_host_matches(val: str, host: str) -> bool:
    if not val:
        return True
    parsed = urlsplit(val.strip())
    if not parsed.netloc:
        return False
    return parsed.netloc.lower() == host.lower()


def _extract_cookie_fast(raw: str, name_eq: str = _COOKIE_PREFIX) -> str:
    if not raw:
        return ""
    idx = raw.find(name_eq)
    while idx >= 0:
        if idx == 0 or raw[idx - 1] in (" ", ";", "\t"):
            start = idx + len(name_eq)
            end = raw.find(";", start)
            val = raw[start:] if end < 0 else raw[start:end]
            val = val.strip()
            if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
                val = val[1:-1]
            return val
        idx = raw.find(name_eq, idx + 1)
    return ""


def _etag_matches(header_values: list[str], current_rev: int) -> bool:
    cur = str(current_rev)
    for hv in header_values:
        for part in hv.split(","):
            tok = part.strip()
            if tok == "*":
                return True
            if tok.startswith("W/"):
                tok = tok[2:]
            tok = tok.strip('"')
            if tok == cur:
                return True
    return False


def _build_response(
    status: int,
    body: bytes,
    content_type: bytes,
    etag: str | None = None,
    extra_headers: bytes = b"",
    close: bool = False,
) -> bytes:
    parts = [_status_line(status), b"Content-Type: ", content_type, b"\r\n"]
    if etag is not None:
        parts.append(b'ETag: "')
        parts.append(etag.encode("ascii"))
        parts.append(b'"\r\n')
    if extra_headers:
        parts.append(extra_headers)
    if close:
        parts.append(b"Connection: close\r\n")
    parts.append(b"Content-Length: ")
    parts.append(str(len(body)).encode("ascii"))
    parts.append(b"\r\n\r\n")
    if body:
        parts.append(body)
    return b"".join(parts)


def _build_error(
    status: int,
    code: str,
    message: str,
    etag: str | None = None,
    close: bool = False,
) -> bytes:
    raw = _JSON_DUMPS(
        {"error": {"code": code, "message": message}},
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return _build_response(status, raw, JSON_CONTENT_TYPE, etag=etag, close=close)


def _build_json(
    status: int,
    payload: dict,
    etag: str | None = None,
    close: bool = False,
) -> bytes:
    raw = _JSON_DUMPS(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return _build_response(status, raw, JSON_CONTENT_TYPE, etag=etag, close=close)


def _build_redirect(
    location: str,
    extra_headers: bytes = b"",
    close: bool = False,
) -> bytes:
    hdrs = f"Location: {location}\r\n".encode("latin-1") + extra_headers
    return _build_response(303, b"", TEXT_CONTENT_TYPE, extra_headers=hdrs, close=close)


def _decode_chunked(buf: bytearray, start: int, limit: int) -> tuple[bytes | None, int, bool]:
    """Try to decode chunked transfer body from buf[start:].

    Returns (body_bytes, end_offset, too_large).
    body_bytes is None and not too_large means more bytes are needed.
    """
    pos = start
    n = len(buf)
    chunks: list[bytes] = []
    total = 0
    while True:
        nl = buf.find(b"\r\n", pos)
        if nl < 0:
            return None, 0, False
        size_part = buf[pos:nl].split(b";", 1)[0].strip()
        try:
            size = int(size_part, 16)
        except ValueError:
            raise ValueError("invalid chunk size")
        pos = nl + 2
        if size == 0:
            # Need trailing CRLF (or trailers ending in CRLFCRLF)
            if pos + 2 > n:
                return None, 0, False
            if buf[pos : pos + 2] == b"\r\n":
                return b"".join(chunks), pos + 2, False
            end_trail = buf.find(b"\r\n\r\n", pos)
            if end_trail < 0:
                return None, 0, False
            return b"".join(chunks), end_trail + 4, False
        total += size
        if total > limit:
            return None, 0, True
        if pos + size + 2 > n:
            return None, 0, False
        chunks.append(bytes(buf[pos : pos + size]))
        pos += size + 2


def _parse_headers_fast(header_block: bytes) -> tuple[str, str, str, dict[str, str], list[str]]:
    """Parse HTTP request line and headers quickly without email.parser."""
    lines = header_block.split(b"\r\n")
    req_line = lines[0].decode("latin-1")
    sp1 = req_line.find(" ")
    if sp1 < 0:
        raise ValueError("bad request line")
    sp2 = req_line.find(" ", sp1 + 1)
    if sp2 < 0:
        raise ValueError("bad request line")
    method = req_line[:sp1]
    target = req_line[sp1 + 1 : sp2]
    version = req_line[sp2 + 1 :]
    headers: dict[str, str] = {}
    if_match_vals: list[str] = []
    for raw_line in lines[1:]:
        colon = raw_line.find(b":")
        if colon <= 0:
            continue
        k = raw_line[:colon].decode("latin-1").strip().lower()
        v = raw_line[colon + 1 :].decode("latin-1").strip()
        if k == "if-match":
            if_match_vals.append(v)
        elif k == "cookie" and "cookie" in headers:
            headers["cookie"] = headers["cookie"] + "; " + v
        else:
            headers[k] = v
    return method, target, version, headers, if_match_vals


class _Conn:
    __slots__ = ("sock", "in_buf", "out_buf", "closing", "expect_sent")

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.in_buf = bytearray()
        self.out_buf = bytearray()
        self.closing = False
        self.expect_sent = False


class VeldtReactorServer:
    """Single-threaded non-blocking selectors HTTP/1.1 keep-alive server."""

    def __init__(self, host: str, port: int, store: VeldtStore) -> None:
        self.host = host
        self.port = port
        self.store = store
        self.sel = selectors.DefaultSelector()
        self._running = True

        lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        lsock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        lsock.bind((host, port))
        lsock.listen(512)
        lsock.setblocking(False)
        self.lsock = lsock
        self.sel.register(lsock, selectors.EVENT_READ, None)

    def stop(self) -> None:
        self._running = False

    def close(self) -> None:
        for key in list(self.sel.get_map().values()):
            conn = key.data
            sock = key.fileobj
            try:
                self.sel.unregister(sock)
            except Exception:
                pass
            try:
                sock.close()
            except Exception:
                pass
            if conn is not None:
                conn.in_buf.clear()
                conn.out_buf.clear()
        self.sel.close()

    def _close_conn(self, conn: _Conn) -> None:
        try:
            self.sel.unregister(conn.sock)
        except Exception:
            pass
        try:
            conn.sock.close()
        except Exception:
            pass

    def _update_interest(self, conn: _Conn) -> None:
        events = selectors.EVENT_WRITE if conn.out_buf else selectors.EVENT_READ
        if not conn.closing and conn.out_buf:
            events = selectors.EVENT_READ | selectors.EVENT_WRITE
        try:
            self.sel.modify(conn.sock, events, conn)
        except Exception:
            pass

    def _accept(self) -> None:
        while True:
            try:
                csock, _addr = self.lsock.accept()
            except BlockingIOError:
                return
            except OSError:
                return
            csock.setblocking(False)
            try:
                csock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            conn = _Conn(csock)
            self.sel.register(csock, selectors.EVENT_READ, conn)

    def _handle_request(
        self,
        method: str,
        target: str,
        version: str,
        headers: dict[str, str],
        if_match_vals: list[str],
        body: bytes,
    ) -> tuple[bytes, bool]:
        conn_hdr = headers.get("connection", "").lower()
        close = (conn_hdr == "close") or (version == "HTTP/1.0" and conn_hdr != "keep-alive")

        qmark = target.find("?")
        path = target if qmark < 0 else target[:qmark]

        if method == "GET":
            if path == "/healthz":
                return (_HEALTHZ_CLOSE_RESP if close else _HEALTHZ_RESP), close
            return _build_error(404, "not_found", "not found", close=close), close

        if method != "POST":
            return _build_error(404, "not_found", "unknown endpoint", close=close), close

        if path.startswith("/api/v1/operations/"):
            op = path[19:]
            return self._handle_operation(op, headers, if_match_vals, body, close), close

        if path == "/login":
            return self._handle_login(headers, body, close), close

        if path == "/logout":
            return self._handle_logout(headers, close), close

        return _build_error(404, "not_found", "unknown endpoint", close=close), close

    def _handle_login(self, headers: dict[str, str], body: bytes, close: bool) -> bytes:
        host = headers.get("host", "")
        if not _origin_host_matches(headers.get("origin", ""), host):
            return _build_error(403, "forbidden", "origin mismatch", close=close)
        form = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
        username = (form.get("username") or [""])[0].strip()
        password = (form.get("password") or [""])[0]
        try:
            user = self.store.authenticate(username, password)
        except NotFoundError:
            return _build_redirect("/login?error=1", close=close)
        token = self.store.create_session(user)
        sc = f"Set-Cookie: {SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax\r\n".encode("latin-1")
        return _build_redirect("/", extra_headers=sc, close=close)

    def _handle_logout(self, headers: dict[str, str], close: bool) -> bytes:
        host = headers.get("host", "")
        if not _origin_host_matches(headers.get("origin", ""), host) or not _origin_host_matches(headers.get("referer", ""), host):
            return _build_error(403, "forbidden", "origin mismatch", close=close)
        token = _extract_cookie_fast(headers.get("cookie", ""))
        if token:
            self.store.end_session(token)
        sc = f"Set-Cookie: {SESSION_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly\r\n".encode("latin-1")
        return _build_redirect("/login", extra_headers=sc, close=close)

    def _handle_operation(
        self,
        op: str,
        headers: dict[str, str],
        if_match_vals: list[str],
        body: bytes,
        close: bool,
    ) -> bytes:
        if not op or "/" in op:
            return _build_error(404, "not_found", "unknown operation", close=close)
        if headers.get("x-veldt-request") != "1":
            return _build_error(403, "forbidden", "missing X-Veldt-Request header", close=close)
        host = headers.get("host", "")
        origin = headers.get("origin", "")
        referer = headers.get("referer", "")
        if (origin and not _origin_host_matches(origin, host)) or (referer and not _origin_host_matches(referer, host)):
            return _build_error(403, "forbidden", "origin mismatch", close=close)
        token = _extract_cookie_fast(headers.get("cookie", ""))
        if not token:
            return _build_error(401, "unauthorized", "login required", close=close)

        st = self.store
        if st.lookup_session(token) is None:
            return _build_error(401, "unauthorized", "invalid session", close=close)

        stripped = body.strip()
        if not stripped:
            payload: dict = {}
        else:
            try:
                payload = _JSON_LOADS(stripped)
            except Exception as exc:
                return _build_error(400, "bad_request", f"invalid json: {exc}", close=close)
            if type(payload) is not dict:
                return _build_error(400, "bad_request", "json object expected", close=close)

        is_read = op in _READ_OP_SET
        if not is_read and op not in _WRITE_OP_SET:
            return _build_error(404, "not_found", f"unknown operation: {op}", close=close)

        current_rev = st.global_rev()
        if if_match_vals and not _etag_matches(if_match_vals, current_rev):
            return _build_error(409, "conflict", "conflict", etag=str(current_rev), close=close)

        if is_read:
            try:
                raw_body = st.call_read_bytes(op, payload)
            except VeldtError as exc:
                return _build_error(exc.status, exc.code, exc.message, etag=str(st.global_rev()), close=close)
            except Exception as exc:
                return _build_error(400, "bad_request", str(exc), etag=str(st.global_rev()), close=close)

            new_etag = str(st.global_rev())
            if op == "ExportFacturenExcel":
                van = str(payload.get("van", "") or "")
                tot = str(payload.get("tot", "") or "")
                if van or tot:
                    v_s = (van or "x").replace("/", "-").replace("\\", "-")
                    t_s = (tot or "x").replace("/", "-").replace("\\", "-")
                    fname = f"facturen-{v_s}-{t_s}.xlsx"
                else:
                    fname = "facturen.xlsx"
                cd = f'Content-Disposition: attachment; filename="{fname}"\r\n'.encode("latin-1")
                return _build_response(200, raw_body, XLSX_CONTENT_TYPE, etag=new_etag, extra_headers=cd, close=close)
            return _build_response(200, raw_body, JSON_CONTENT_TYPE, etag=new_etag, close=close)

        try:
            result = st.call_write(op, payload)
        except VeldtError as exc:
            return _build_error(exc.status, exc.code, exc.message, etag=str(st.global_rev()), close=close)
        except Exception as exc:
            return _build_error(400, "bad_request", str(exc), etag=str(st.global_rev()), close=close)

        return _build_json(200, {"data": result}, etag=str(st.global_rev()), close=close)

    def _drain_requests(self, conn: _Conn) -> None:
        buf = conn.in_buf
        while not conn.closing:
            hdr_end = buf.find(b"\r\n\r\n")
            if hdr_end < 0:
                if len(buf) > 65536:
                    conn.out_buf.extend(_build_error(400, "bad_request", "headers too large", close=True))
                    conn.closing = True
                return
            try:
                method, target, version, headers, if_match_vals = _parse_headers_fast(bytes(buf[:hdr_end]))
            except Exception:
                conn.out_buf.extend(_build_error(400, "bad_request", "malformed request", close=True))
                conn.closing = True
                return

            body_start = hdr_end + 4
            limit = MAX_FORM_BODY if target.startswith("/login") else MAX_JSON_BODY
            te = headers.get("transfer-encoding", "").lower()

            if "chunked" in te:
                if headers.get("expect", "").lower() == "100-continue" and not conn.expect_sent:
                    conn.out_buf.extend(b"HTTP/1.1 100 Continue\r\n\r\n")
                    conn.expect_sent = True
                try:
                    body, req_end, too_large = _decode_chunked(buf, body_start, limit)
                except ValueError:
                    conn.out_buf.extend(_build_error(400, "bad_request", "invalid chunked encoding", close=True))
                    conn.closing = True
                    return
                if too_large:
                    conn.out_buf.extend(_build_error(413, "too_large", "request body too large", close=True))
                    conn.closing = True
                    return
                if body is None:
                    return
            else:
                raw_cl = headers.get("content-length")
                if not raw_cl:
                    body = b""
                    req_end = body_start
                else:
                    try:
                        cl = int(raw_cl)
                    except ValueError:
                        conn.out_buf.extend(_build_error(400, "bad_request", "invalid content-length", close=True))
                        conn.closing = True
                        return
                    if cl < 0:
                        conn.out_buf.extend(_build_error(400, "bad_request", "invalid content-length", close=True))
                        conn.closing = True
                        return
                    if cl > limit:
                        conn.out_buf.extend(_build_error(413, "too_large", "request body too large", close=True))
                        conn.closing = True
                        return
                    if len(buf) < body_start + cl:
                        if headers.get("expect", "").lower() == "100-continue" and not conn.expect_sent:
                            conn.out_buf.extend(b"HTTP/1.1 100 Continue\r\n\r\n")
                            conn.expect_sent = True
                        return
                    body = bytes(buf[body_start : body_start + cl])
                    req_end = body_start + cl

            del buf[:req_end]
            conn.expect_sent = False
            resp, close = self._handle_request(method, target, version, headers, if_match_vals, body)
            conn.out_buf.extend(resp)
            if close:
                conn.closing = True
                return

    def _on_read(self, conn: _Conn) -> None:
        while True:
            try:
                chunk = conn.sock.recv(65536)
            except BlockingIOError:
                break
            except OSError:
                self._close_conn(conn)
                return
            if not chunk:
                if not conn.out_buf:
                    self._close_conn(conn)
                    return
                conn.closing = True
                break
            conn.in_buf.extend(chunk)
            if len(chunk) < 65536:
                break
        self._drain_requests(conn)
        if conn.out_buf:
            self._on_write(conn)
        else:
            if conn.closing:
                self._close_conn(conn)
            else:
                self._update_interest(conn)

    def _on_write(self, conn: _Conn) -> None:
        ob = conn.out_buf
        while ob:
            try:
                sent = conn.sock.send(ob)
            except BlockingIOError:
                break
            except OSError:
                self._close_conn(conn)
                return
            if sent <= 0:
                break
            del ob[:sent]
        if not ob and conn.closing:
            self._close_conn(conn)
            return
        self._update_interest(conn)

    def serve_forever(self) -> None:
        sel = self.sel
        while self._running:
            try:
                events = sel.select(timeout=0.5)
            except InterruptedError:
                continue
            for key, mask in events:
                conn = key.data
                if conn is None:
                    self._accept()
                    continue
                if mask & selectors.EVENT_READ:
                    self._on_read(conn)
                    if conn.sock.fileno() < 0:
                        continue
                if mask & selectors.EVENT_WRITE:
                    self._on_write(conn)


def parse_addr(addr: str) -> tuple[str, int]:
    host, sep, port_s = addr.rpartition(":")
    if not sep:
        raise ValueError(f"invalid --addr {addr!r} (expected host:port)")
    host = host.strip("[]") or "127.0.0.1"
    return host, int(port_s)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Pure-Python self.py event-log Veldt server.")
    p.add_argument("--addr", "-addr", default="127.0.0.1:8080", help="HTTP listen address.")
    p.add_argument("--home", "-home", required=True, help="Event-log home dir (or parent containing home/).")
    args = p.parse_args(argv)

    t0 = time.perf_counter()
    st = VeldtStore(args.home)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(
        f"replayed event home {st.home_dir} (global_rev={st.global_rev()}) in {elapsed_ms:.1f}ms",
        file=sys.stderr,
        flush=True,
    )

    host, port = parse_addr(args.addr)
    srv = VeldtReactorServer(host, port, st)

    def _shutdown(_signum, _frame) -> None:
        srv.stop()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    print(f"listening on http://{host}:{port}", file=sys.stderr, flush=True)
    try:
        srv.serve_forever()
    finally:
        srv.close()
        st.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
