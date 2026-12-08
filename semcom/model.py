"""Learned context-mixing byte model: the shared semantic prior of a link.

The prior is learned from example traffic. Its exported form is the training
corpus itself, coded adaptively by the same model, so the receiver rebuilds the
identical model by decoding it. Every message is then coded from that primed
state and the state is restored afterwards, so messages stay independent.
"""

import ctypes as C
import struct
import threading

import numpy as np

from .native import i64p, lib, ptr

DEFAULTS = {"table_bits": 20, "match_bits": 18, "lr": 64, "limit": 255}


class ContextModel:
    def __init__(self, table_bits=20, match_bits=18, lr=64, limit=255):
        self.params = (table_bits, match_bits, lr, limit)
        self.h = lib.cm_create(table_bits, match_bits, lr, limit)
        self.lock = threading.Lock()

    def __del__(self):
        if getattr(self, "h", None):
            lib.cm_free(self.h)
            self.h = None

    def encode(self, message: bytes) -> np.ndarray:
        """Return the arithmetic-coded message as a uint8 bit array (0/1)."""
        msg = np.frombuffer(message, np.uint8).copy()
        cap = 64 + 16 * len(msg) + 8 * len(msg) // 2 + 4096
        out = np.zeros((cap + 7) // 8, np.uint8)
        with self.lock:
            n = lib.cm_encode(self.h, ptr(msg), len(msg), ptr(out), cap, 1)
        if n < 0:
            raise ValueError("arithmetic coder overflow")
        return np.unpackbits(out)[:n]

    def decode(self, bits: np.ndarray, max_len: int) -> bytes | None:
        packed = np.packbits(np.asarray(bits, np.uint8))
        out = np.zeros(max(1, max_len), np.uint8)
        used = C.c_long(0)
        with self.lock:
            n = lib.cm_decode(self.h, ptr(packed), len(bits), ptr(out), max_len, 1, C.byref(used))
        return None if n < 0 else out[:n].tobytes()

    # ---- shared state ------------------------------------------------
    def export_corpus(self, messages: list[bytes]) -> bytes:
        """Prime on `messages` and return their compact adaptive coding."""
        data = np.frombuffer(b"".join(messages), np.uint8).copy() if messages else np.zeros(1, np.uint8)
        lens = np.asarray([len(m) for m in messages] or [0], np.int64)
        cap = 64 + 16 * int(data.size) + 4096 * (1 + len(messages) // 64)
        out = np.zeros((cap + 7) // 8, np.uint8)
        with self.lock:
            n = lib.cm_encode_corpus(
                self.h, ptr(data), lens.ctypes.data_as(i64p), len(messages), ptr(out), cap
            )
            lib.cm_commit(self.h)
        if n < 0:
            raise ValueError("corpus coder overflow")
        total = int(sum(lens[: len(messages)]))
        return struct.pack(">II", len(messages), total) + np.packbits(np.unpackbits(out)[:n]).tobytes()

    def import_corpus(self, blob: bytes) -> list[bytes]:
        count, total = struct.unpack(">II", blob[:8])
        bits = np.frombuffer(blob[8:], np.uint8).copy()
        out = np.zeros(max(1, total), np.uint8)
        lens = np.zeros(max(1, count), np.int64)
        with self.lock:
            n = lib.cm_decode_corpus(
                self.h, ptr(bits), 8 * len(bits), count, ptr(out), total, lens.ctypes.data_as(i64p)
            )
            lib.cm_commit(self.h)
        if n != total:
            raise ValueError("corrupt shared state")
        msgs, off = [], 0
        for k in lens[:count]:
            msgs.append(out[off : off + k].tobytes())
            off += int(k)
        return msgs
