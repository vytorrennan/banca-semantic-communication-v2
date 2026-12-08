"""Contract-aware audio coding: send exactly the fidelity the application asks for.

An orthonormal MDCT (sine window, perfect reconstruction) concentrates the signal
energy; one global quantizer step is searched per message so the decoded PCM just
meets the contract's SNR. Because the transform is orthonormal, a uniform step is
the MSE-optimal allocation (reverse water-filling). Coefficients are coded by a
context-adaptive arithmetic coder whose initial probabilities are learned from
training audio.
"""

import math
from functools import lru_cache

import numpy as np

from .native import TC_CONTEXTS, tc_counts, tc_decode, tc_encode, tc_prior

RATES = (8000, 11025, 16000, 22050, 24000, 32000, 44100, 48000)
HOP = 256
STEP_BITS = 10  # step index: delta = 2 ** (index / 16 - 8)


@lru_cache(maxsize=4)
def basis(M):
    n = np.arange(2 * M)[:, None]
    k = np.arange(M)[None, :]
    window = np.sin(np.pi * (n + 0.5) / (2 * M))
    return np.sqrt(2.0 / M) * window * np.cos(np.pi / M * (n + 0.5 + M / 2) * (k + 0.5))


def frames(x, M):
    T = -(-len(x) // M) + 1
    padded = np.zeros((T + 1) * M)
    padded[M : M + len(x)] = x
    return np.stack([padded[t * M : t * M + 2 * M] for t in range(T)])


def mdct(x, M=HOP):
    return frames(x, M) @ basis(M)


def imdct(X, n, M=HOP):
    y = X @ basis(M).T
    out = np.zeros((len(X) + 1) * M)
    for t in range(len(X)):
        out[t * M : t * M + 2 * M] += y[t]
    return out[M : M + n]


def delta(index):
    return 2.0 ** (index / 16 - 8)


def quantize(X, d, deadzone=0.55):
    """Deadzone quantizer: smaller rate for the same MSE than plain rounding."""
    return (np.sign(X) * np.floor(np.abs(X) / d + 1 - deadzone)).astype(np.int32)


def dequantize(q, d, bias=0.10):
    return np.sign(q) * np.maximum(np.abs(q) - bias, 0) * d


def snr_db(ref, rec):
    err = float(np.sum((ref - rec) ** 2))
    return 120.0 if err == 0 else 10 * math.log10(max(float(np.sum(ref * ref)), 1e-12) / err)


def to_pcm(y):
    return np.clip(np.round(y), -32768, 32767).astype(np.int16)


class Header:
    """Rate, channels, length and step as a few bits; common values learned from training."""

    @staticmethod
    def encode(rate, channels, length, step, common):
        bits = []

        def put(v, n):
            bits.extend((v >> (n - 1 - i)) & 1 for i in range(n))

        if [rate, channels, length] == common:
            put(1, 1)
        else:
            put(0, 1)
            put(RATES.index(rate) if rate in RATES else 15, 4)
            if rate not in RATES:
                put(rate, 20)
            put(channels - 1, 3)
            put(length, 28)
        put(step, STEP_BITS)
        return np.asarray(bits, np.uint8)

    @staticmethod
    def decode(bits, common):
        pos = 0

        def get(n):
            nonlocal pos
            v = 0
            for _ in range(n):
                v = (v << 1) | int(bits[pos])
                pos += 1
            return v

        if get(1):
            rate, channels, length = common
        else:
            i = get(4)
            rate = get(20) if i == 15 else RATES[i] if i < len(RATES) else 0
            if not rate:
                raise ValueError("bad rate")
            channels = get(3) + 1
            length = get(28)
        return rate, channels, length, get(STEP_BITS), pos


class AudioCodec:
    def __init__(self, contract, prior=None, common=None, hop=HOP):
        self.hop = int(hop)
        self.target = float(contract.get("min_snr_db", 20))
        self.lossless = bool(contract.get("lossless", False))
        self.margin = 0.03
        self.prior = np.full(TC_CONTEXTS, 128, np.uint8) if prior is None else prior
        self.common = common or [16000, 1, 16000]

    def analyse(self, pcm):
        x = pcm.astype(float)
        X = [mdct(x[:, c], self.hop) for c in range(x.shape[1])]
        return x, X

    def reconstruct(self, X, q_step, n):
        d = delta(q_step)
        return np.stack([imdct(dequantize(quantize(Xc, d), d), n, self.hop) for Xc in X], 1)

    def choose_step(self, x, X):
        """Coarsest step whose decoded PCM still meets the SNR target (with margin)."""
        n = len(x)
        need = 120.0 if self.lossless else self.target + self.margin
        if not np.any(x):
            return (1 << STEP_BITS) - 1
        ok = lambda s: snr_db(x, to_pcm(self.reconstruct(X, s, n)).astype(float)) >= need  # noqa: E731
        lo, hi = 0, (1 << STEP_BITS) - 1
        if not ok(lo):
            return lo
        while lo < hi:  # largest step index that passes
            mid = (lo + hi + 1) // 2
            lo, hi = (mid, hi) if ok(mid) else (lo, mid - 1)
        return lo

    def quantized(self, value):
        pcm = np.asarray(value["pcm"])
        pcm = pcm[:, None] if pcm.ndim == 1 else pcm
        x, X = self.analyse(pcm)
        step = self.choose_step(x, X)
        d = delta(step)
        return pcm, step, [quantize(Xc, d) for Xc in X]

    def encode(self, value):
        pcm, step, Q = self.quantized(value)
        head = Header.encode(int(value["sample_rate"]), pcm.shape[1], len(pcm), step, self.common)
        body = tc_encode(np.concatenate(Q, 0), self.prior)
        return np.concatenate([head, body])

    def decode(self, bits):
        rate, channels, n, step, pos = Header.decode(bits, self.common)
        if n > 1 << 26:
            raise ValueError("implausible length")
        T = -(-n // self.hop) + 1
        Q = tc_decode(bits[pos:], T * channels, self.hop, self.prior)
        d = delta(step)
        y = np.stack([imdct(dequantize(Q[c * T : (c + 1) * T], d), n, self.hop) for c in range(channels)], 1)
        return {"pcm": to_pcm(y), "sample_rate": rate}

    def learn(self, values, limit=400):
        counts = np.zeros(2 * TC_CONTEXTS, np.int64)
        shapes = {}
        for i in range(min(limit, len(values))):
            v = values[i]  # index, so no record past the limit is ever loaded
            pcm, step, Q = self.quantized(v)
            counts += tc_counts(np.concatenate(Q, 0))
            key = (int(v["sample_rate"]), pcm.shape[1], len(pcm))
            shapes[key] = shapes.get(key, 0) + 1
        self.prior = tc_prior(counts)
        if shapes:
            self.common = list(max(shapes, key=shapes.get))
        return self.prior, self.common
