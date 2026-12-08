"""Merge development runs (e.g. a follow-up round of deeper channels) into one directory.

python tools/merge_runs.py runs/text-all runs/text runs/text-extra
"""

import json
import shutil
import sys
from pathlib import Path


def main():
    dst, *srcs = map(Path, sys.argv[1:])
    (dst / "rows").mkdir(parents=True, exist_ok=True)
    cfg = None
    for i, src in enumerate(srcs):
        c = json.loads((src / "config.json").read_text())
        if cfg is None:
            cfg = c
        else:
            ids = {ch["id"] for ch in cfg["channels"]}
            cfg["channels"] += [ch for ch in c["channels"] if ch["id"] not in ids]
            known = {p["id"] for p in cfg["profiles"]}
            cfg["profiles"] += [p for p in c["profiles"] if p["id"] not in known]
        for f in (src / "rows").glob("*.jsonl"):
            shutil.copy(f, dst / "rows" / f"{f.stem}__{i}.jsonl")
    (dst / "config.json").write_text(json.dumps(cfg))
    print(dst, len(list((dst / "rows").glob("*.jsonl"))), "row files,", len(cfg["channels"]), "channels")


if __name__ == "__main__":
    main()
