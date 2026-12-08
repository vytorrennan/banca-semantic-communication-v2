"""Gray square QAM with a receiver that estimates the channel better than raw pilots.

Pilot-only least-squares estimates are as noisy as the data at low SNR, which is
exactly where low-rate semantic codes operate. The receiver averages the estimates
over the channel's coherence (several candidate smoothing spans, each verified by
the CRC), then demaps with max-log LLRs, which are scale-invariant so no noise
variance is needed.
"""

import numpy as np


def _levels(b):
    M = 1 << b
    gray = np.arange(M) ^ (np.arange(M) >> 1)
    levels = np.empty(M)
    levels[gray] = 2 * np.arange(M) - (M - 1)  # levels[g] = amplitude carrying Gray label g
    return levels / np.sqrt((M * M - 1) / 3)


def qam_map(bits, m):
    """m bits per complex symbol (m even), unit average energy per real dimension."""
    m = max(2, m)
    bits = np.asarray(bits, np.uint8)
    bits = np.pad(bits, (0, -len(bits) % m))
    b = m // 2
    groups = bits.reshape(-1, 2, b)
    weights = 1 << np.arange(b - 1, -1, -1)
    lv = _levels(b)
    i = lv[groups[:, 0] @ weights]
    q = lv[groups[:, 1] @ weights]
    x = i + 1j * q
    # Strict per-block energy: never above the nominal 1 per real dimension.
    energy = float(np.sum(np.abs(x) ** 2))
    if energy > 2 * len(x):
        x *= np.sqrt(2 * len(x) / energy)
    return x


def qam_llr(z, w, m):
    """Max-log positive-for-one LLRs from equalized symbols z with reliability weights w."""
    m = max(2, m)
    b = m // 2
    lv = _levels(b)
    labels = np.arange(1 << b)
    out = np.empty((len(z), 2, b))
    for d, comp in enumerate((z.real, z.imag)):
        dist = (comp[:, None] - lv[None, :]) ** 2
        for k in range(b):
            bit = (labels >> (b - 1 - k)) & 1
            d0 = dist[:, bit == 0].min(1)
            d1 = dist[:, bit == 1].min(1)
            out[:, d, k] = w * (d0 - d1)
    return out.reshape(-1)


def smooth(h, span):
    """Centered moving average of complex channel estimates."""
    if span <= 1 or len(h) < 3:
        return h
    span = min(span, len(h))
    k = np.ones(span) / span
    pad = span // 2
    hp = np.pad(h, (pad, span - 1 - pad), mode="edge")
    return np.convolve(hp.real, k, "valid") + 1j * np.convolve(hp.imag, k, "valid")


SPANS = (1, 4, 16, 64, 256, 1024)


def demodulate(y, h, m, nbits, span):
    hh = smooth(np.asarray(h, complex), span) if h is not None else np.ones(len(y))
    hh = np.where(np.abs(hh) < 1e-6, 1e-6, hh)
    z = y / hh
    return qam_llr(z, np.abs(hh) ** 2, m)[:nbits]

