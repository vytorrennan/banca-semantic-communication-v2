"""Drop-in application interface.

    from semcom import Link
    link = Link.train(example_messages)          # learn the shared prior from app traffic
    peer = Link.restore(link.export())           # the other end, from exported state only
    blocks = link.send(b'{"t": 21.5}')           # coded bits per physical block
    data = peer.receive(llr_blocks)              # -> the identical bytes, or None

`send` accepts bytes (byte-exact transparency, the drop-in case), str, JSON
values, RGB8 images or {"pcm", "sample_rate"} audio. Bytes are tried against every
learned model that applies; only models whose round trip reproduces the input
byte for byte are eligible, and the smallest wins (a 2-bit model tag says which).
Applications keep their existing payload formats.
"""

import json

import numpy as np

from .phy import PolarPhy
from .sources import SOURCES, pack_state, unpack_state

# Byte-transparent models, in tag order.
BYTE_MODELS = ("bytes", "text", "structured")


def _sniff(messages):
    """Which byte-transparent models apply to this traffic."""
    kinds = ["bytes"]
    try:
        [m.decode("utf8") for m in messages]
        # Text is served by the byte model (same model over UTF-8); JSON adds structure.
        if all(_json_exact(m) is not None for m in messages[:200]):
            kinds.append("structured")
    except UnicodeDecodeError:
        pass
    return kinds


def _json_exact(data):
    """Parsed JSON if its compact re-serialization equals the original bytes."""
    try:
        value = json.loads(data)
    except ValueError:
        return None
    return value if _dump(value) == data else None


def _dump(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


class Link:
    """One endpoint of a semantic link: learned source models + robust PHY profile."""

    def __init__(self, models, phy=None):
        self.models = models  # kind -> source
        self.phy = phy or PolarPhy(rate=0.5)

    # ---- provisioning -------------------------------------------------
    @classmethod
    def train(cls, messages, prior_bytes=65536, rate=0.5, bits_per_symbol=1, blocks=1, kind=None):
        messages = list(messages)
        phy = PolarPhy(rate=rate, bits_per_symbol=bits_per_symbol, blocks=blocks)
        if kind is not None and kind not in BYTE_MODELS:  # typed media payloads
            source = SOURCES[kind]({"prior": prior_bytes})
            source.state = source.train(messages)
            return cls({kind: source}, phy)
        raw = [m if isinstance(m, bytes) else _to_bytes(m) for m in messages]
        models = {}
        for k in [kind] if kind else _sniff(raw):
            source = SOURCES[k]({"prior": prior_bytes})
            values = raw if k == "bytes" else [m.decode("utf8") for m in raw]
            if k == "structured":
                values = [json.loads(v) for v in values]
            source.state = source.train(values)
            models[k] = source
        return cls(models, phy)

    def export(self):
        """Shared state for the peer: every learned model plus the PHY profile."""
        sizes = {k: len(s.state) for k, s in self.models.items()}
        p = self.phy
        header = {"link": 1, "phy": [p.rate, p.m, p.blocks, p.crc], "models": sizes}
        return pack_state(header, b"".join(self.models[k].state for k in sorted(self.models)))

    @classmethod
    def restore(cls, state):
        header, blob = unpack_state(state)
        models, off = {}, 0
        for k, size in sorted(header["models"].items()):
            s = blob[off : off + size]
            off += size
            models[k] = SOURCES[k]({}, s)
            models[k].state = s
        r, m, b, c = header["phy"]
        return cls(models, PolarPhy(rate=r, bits_per_symbol=m, blocks=b, crc_bits=c))

    def adapt(self, rate, bits_per_symbol=1, blocks=1):
        """Link adaptation: change the PHY profile (e.g. from CQI feedback)."""
        self.phy = PolarPhy(rate=rate, bits_per_symbol=bits_per_symbol, blocks=blocks)

    # ---- data path ------------------------------------------------------
    def payload_bits(self, data):
        media = [k for k in self.models if k not in BYTE_MODELS]
        if media:
            return self.models[media[0]].encode(data)
        if isinstance(data, (bytes, bytearray)):
            data = bytes(data)
            options = [(k, _from_bytes(k, data)) for k in BYTE_MODELS]
        elif isinstance(data, str):
            options = [("text", data), ("bytes", data.encode("utf8"))]  # text model if trained
        else:
            options = [("structured", data), ("bytes", _dump(data))]
        best = None
        for kind, value in options:
            if value is None or kind not in self.models:
                continue
            try:
                bits = self.models[kind].encode(value)
            except Exception:
                continue
            if best is None or len(bits) < len(best[1]):
                best = (BYTE_MODELS.index(kind), bits)
        if best is None:
            raise ValueError("no trained model accepts this payload")
        return np.concatenate([np.array([best[0] >> 1, best[0] & 1], np.uint8), best[1]])

    def send(self, data):
        """Payload -> list of coded bit blocks for the modem (one per physical block)."""
        return self.phy.encode(self.payload_bits(data))

    def receive(self, llr_blocks, as_bytes=True):
        """Positive-for-one LLR blocks (lost blocks omitted) -> payload, or None if rejected."""
        bits = self.phy.decode([np.asarray(b, float) for b in llr_blocks])
        if bits is None:
            return None
        try:
            media = [k for k in self.models if k not in BYTE_MODELS]
            if media:
                return self.models[media[0]].decode(bits)
            kind = BYTE_MODELS[int(bits[0]) * 2 + int(bits[1])]
            value = self.models[kind].decode(bits[2:])
        except Exception:
            return None
        return _to_bytes(value) if as_bytes else value


def _to_bytes(value):
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode("utf8")
    return _dump(value)


def _from_bytes(kind, data):
    if kind == "bytes":
        return data
    try:
        text = data.decode("utf8")
    except UnicodeDecodeError:
        return None
    if kind == "text":
        return text
    return _json_exact(data)
