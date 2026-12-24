"""Reads one lidar frame file: 64-byte header <IIQQIII (magic, version, seq with bit 63 set while writing, tick, rows, cols, bytes), then float32 rows."""
import struct

import numpy as np

HEAD = struct.Struct("<IIQQIII")


def read_points(note):
    """The frame a state's lidar note names, or None if it was overwritten or half written."""
    if "array" in note: return note["array"]
    try:
        with open(note["path"], "rb") as f: raw = f.read()
        _, _, seq, tick, rows, cols, size = HEAD.unpack_from(raw)
        if seq >> 63 or tick != note["tick"] or len(raw) < 64 + size: return None
        return np.frombuffer(raw, np.float32, rows * cols, 64).reshape(rows, cols)
    except (OSError, struct.error, KeyError):
        return None
