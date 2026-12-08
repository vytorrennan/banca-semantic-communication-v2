"""Adapter for the sembench evaluator (Factory/sender/receiver interface)."""

import numpy as np
from sembench.core import Decoded, TxBlock

from .modem import SPANS, demodulate, qam_map
from .system import SemanticSystem

KINDS = {"structured": "structured", "text": "text", "audio": "audio", "image": "image"}


class Endpoint:
    """Bits mode uses the link's own QAM; complex mode ("cx") does its own modulation
    and channel estimation (continuous-symbol channels only)."""

    def __init__(self, system, complex_symbols):
        self.system = system
        self.m = system.phy.m
        self.cx = complex_symbols

    def encode(self, value):
        blocks = self.system.encode(value)
        if self.cx:
            return [TxBlock(qam_map(b, self.m), kind="complex") for b in blocks]
        return [TxBlock(b, kind="bits", bits_per_symbol=self.m) for b in blocks]

    def decode(self, observations):
        if not self.cx:
            value, ok, diag = self.system.decode([o.values for o in observations if o.kind == "bits"])
            return Decoded(value, ok, diag)
        obs = [o for o in observations if o.kind == "complex"]
        diag = {"error": "no blocks"}
        csi = []
        for o in obs:
            h = o.csi
            if h is not None and np.ndim(h) == 0:
                h = np.full(len(o.values), complex(h))
            csi.append(h)
        # Pilot estimates averaged over increasing spans, each verified by the CRC.
        for span in SPANS:
            llrs = [demodulate(o.values, h, self.m, len(o.values) * self.m, span) for o, h in zip(obs, csi)]
            value, ok, diag = self.system.decode(llrs)
            if ok:
                return Decoded(value, True, {"span": span})
        return Decoded(None, False, diag)


def _settings(config):
    if config.get("phy", {}).get("cx"):
        # complex blocks carry whole QAM symbols: at least QPSK
        config = dict(config, phy=dict(config["phy"], m=max(2, config["phy"].get("m", 1))))
    return config


class Factory:
    def fit(self, train, config, modality):
        system, state = SemanticSystem.train(KINDS[modality], train, _settings(config))
        return Endpoint(system, bool(config.get("phy", {}).get("cx"))), state

    def restore(self, state, config, modality):
        system = SemanticSystem.restore(state, _settings(config))
        return Endpoint(system, bool(config.get("phy", {}).get("cx")))

    def sender_from_state(self, state, config, modality):
        return self.restore(state, config, modality)
