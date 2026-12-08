"""A complete link endpoint: semantic source model + robust physical coding."""

import numpy as np

from .phy import PolarPhy
from .sources import SOURCES, unpack_state


def make_phy(settings):
    p = settings.get("phy", {})
    return PolarPhy(
        rate=p.get("r", 0.5),
        bits_per_symbol=p.get("m", 1),
        blocks=p.get("b", 1),
        crc_bits=p.get("crc", 32),
        list_size=p.get("L"),
    )


class SemanticSystem:
    def __init__(self, source, phy):
        self.source = source
        self.phy = phy

    @classmethod
    def train(cls, kind, values, settings):
        source = SOURCES[kind](settings)
        state = source.train(values)
        return cls(source, make_phy(settings)), state

    @classmethod
    def restore(cls, state, settings):
        header, _ = unpack_state(state)
        return cls(SOURCES[header["kind"]](settings, state), make_phy(settings))

    def encode(self, value):
        """Payload -> list of physical blocks of coded bits."""
        return self.phy.encode(self.source.encode(value))

    def decode(self, llr_blocks):
        """Received positive-for-one LLR blocks -> (value, accepted, diagnostics)."""
        bits = self.phy.decode([np.asarray(b, float) for b in llr_blocks])
        if bits is None:
            return None, False, {"error": "channel decoding failed CRC"}
        try:
            return self.source.decode(bits), True, {}
        except Exception as e:  # CRC-valid but semantically invalid: reject, never guess
            return None, False, {"error": f"source decode: {type(e).__name__}"}
