"""Pre-check: encode every image of a manifest with the evaluator's four contract-targeted codecs.

Catches exceptions and reports only which images fail (id, codec, exception type); it prints no
image content, size or metric. With --pass-fail-only it prints a single line, PASS or FAIL, so a
custodian can check a held-out manifest without revealing anything about it.

python tools/precheck_images.py --config configs/official-image-coco.json MANIFEST [MANIFEST ...]
    [--shard i/n] [--workers 8] [--pass-fail-only]
"""

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

EVAL = Path(os.environ.get("SEMBENCH_SRC", "/home/developer/Projects/semantic-communication-evaluation/src"))
sys.path.insert(0, str(EVAL))

CODECS = ("jpeg", "webp", "avif", "jxl")


def check(job):
    record, contract = job
    import numpy as np
    from PIL import Image

    from sembench.sources import Source

    failures = []
    try:
        img = np.asarray(Image.open(record["path"]).convert("RGB"))
    except Exception as e:  # noqa: BLE001
        return [(record["id"], "load", type(e).__name__)]
    for codec in CODECS:
        try:
            Source("image", {"name": codec, "target": "contract"}, contract=contract).serialize(img)
        except Exception as e:  # noqa: BLE001
            failures.append((record["id"], codec, type(e).__name__))
    return failures


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("manifests", nargs="+")
    ap.add_argument("--config", required=True)
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--pass-fail-only", action="store_true")
    a = ap.parse_args()
    contract = json.load(open(a.config))["contracts"]["image"]
    index, count = map(int, a.shard.split("/"))
    records = [json.loads(line) for m in a.manifests for line in open(m) if line.strip()]
    records = [r for i, r in enumerate(records) if i % count == index]
    with ProcessPoolExecutor(a.workers) as pool:
        failures = [f for fs in pool.map(check, [(r, contract) for r in records], chunksize=4) for f in fs]
    if a.pass_fail_only:
        print("PASS" if not failures else "FAIL")
        return
    for f in failures:
        print("FAIL", *f)
    print(f"checked {len(records)} images x {len(CODECS)} codecs: {len(failures)} failure(s)")


if __name__ == "__main__":
    main()
