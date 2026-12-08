import json
import math

import numpy as np
import pytest

from semcom import Link
from semcom.model import ContextModel
from semcom.phy import PolarPhy, crc
from semcom.sources import StructuredSource, TextSource
from semcom.system import SemanticSystem

TEXT = [f"Device {i} reports {i * 1.5:.1f} C, all nominal. café 測定" for i in range(200)]
RECORDS = [
    {"id": i, "t": i / 3, "name": "s-" + str(i), "ok": bool(i % 2), "tags": ["a", None], "n": None}
    for i in range(200)
]


def noisy(blocks, snr_db, rng):
    var = 1 / (2 * 10 ** (snr_db / 10))
    out = []
    for b in blocks:
        y = 1 - 2.0 * b + rng.normal(0, math.sqrt(var), len(b))
        out.append(-2 * y / var)
    return out


def test_context_model_roundtrip_and_isolation():
    cm = ContextModel(table_bits=16)
    blob = cm.export_corpus([t.encode() for t in TEXT[:150]])
    rx = ContextModel(table_bits=16)
    assert rx.import_corpus(blob) == [t.encode() for t in TEXT[:150]]
    a, b = TEXT[160].encode(), TEXT[170].encode()
    first = cm.encode(b)
    cm.encode(a)  # coding a message must not change the state used for the next
    assert np.array_equal(cm.encode(b), first)
    assert rx.decode(first, 1000) == b
    assert rx.decode(cm.encode(b""), 10) == b""


def test_context_model_large_message_restores_state():
    cm = ContextModel(table_bits=16)
    cm.export_corpus([t.encode() for t in TEXT[:20]])
    probe = cm.encode(TEXT[0].encode())
    big = bytes(np.random.default_rng(0).integers(0, 256, 300_000, dtype=np.uint8))
    bits = cm.encode(big)
    assert cm.decode(bits, len(big)) == big
    assert np.array_equal(cm.encode(TEXT[0].encode()), probe)


@pytest.mark.parametrize(
    "value",
    [
        {"a": 1, "b": [1.5, -0.0, 1e-300, 1e300, 12345678901234567890], "c": {"": "\x00\x01x"}},
        [],
        {},
        "plain",
        None,
        [True, False, None, 0.1 + 0.2],
        {"nested": [[{"k": "測定 ✓"}]]},
    ],
)
def test_structured_exact(value):
    src = StructuredSource({"prior": -1})
    state = src.train(RECORDS)
    rx = StructuredSource({}, state)
    out = rx.decode(src.encode(value))
    assert json.dumps(out) == json.dumps(value)
    assert type(out) is type(value)


def test_structured_compresses_known_schema():
    src = StructuredSource({"prior": -1})
    src.train(RECORDS)
    raw = len(json.dumps(RECORDS[-1]).encode()) * 8
    assert len(src.encode({**RECORDS[-1], "id": 999})) < raw / 3


def test_phy_rates_and_erasures():
    rng = np.random.default_rng(1)
    for rate, m, blocks in [(0.1, 1, 1), (0.5, 4, 1), (0.3, 1, 4), (0.85, 8, 1)]:
        phy = PolarPhy(rate=rate, bits_per_symbol=m, blocks=blocks)
        for n in (1, 37, 500, 20000):
            payload = rng.integers(0, 2, n).astype(np.uint8)
            tx = phy.encode(payload)
            assert all(len(b) % m == 0 for b in tx) and len(tx) == blocks
            out = phy.decode([(2.0 * b - 1) * 20 for b in tx])
            assert out is not None and np.array_equal(out[:n], payload)
    # one of four blocks lost: the receiver finds where it was and repairs it
    phy = PolarPhy(rate=0.3, blocks=4)
    payload = rng.integers(0, 2, 300).astype(np.uint8)
    tx = phy.encode(payload)
    rx = [(2.0 * b - 1) * 20 for i, b in enumerate(tx) if i != 2]
    assert np.array_equal(phy.decode(rx)[:300], payload)


def test_phy_rejects_garbage():
    phy = PolarPhy(rate=0.5)
    assert phy.decode([np.random.default_rng(0).normal(0, 1, 400)]) is None


def test_system_under_noise():
    rng = np.random.default_rng(2)
    tx, state = SemanticSystem.train("text", TEXT[:150], {"prior": -1, "phy": {"r": 0.25}})
    rx = SemanticSystem.restore(state, {"phy": {"r": 0.25}})
    ok = sum(rx.decode(noisy(tx.encode(t), 0, rng))[0] == t for t in TEXT[150:])
    assert ok == 50


def test_text_source_unicode():
    src = TextSource({"prior": 0})
    state = src.train([])
    s = "zero\x00byte, emoji 🛰️, RTL שלום"
    assert TextSource({}, state).decode(src.encode(s)) == s


def test_link_byte_transparency():
    raw = [json.dumps(r, separators=(",", ":")).encode() for r in RECORDS]
    tx = Link.train(raw[:150], rate=0.4)
    rx = Link.restore(tx.export())
    rng = np.random.default_rng(3)
    for m in raw[150:160] + [json.dumps(RECORDS[0], indent=2).encode(), b"\xff\x00binary", b""]:
        assert rx.receive(noisy(tx.send(m), 2, rng)) == m


def test_crc32_matches_published_check_value():
    bits = np.unpackbits(np.frombuffer(b"123456789", np.uint8))
    assert int("".join(map(str, crc(bits, 32))), 2) == 0xFC891918  # CRC-32/BZIP2


def test_crc_rejects_all_zero_word():
    assert crc(np.zeros(64, np.uint8), 32).any()


def test_default_phy_uses_crc32_and_rejects_erased_input():
    phy = PolarPhy(rate=0.25)
    assert phy.crc == 32
    payload = np.random.default_rng(3).integers(0, 2, 200, dtype=np.uint8)
    blocks = phy.encode(payload)
    assert phy.coded_length(200) >= (200 + 32) / 0.25
    assert np.array_equal(phy.decode([20 * (2.0 * blocks[0] - 1)])[:200], payload)
    assert phy.decode([np.zeros(len(blocks[0]))]) is None
