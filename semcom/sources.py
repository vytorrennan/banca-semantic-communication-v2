"""Semantic source models: application payloads <-> compact bit strings.

Every source is trained on example traffic and exports its shared state as bytes.
Lossless sources reproduce the payload exactly; contract-aware sources reproduce
exactly what the application's quality contract requires.
"""

import hashlib
import json
import struct
import zlib
from collections import Counter, OrderedDict
from decimal import ROUND_HALF_EVEN, Decimal

import numpy as np

from .model import DEFAULTS, ContextModel

MAGIC = b"SCS2"
SEP = 0  # field separator inside structured token streams
ESC = 1


KINDS = ("bytes", "text", "structured", "audio", "image")


def pack_state(header, blob=b""):
    """Compact binary header: shared state is charged on the air, so every byte counts.

    kind (1 byte), context-model parameters (4 bytes, or a 0 flag), then any other
    header fields as zlib JSON (length 0 when there are none)."""
    rest = {k: v for k, v in header.items() if k not in ("kind", "cm")}
    extra = zlib.compress(json.dumps(rest, separators=(",", ":"), sort_keys=True).encode(), 9) if rest else b""
    cm = bytes([1, *header["cm"]]) if "cm" in header else b"\x00"
    kind = KINDS.index(header["kind"]) if "kind" in header else 255
    return MAGIC + bytes([kind]) + cm + struct.pack(">H", len(extra)) + extra + blob


def unpack_state(state):
    if state[:4] != MAGIC:
        raise ValueError("not a semcom state")
    header = {"kind": KINDS[state[4]]} if state[4] != 255 else {}
    pos = 5
    if state[pos]:
        header["cm"] = list(state[pos + 1 : pos + 5])
        pos += 5
    else:
        pos += 1
    (n,) = struct.unpack(">H", state[pos : pos + 2])
    pos += 2
    if n:
        header.update(json.loads(zlib.decompress(state[pos : pos + n])))
    return header, state[pos + n :]


def select_corpus(messages, budget):
    """Most recent training messages up to `budget` raw bytes (deterministic)."""
    if budget is None or budget < 0:
        return list(messages)
    out, size = [], 0
    for m in reversed(messages):
        if size + len(m) > budget:
            continue
        out.append(m)
        size += len(m)
    return out[::-1]


# Primed models are a deterministic function of the exported state: share them.
_MODELS = OrderedDict()


def primed_model(params, blob):
    key = hashlib.sha256(repr(params).encode() + blob).hexdigest()
    if key in _MODELS:
        _MODELS.move_to_end(key)
        return _MODELS[key]
    cm = ContextModel(*params)
    cm.import_corpus(blob)
    _MODELS[key] = cm
    while len(_MODELS) > 3:
        _MODELS.popitem(last=False)
    return cm


class ByteSource:
    """Generic learned byte-stream model (text, unknown binary formats, ...)."""

    kind = "bytes"

    def __init__(self, settings, state=None):
        self.settings = settings
        self.params = tuple(settings.get("cm", [DEFAULTS[k] for k in ("table_bits", "match_bits", "lr", "limit")]))
        self.header = {}
        self.cm = None
        if state is not None:
            self.header, blob = unpack_state(state)
            self.params = tuple(self.header["cm"])
            self.load(self.header)
            self.cm = primed_model(self.params, blob)

    # hooks for subclasses
    def to_bytes(self, value):
        return bytes(value)

    def from_bytes(self, data):
        return data

    def learn(self, values):
        return {}

    def load(self, header):
        pass

    def train(self, values):
        values = list(values)
        self.header = {"kind": self.kind, "cm": list(self.params), **self.learn(values)}
        self.load(self.header)
        corpus = select_corpus([self.to_bytes(v) for v in values], self.settings.get("prior", -1))
        cm = ContextModel(*self.params)
        blob = cm.export_corpus(corpus)
        state = pack_state(self.header, blob)
        _, blob = unpack_state(state)
        self.cm = primed_model(self.params, blob)
        return state

    def encode(self, value):
        return self.cm.encode(self.to_bytes(value))

    def decode(self, bits):
        data = self.cm.decode(bits, max(1 << 16, 64 * len(bits)))
        if data is None:
            raise ValueError("source stream does not terminate")
        return self.from_bytes(data)


class TextSource(ByteSource):
    kind = "text"

    def to_bytes(self, value):
        return value.encode("utf8")

    def from_bytes(self, data):
        return data.decode("utf8")


def escape(b):
    return b.replace(b"\x01", b"\x01\x02").replace(b"\x00", b"\x01\x01")


def unescape(b):
    out, i = bytearray(), 0
    while i < len(b):
        if b[i] == ESC:
            if i + 1 >= len(b) or b[i + 1] not in (1, 2):
                raise ValueError("bad escape")
            out.append(0 if b[i + 1] == 1 else 1)
            i += 2
        else:
            out.append(b[i])
            i += 1
    return bytes(out)


def pointer(path, key):
    return path + "/" + str(key).replace("~", "~0").replace("/", "~1")


def shape(value, path, leaves, tol):
    """Type skeleton of a JSON value; appends (path, leaf bytes) for its leaves."""
    if isinstance(value, dict):
        return ["d", [[k, shape(v, pointer(path, k), leaves, tol)] for k, v in value.items()]]
    if isinstance(value, list):
        return ["l", [shape(v, pointer(path, i), leaves, tol) for i, v in enumerate(value)]]
    if value is None:
        return "n"
    if isinstance(value, bool):
        leaves.append(b"1" if value else b"0")
        return "b"
    if isinstance(value, int):
        leaves.append(str(value).encode())
        return "i"
    if isinstance(value, float):
        t = tol.get(path, 0)
        if t > 0:
            step = Decimal(str(t))
            value = float((Decimal(repr(value)) / step).quantize(Decimal(1), ROUND_HALF_EVEN) * step)
        r = repr(value)
        if r.endswith(".0"):
            r = r[:-2]
        leaves.append(r.encode())
        return "f"
    if isinstance(value, str):
        leaves.append(escape(value.encode("utf8")))
        return "s"
    raise TypeError(f"unsupported JSON type {type(value).__name__}")


def quantized(value, path, tol):
    """The value with contract tolerances applied, as `shape` applies them."""
    if isinstance(value, dict):
        return {k: quantized(v, pointer(path, k), tol) for k, v in value.items()}
    if isinstance(value, list):
        return [quantized(v, pointer(path, i), tol) for i, v in enumerate(value)]
    if isinstance(value, float) and not isinstance(value, bool) and tol.get(path, 0) > 0:
        step = Decimal(str(tol[path]))
        return float((Decimal(repr(value)) / step).quantize(Decimal(1), ROUND_HALF_EVEN) * step)
    return value


def build(sig, leaves):
    if sig == "n":
        return None
    if isinstance(sig, str):
        b = next(leaves)
        if sig == "b":
            if b not in (b"0", b"1"):
                raise ValueError("bad bool")
            return b == b"1"
        if sig == "i":
            return int(b)
        if sig == "f":
            v = float(b)
            return v
        return unescape(b).decode("utf8")
    if sig[0] == "d":
        return {k: build(s, leaves) for k, s in sig[1]}
    return [build(s, leaves) for s in sig[1]]


class StructuredSource(ByteSource):
    """JSON records: learned schema skeletons + per-field context modeling of values."""

    kind = "structured"

    def learn(self, values):
        counts = Counter()
        for v in values:
            sig = shape(v, "", [], {})
            counts[json.dumps(sig, separators=(",", ":"), ensure_ascii=False)] += 1
        limit = int(self.settings.get("skeletons", 64))
        skel = [s for s, _ in counts.most_common(limit)]
        return {"skel": skel} if skel else {}

    def load(self, header):
        self.skel = header.get("skel", [])
        self.skel_index = {s: i for i, s in enumerate(self.skel)}
        self.tol = (self.settings.get("contract") or {}).get("absolute_tolerances", {})

    def to_bytes(self, value):
        leaves = []
        sig = json.dumps(shape(value, "", leaves, self.tol), separators=(",", ":"), ensure_ascii=False)
        if sig not in self.skel_index:
            # Unknown schema: compact JSON text is far smaller than an inline skeleton.
            text = json.dumps(quantized(value, "", self.tol), separators=(",", ":"), ensure_ascii=False)
            return b"!" + text.encode("utf8")
        return b"\x00".join([str(self.skel_index[sig]).encode(), *leaves])

    def from_bytes(self, data):
        if data.startswith(b"!"):
            return json.loads(data[1:].decode("utf8"))
        parts = data.split(b"\x00")
        head = parts[0]
        if head.startswith(b"?"):
            sig = json.loads(unescape(head[1:]).decode("utf8"))
        else:
            i = int(head)
            if not 0 <= i < len(self.skel):
                raise ValueError("unknown skeleton")
            sig = json.loads(self.skel[i])
        leaves = iter(parts[1:])
        value = build(sig, leaves)
        if next(leaves, None) is not None:
            raise ValueError("trailing fields")
        return value


SOURCES = {"bytes": ByteSource, "text": TextSource, "structured": StructuredSource}


class AudioSource:
    """PCM audio coded to the application's SNR contract (see semcom.audio)."""

    kind = "audio"

    def __init__(self, settings, state=None):
        from .audio import AudioCodec

        self.settings = settings
        contract = settings.get("contract") or {}
        hop = int(settings.get("hop", 256))
        if state is None:
            self.codec = AudioCodec(contract, hop=hop)
        else:
            header, blob = unpack_state(state)
            hop = int(header.get("hop", hop))
            self.codec = AudioCodec(contract, np.frombuffer(blob, np.uint8).copy(), header["common"], hop)

    def train(self, values):
        prior, common = self.codec.learn(values, int(self.settings.get("train_clips", 300)))
        return pack_state({"kind": self.kind, "common": common, "hop": self.codec.hop}, prior.tobytes())

    def encode(self, value):
        return self.codec.encode(value)

    def decode(self, bits):
        return self.codec.decode(bits)


SOURCES["audio"] = AudioSource


class ImageSource:
    """RGB8 images coded to the application's PSNR/SSIM contract (see semcom.image)."""

    kind = "image"

    def __init__(self, settings, state=None):
        from .image import ImageCodec

        self.codec = ImageCodec(settings.get("contract") or {})

    def train(self, values):
        return pack_state({"kind": self.kind})

    def encode(self, value):
        return self.codec.encode(value)

    def decode(self, bits):
        return self.codec.decode(bits)


SOURCES["image"] = ImageSource
