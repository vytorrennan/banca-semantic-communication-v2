"""Generate evaluation protocols: strong conventional grid + the semcom candidate grid.

Usage: python tools/make_protocol.py --modality text --output configs/dev-text.json [--quick]
"""

import argparse
import json
import sys
from pathlib import Path

EVAL = Path("/home/developer/Projects/semantic-communication-evaluation/src")
sys.path.insert(0, str(EVAL))
from sembench.core import digest  # noqa: E402
from sembench.presets import make  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# Environments: generic abstractions plus realistic cellular / Wi-Fi / IoT links.
CHANNELS = (
    [{"id": "clean", "name": "clean"}]
    + [{"id": f"bsc-{p}", "name": "bsc", "p": p} for p in (0.005, 0.02, 0.05, 0.1)]
    + [{"id": f"awgn-{'m' if d < 0 else ''}{abs(d)}", "name": "awgn", "esn0_db": d} for d in (16, 12, 8, 4, 0, -3, -6)]
    + [
        {"id": "burst", "name": "burst", "enter": 0.01, "leave": 0.1, "p_bad": 0.4, "p_good": 0.001},
        {"id": "packet-loss", "name": "awgn", "esn0_db": 8, "packet_loss": 0.02},
        {"id": "packet-loss-10", "name": "awgn", "esn0_db": 8, "packet_loss": 0.10},
        {"id": "fading", "name": "rayleigh", "esn0_db": 8, "pilots": 32},
        {"id": "fading-16", "name": "rayleigh", "esn0_db": 16, "pilots": 32},
    ]
    + [{"id": f"cellular-{d}", "link": "cellular", "esn0_db": d} for d in (20, 15, 10, 5, 0)]
    + [{"id": f"cellular-fast-{d}", "link": "cellular", "esn0_db": d, "speed_mps": 33.3} for d in (20, 10)]
    + [{"id": f"wifi-{d}", "link": "wifi", "esn0_db": d} for d in (25, 20, 15, 10, 5)]
    + [{"id": f"iot-{'m' if d < 0 else ''}{abs(d)}", "link": "iot", "esn0_db": d} for d in (20, 10, 5, 0, -5, -10)]
)

# Deeper steps of the same ladders plus erasure channels, run as a follow-up round.
EXTRA_CHANNELS = (
    [{"id": f"bsc-{p}", "name": "bsc", "p": p} for p in (0.15, 0.2)]
    + [{"id": f"awgn-m{d}", "name": "awgn", "esn0_db": -d} for d in (9, 12)]
    + [{"id": f"erasure-{p}", "name": "erasure", "p": p} for p in (0.1, 0.3, 0.5)]
    + [{"id": "packet-loss-30", "name": "awgn", "esn0_db": 8, "packet_loss": 0.30}]
    + [{"id": "cellular-m5", "link": "cellular", "esn0_db": -5}]
    + [{"id": f"wifi-{'m' if d < 0 else ''}{abs(d)}", "link": "wifi", "esn0_db": d} for d in (0, -5)]
)

SOURCES = {
    "structured": [
        {"name": "cbor"},
        {"name": "cbor_zstd", "level": 19},
        {"name": "cbor_zstd_dict", "level": 19, "dictionary_bytes": 4096},
        {"name": "cbor_zstd_dict", "level": 19, "dictionary_bytes": 16384},
    ],
    "text": [
        {"name": "utf8"},
        {"name": "zstd", "level": 19},
        {"name": "zstd_dict", "level": 19, "dictionary_bytes": 4096},
        {"name": "zstd_dict", "level": 19, "dictionary_bytes": 16384},
    ],
    "audio": [{"name": "opus", "bitrate": 64000}],
    # Image (from 2026-11-14, evaluator 532007a): only the contract-targeted jpeg/webp/avif/jxl.
    # Fixed qualities cannot meet PSNR 30 / SSIM 0.95 on 99% of images; lossless profiles are
    # 1.5-5x larger and never the cheapest at target (targeted webp/jxl already fall back to
    # lossless when an image needs it). See docs/image-coco/PROBE.md.
    # Earlier image configs used only {"name": "jxl", "distance": 0}.
    "image": [{"name": n, "target": "contract"} for n in ("jpeg", "webp", "avif", "jxl")],
}
# 5G NR codes data payloads of this size (68 kbit-1 Mbit) with LDPC; polar is control-only.
MEDIA = ("audio", "image")
# The configurations that can win a cell: the smallest payload without shared
# state (short sessions) and with the best-amortized dictionary (long sessions).
# Larger dictionaries / raw serializations were measured to be dominated.
LEAN = {
    "structured": [SOURCES["structured"][0], SOURCES["structured"][2]],
    "text": [SOURCES["text"][1], SOURCES["text"][3]],
    "audio": SOURCES["audio"],
    "image": SOURCES["image"],
}

FECS = (
    [{"name": "rs", "parity": p} for p in (32, 64, 128)]
    + [{"name": "ldpc5g", "k": k, "rate": r, "iterations": 50} for k in (256, 1024) for r in (1 / 3, 0.5, 0.75)]
    + [{"name": "polar5g", "k": k, "rate": r, "list_size": 8} for k in (256, 512) for r in (0.5, 0.75)]
    + [{"name": "conv", "k": k} for k in (256, 1024)]
)
TRANSMISSIONS = [("bpsk", 1), ("bpsk", 3), ("16qam", 1), ("64qam", 1), ("256qam", 1)]

# Candidate link-adaptation grid: (code rate, bits per QAM symbol) spanning
# 0.05 to 3.6 information bits per real channel use.
PHY_GRID = (
    [(r, 1) for r in (1 / 20, 1 / 16, 1 / 12, 1 / 10, 1 / 8, 1 / 6, 1 / 5, 1 / 4, 1 / 3, 0.4, 0.5, 0.6, 0.7, 0.8)]
    + [(r, 4) for r in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9)]
    + [(r, 6) for r in (0.6, 0.7, 0.8, 0.9)]
    + [(r, 8) for r in (0.7, 0.8, 0.9)]
)
DIVERSITY = [(r, 1, b) for b in (2, 4) for r in (1 / 8, 1 / 4, 1 / 3, 1 / 2)]
PRIORS = [0, 2000, 8000, -1]


def baseline_profiles(modality, quick, quantized=False):
    sources = LEAN[modality] if quick else SOURCES[modality]
    if quantized:
        # With contract tolerances every baseline is offered the same numeric allowance
        # (sembench's quantize: grid step = tolerance), as the evaluator's presets do.
        sources = sources + [dict(s, quantize=True) for s in sources]
    # 5G NR uses polar codes only for short control messages (<= 1706 bits), never for
    # data payloads; for images (~1 Mbit) a polar5g baseline is neither realistic nor
    # computable with the upstream decoder (about 20 s per message).
    fecs = [f for f in FECS if modality not in MEDIA or f["name"] != "polar5g"]
    out = []
    for source in sources:
        for fec in fecs:
            for mod, rep in TRANSMISSIONS:
                cfg = {"source": source, "fec": fec, "repetitions": rep, "framing": "whole"}
                if mod != "bpsk":
                    cfg["modulation"] = mod
                out.append(
                    {
                        "id": f"{modality}-{source['name']}-{fec['name']}-" + digest(cfg)[:10],
                        "family": fec["name"],
                        "role": "baseline",
                        "factory": "sembench.baseline:Factory",
                        "modalities": [modality],
                        "settings": cfg,
                        "upstream_reference": "https://nvlabs.github.io/sionna/phy/index.html",
                    }
                )
    return out


def candidate_profiles(modality, radio=False):
    out = []
    for prior in PRIORS if modality in ("structured", "text") else [-1]:
        for item in PHY_GRID + DIVERSITY:
            r, m, b = (*item, 1)[:3]
            phy = {"r": round(r, 4), "m": m}
            if b > 1:
                phy["b"] = b
            if radio:
                phy["cx"] = 1
            settings = {"prior": prior, "phy": phy}
            if prior == 0:
                settings["skeletons"] = 0
            out.append(
                {
                    "id": f"semcom{'-cx' if radio else ''}-{modality}-p{prior}-r{phy['r']}-m{m}-b{b}",
                    "family": "semcom",
                    "role": "candidate",
                    "factory": "semcom.sembench_adapter:Factory",
                    "modalities": [modality],
                    "settings": settings,
                    "code_artifacts": [str(ROOT / "semcom")],
                }
            )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modality", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--quick", action="store_true", help="only the non-dominated baseline source codecs")
    ap.add_argument("--extra", action="store_true", help="only the follow-up deeper-ladder channels")
    ap.add_argument("--campaign", help="campaign id (default semcom-dev-<modality>)")
    ap.add_argument("--population", help="declared population definition")
    ap.add_argument("--custody", help="independent_test_custody_reference: who holds the final data")
    ap.add_argument("--planned-final", type=int, help="claims.planned_final_groups: size of the planned final run")
    ap.add_argument("--contract", help="JSON file replacing this modality's contract")
    ap.add_argument("--channels", help="comma-separated channel ids to keep (default: all)")
    ap.add_argument(
        "--radio",
        action="store_true",
        help="continuous-symbol channels only (no bit-level BSC/burst), candidate does its own modulation",
    )
    a = ap.parse_args()
    cfg = make("balanced")
    cfg["campaign"] = a.campaign or f"semcom-dev-{a.modality}"
    if a.population:
        cfg["population_definition"] = a.population
    cfg["description"] = "semcom development protocol: strong non-turbo conventional grid, generic + cellular/wifi/iot links"
    chans = EXTRA_CHANNELS if a.extra else CHANNELS
    cfg["channels"] = [c for c in chans if not a.radio or c.get("name") not in ("bsc", "burst", "erasure")]
    quantized = False
    if a.contract:
        cfg["contracts"][a.modality] = json.loads(Path(a.contract).read_text())
        quantized = bool(cfg["contracts"][a.modality].get("absolute_tolerances"))
    if a.channels:
        keep = a.channels.split(",")
        missing = set(keep) - {c["id"] for c in cfg["channels"]}
        if missing:
            raise SystemExit(f"unknown channels: {sorted(missing)}")
        cfg["channels"] = [c for c in cfg["channels"] if c["id"] in keep]
    cfg["profiles"] = baseline_profiles(a.modality, a.quick, quantized) + candidate_profiles(a.modality, a.radio)
    cfg["calibration_seeds"] = [101]
    cfg["test_seeds"] = [201]
    cfg["budgets"] = [1e9]
    cfg["session_lengths"] = [1, 100, 10000]
    cfg["claims"]["required_families"] = ["rs", "ldpc5g", "conv"] + (["polar5g"] if a.modality not in MEDIA else [])
    cfg["claims"]["require_learned_baselines"] = []
    cfg["claims"]["noninferiority_margin"] = 0.02
    if a.custody:
        cfg["independent_test_custody_reference"] = a.custody
    if a.planned_final:
        cfg["claims"]["planned_final_groups"] = a.planned_final
    cfg["profile_timeout_seconds"] = 86400
    cfg.pop("links", None)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(json.dumps(cfg, indent=1))
    n = {r: sum(p["role"] == r for p in cfg["profiles"]) for r in ("baseline", "candidate")}
    print(a.output, n, len(cfg["channels"]), "channels")


if __name__ == "__main__":
    main()
