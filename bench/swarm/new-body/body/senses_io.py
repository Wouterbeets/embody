"""Reads the big sense frames: one latest frame per file behind a sequence lock."""
import struct


def read_frame(path):
    """-> (seq, tick, rows, cols, bytes), or None while it is being written."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
            f.seek(8)
            again = struct.unpack("<Q", f.read(8))[0]
    except (OSError, struct.error):
        return None
    if len(raw) < 64:
        return None
    _, _, seq, tick, rows, cols, n = struct.unpack_from("<IIQQIII", raw)
    return None if seq >> 63 or seq != again or not seq else (seq, tick, rows, cols, raw[64:64 + n])
