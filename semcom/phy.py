"""Robust physical-layer coding: CRC-aided polar codes with exact rate matching.

A message of any length becomes exactly the coded length its rate requires.
No fixed-size padding, no per-message header. The receiver recovers every size
from the observed block length and the shared profile. Coded bits are
interleaved over the whole message and may be spread across several physical
blocks, so a lost or deeply faded block is an erasure the code repairs instead
of a lost message.
"""

import itertools
from functools import lru_cache

import numpy as np

from .native import f32p, lib, ptr

CRC = {0: 0, 6: 0x21, 11: 0x621, 16: 0x1021, 24: 0xB2B117, 32: 0x04C11DB7}
MAX_CODEWORD = 16384
LLR_CLIP = 40.0


def crc(bits, width):
    if width == 0:
        return np.zeros(0, np.uint8)
    b = np.ascontiguousarray(bits, np.uint8)
    v = lib.crc_bits(ptr(b), len(b), CRC[width], width)
    return np.array([(v >> (width - 1 - i)) & 1 for i in range(width)], np.uint8)


@lru_cache(maxsize=4096)
def construction(N, E, K):
    """Frozen mask and rate-matching mode, choosing shortening or puncturing."""
    best = None
    for mode in (0, 1) if E < N else (0,):
        frozen = np.zeros(N, np.uint8)
        snr = lib.polar_construct(N, E, K, mode, 1e-3, ptr(frozen))
        if best is None or snr < best[0]:
            best = (snr, mode, frozen)
    frozen = best[2]
    frozen.setflags(write=False)
    return best[1], frozen


@lru_cache(maxsize=256)
def permutation(n, salt):
    p = np.random.default_rng([n, salt, 0x5EC0]).permutation(n)
    p.setflags(write=False)
    return p, np.argsort(p)


def next_pow2(n):
    return 1 << max(0, int(n - 1).bit_length())


class PolarPhy:
    """Rate `rate` info bits per coded bit; `bits_per_symbol` QAM order; `blocks` physical blocks.

    The decoder checks the CRC on every path of its list, so a failed decode passes with
    probability about L * 2^-crc_bits: list size 32 costs 5 bits of the check.
    """

    def __init__(self, rate, bits_per_symbol=1, blocks=1, crc_bits=32, list_size=None, salt=0):
        if not 0 < rate < 1:
            raise ValueError("rate must be in (0, 1)")
        self.rate = float(rate)
        self.m = int(bits_per_symbol)
        self.blocks = int(blocks)
        self.crc = int(crc_bits)
        self.list_size = list_size
        self.salt = int(salt)
        self.unit = self.m * self.blocks

    # ---- sizes -------------------------------------------------------
    def layout(self, total):
        count = -(-total // MAX_CODEWORD)
        base, extra = divmod(total, count)
        sizes = [base + (i < extra) for i in range(count)]
        return [(e, min(e, int(np.floor(self.rate * e)))) for e in sizes]

    def capacity(self, total):
        lay = self.layout(total)
        if any(k <= self.crc for _, k in lay):
            return -1
        return sum(k - self.crc for _, k in lay)

    def coded_length(self, nbits):
        """Smallest whole-unit coded length carrying `nbits` payload bits."""
        total = max(self.unit, int(np.ceil((nbits + self.crc) / self.rate)))
        total = -(-total // self.unit) * self.unit
        while self.capacity(total) < nbits:
            total += self.unit
        return total

    # ---- coding ------------------------------------------------------
    def encode(self, payload):
        payload = np.asarray(payload, np.uint8)
        total = self.coded_length(len(payload))
        cap = self.capacity(total)
        data = np.zeros(cap, np.uint8)
        data[: len(payload)] = payload
        coded, off = [], 0
        for e, k in self.layout(total):
            N = next_pow2(e)
            mode, frozen = construction(N, e, k)
            part = data[off : off + k - self.crc]
            off += k - self.crc
            info = np.concatenate([crc(part, self.crc), part]).astype(np.uint8)
            x = np.zeros(N, np.uint8)
            lib.polar_encode(N, ptr(frozen), ptr(info), ptr(x))
            coded.append(x[:e] if mode == 0 else x[N - e :])
        bits = np.concatenate(coded)
        perm, _ = permutation(total, self.salt)
        bits = bits[perm]
        size = total // self.blocks
        return [bits[i * size : (i + 1) * size] for i in range(self.blocks)]

    def decode_llr(self, llr, estimate=False):
        """llr: interleaved positive-for-one LLRs of the whole message (0 = erased).

        With estimate=True returns (payload or None, re-encoded best-path codeword in
        transmitted order), for decision-directed receivers."""
        total = len(llr)
        if total % self.unit or self.capacity(total) < 0:
            return (None, None) if estimate else None
        _, inv = permutation(total, self.salt)
        llr = np.clip(np.asarray(llr, np.float64)[inv], -LLR_CLIP, LLR_CLIP)
        out, off, failed, guess = [], 0, False, []
        for e, k in self.layout(total):
            N = next_pow2(e)
            mode, frozen = construction(N, e, k)
            ch = np.empty(N, np.float32)
            seg = -llr[off : off + e]  # decoder convention: log P(0)/P(1)
            off += e
            if mode == 0:
                ch[:e] = seg
                ch[e:] = 1e4  # shortened: known zero
            else:
                ch[: N - e] = 0  # punctured
                ch[N - e :] = seg
            info = np.zeros(k, np.uint8)
            L = self.list_size or (32 if k <= 1024 else 16 if k <= 4096 else 8)
            ok = lib.polar_decode(N, ptr(frozen), ptr(ch, f32p), k, L, CRC[self.crc], self.crc, ptr(info))
            if estimate:
                x = np.zeros(N, np.uint8)
                lib.polar_encode(N, ptr(frozen), ptr(info), ptr(x))
                guess.append(x[:e] if mode == 0 else x[N - e :])
            if not ok:
                failed = True
                if not estimate:
                    return None
            out.append(info[self.crc :])
        payload = None if failed else np.concatenate(out)
        if not estimate:
            return payload
        perm, _ = permutation(total, self.salt)
        return payload, np.concatenate(guess)[perm]

    def decode(self, blocks):
        """blocks: received positive-for-one LLR arrays, in order, lost ones absent."""
        if not blocks:
            return None
        size = len(blocks[0])
        if size == 0 or any(len(b) != size for b in blocks) or len(blocks) > self.blocks:
            return None
        # A lost block carries no index: try every placement of the received ones.
        for slots in itertools.combinations(range(self.blocks), len(blocks)):
            llr = np.zeros(size * self.blocks)
            for slot, b in zip(slots, blocks):
                llr[slot * size : (slot + 1) * size] = b
            result = self.decode_llr(llr)
            if result is not None:
                return result
        return None
