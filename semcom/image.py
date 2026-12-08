"""Contract-aware image coding: the smallest encoding that meets the quality contract.

Conventional pipelines pick one fixed codec quality that must satisfy nearly every
image, so most images are sent far above the required fidelity. Here every image
is searched individually over modern codecs (JPEG XL, AVIF) for the smallest
bitstream whose decoded pixels still meet the contract's PSNR and SSIM, measured
exactly as the application measures them.
"""

import io
import math
import time

import numpy as np
from PIL import Image

CODECS = ("jxl", "avif", "jxl_lossless", "webp_lossless")


def psnr(a, b):
    mse = float(np.mean((a.astype(float) - b.astype(float)) ** 2))
    return 120.0 if mse == 0 else min(120.0, 10 * math.log10(255**2 / mse))


def ssim(a, b):
    from skimage.metrics import structural_similarity

    w = min(7, a.shape[0], a.shape[1])
    w = w if w % 2 else w - 1
    return float(
        structural_similarity(a, b, data_range=255, channel_axis=-1, win_size=w, use_sample_covariance=w > 1)
    )


def encode_with(codec, img, level):
    if codec == "jxl":
        import imagecodecs

        return imagecodecs.jpegxl_encode(img, distance=float(level), effort=5)
    if codec == "jxl_lossless":
        import imagecodecs

        return imagecodecs.jpegxl_encode(img, lossless=True, effort=9)
    out = io.BytesIO()
    if codec == "avif":
        Image.fromarray(img).save(out, format="AVIF", quality=int(level), speed=6, subsampling="4:4:4")
    elif codec == "webp_lossless":
        Image.fromarray(img).save(out, format="WEBP", lossless=True, method=6)
    return out.getvalue()


def decode_with(codec, data):
    if codec.startswith("jxl"):
        import imagecodecs

        img = imagecodecs.jpegxl_decode(data)
    else:
        img = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
    img = np.asarray(img)
    if img.ndim == 2:
        img = np.repeat(img[..., None], 3, -1)
    return img[..., :3].astype(np.uint8)


class ImageCodec:
    def __init__(self, contract):
        self.lossless = bool(contract.get("lossless", False))
        self.min_psnr = float(contract.get("min_psnr_db", 30)) + 0.05
        self.min_ssim = float(contract.get("min_ssim", 0.95)) + 0.0015
        self.budget_s = min(18.0, 0.6 * float(contract.get("deadline_ms", 30000)) / 1000)

    def passes(self, img, codec, data):
        rec = decode_with(codec, data)
        if rec.shape != img.shape:
            return False
        if self.lossless:
            return np.array_equal(rec, img)
        return psnr(img, rec) >= self.min_psnr and ssim(img, rec) >= self.min_ssim

    def search(self, img, codec):
        """Smallest passing encoding for one codec (monotone search over quality)."""
        if codec == "jxl":  # distance: larger = smaller file
            lo, hi, best = 0.25, 6.0, None
            for _ in range(6):
                if time.monotonic() > self.deadline:
                    break
                mid = math.sqrt(lo * hi)
                data = encode_with(codec, img, mid)
                if self.passes(img, codec, data):
                    best, lo = data, mid
                else:
                    hi = mid
            return best
        lo, hi, best = 40, 98, None  # avif quality: larger = bigger file
        while lo <= hi and time.monotonic() < self.deadline:
            mid = (lo + hi) // 2
            data = encode_with(codec, img, mid)
            if self.passes(img, codec, data):
                best, hi = data, mid - 1
            else:
                lo = mid + 1
        return best

    def encode(self, img):
        # Bounded search: always well inside an application latency deadline.
        self.deadline = time.monotonic() + self.budget_s
        img = np.ascontiguousarray(img, np.uint8)
        options = ("jxl_lossless", "webp_lossless") if self.lossless else ("jxl", "avif")
        best = None
        for codec in options:
            data = self.search(img, codec) if not self.lossless else encode_with(codec, img, 0)
            if data is not None and (best is None or len(data) < len(best[1])):
                best = (codec, data)
        if best is None:  # contract unreachable lossy: fall back to lossless
            best = ("jxl_lossless", encode_with("jxl_lossless", img, 0))
        cid = CODECS.index(best[0])
        head = [(cid >> 1) & 1, cid & 1] + gamma(len(best[1]) + 1)
        return np.concatenate([np.asarray(head, np.uint8), np.unpackbits(np.frombuffer(best[1], np.uint8))])

    def decode(self, bits):
        bits = np.asarray(bits, np.uint8)
        cid = int(bits[0]) * 2 + int(bits[1])
        n, pos = ungamma(bits, 2)
        n -= 1
        body = bits[pos : pos + 8 * n]
        if len(body) < 8 * n:
            raise ValueError("truncated image")
        return decode_with(CODECS[cid], np.packbits(body).tobytes())


def gamma(v):
    """Elias gamma code of v >= 1."""
    n = v.bit_length()
    return [0] * (n - 1) + [(v >> (n - 1 - i)) & 1 for i in range(n)]


def ungamma(bits, pos):
    z = 0
    while pos + z < len(bits) and bits[pos + z] == 0:
        z += 1
        if z > 40:
            raise ValueError("bad length")
    v = 0
    for i in range(z + 1):
        v = (v << 1) | int(bits[pos + z + i])
    return v, pos + 2 * z + 1
