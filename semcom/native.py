"""Builds (once) and loads the portable C core through ctypes."""

import ctypes as C
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np

SOURCE = Path(__file__).with_name("_native") / "semcore.c"
FLAGS = ["-O2", "-shared", "-fPIC", "-fno-fast-math", "-ffp-contract=off"]


def _build():
    digest = hashlib.sha256(SOURCE.read_bytes() + " ".join(FLAGS).encode()).hexdigest()[:16]
    # Outside the package: build products are machine-local, not part of the code.
    cache = Path(os.environ.get("SEMCOM_BUILD_DIR", Path.home() / ".cache" / "semcom"))
    lib = cache / f"libsemcore-{digest}.so"
    if not lib.exists():
        cache.mkdir(parents=True, exist_ok=True)
        cc = os.environ.get("CC", "cc")
        with tempfile.NamedTemporaryFile(dir=cache, suffix=".so", delete=False) as tmp:
            pass
        subprocess.run([cc, *FLAGS, "-o", tmp.name, str(SOURCE), "-lm"], check=True)
        os.replace(tmp.name, lib)
    return C.CDLL(str(lib))


lib = _build()
u8p = C.POINTER(C.c_uint8)
f32p = C.POINTER(C.c_float)
i64p = C.POINTER(C.c_long)

lib.cm_create.restype = C.c_void_p
lib.cm_create.argtypes = [C.c_int, C.c_int, C.c_int, C.c_int]
lib.cm_free.argtypes = [C.c_void_p]
lib.cm_commit.argtypes = [C.c_void_p]
lib.cm_encode.restype = C.c_long
lib.cm_encode.argtypes = [C.c_void_p, u8p, C.c_long, u8p, C.c_long, C.c_int]
lib.cm_decode.restype = C.c_long
lib.cm_decode.argtypes = [C.c_void_p, u8p, C.c_long, u8p, C.c_long, C.c_int, i64p]
lib.cm_encode_corpus.restype = C.c_long
lib.cm_encode_corpus.argtypes = [C.c_void_p, u8p, i64p, C.c_long, u8p, C.c_long]
lib.cm_decode_corpus.restype = C.c_long
lib.cm_decode_corpus.argtypes = [C.c_void_p, u8p, C.c_long, C.c_long, u8p, C.c_long, i64p]
lib.crc_bits.restype = C.c_uint32
lib.crc_bits.argtypes = [u8p, C.c_long, C.c_uint32, C.c_int]
lib.polar_construct.restype = C.c_double
lib.polar_construct.argtypes = [C.c_int, C.c_int, C.c_int, C.c_int, C.c_double, u8p]
lib.polar_encode.argtypes = [C.c_int, u8p, u8p, u8p]
lib.polar_decode.restype = C.c_int
lib.polar_decode.argtypes = [C.c_int, u8p, f32p, C.c_int, C.c_int, C.c_uint32, C.c_int, u8p]


def ptr(a, kind=u8p):
    return a.ctypes.data_as(kind)


def as_u8(data):
    return np.frombuffer(bytes(data), np.uint8).copy() if not isinstance(data, np.ndarray) else data

i32p = C.POINTER(C.c_int32)
u32p = C.POINTER(C.c_uint32)
lib.tc_code.restype = C.c_long
lib.tc_code.argtypes = [C.c_int, i32p, C.c_int, C.c_int, u8p, u8p, C.c_long, u32p]
lib.tc_contexts.restype = C.c_int
TC_CONTEXTS = lib.tc_contexts()


def tc_encode(q, prior):
    q = np.ascontiguousarray(q, np.int32)
    cap = 64 + 40 * q.size + 4096
    buf = np.zeros((cap + 7) // 8, np.uint8)
    n = lib.tc_code(0, ptr(q, i32p), q.shape[0], q.shape[1], ptr(prior), ptr(buf), cap, None)
    if n < 0:
        raise ValueError("coefficient coder overflow")
    return np.unpackbits(buf)[:n]


def tc_decode(bits, T, M, prior):
    q = np.zeros((T, M), np.int32)
    buf = np.packbits(np.asarray(bits, np.uint8))
    if lib.tc_code(1, ptr(q, i32p), T, M, ptr(prior), ptr(buf), len(bits), None) < 0:
        raise ValueError("corrupt coefficient stream")
    return q


def tc_counts(q):
    q = np.ascontiguousarray(q, np.int32)
    counts = np.zeros(2 * TC_CONTEXTS, np.uint32)
    prior = np.full(TC_CONTEXTS, 128, np.uint8)
    lib.tc_code(2, ptr(q, i32p), q.shape[0], q.shape[1], ptr(prior), None, 0, ptr(counts, u32p))
    return counts.astype(np.int64)


def tc_prior(counts):
    """Learned initial probabilities, one byte per context (logit/16 + 128)."""
    c = counts.reshape(-1, 2).astype(float)
    p = (c[:, 1] + 0.4) / (c.sum(1) + 0.8)
    return np.clip(np.round(np.log(p / (1 - p)) * 256 / 16 / np.log(2) * np.log(2) + 128), 1, 255).astype(np.uint8)
