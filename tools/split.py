"""Group-disjoint split like `sembench split`, with configurable fractions.

The evaluator's split fixes 50/15/15/20. A claim needs >= ~500 final groups per data
type (`sembench power`), so smaller corpora need a larger final share. Deduplication,
grouping, ordering (seeded or chronological) and the audit are the evaluator's own.

python tools/split.py MANIFEST OUTDIR --final 0.35 --calibration 0.15 --development 0.1 [--chronological]
"""

import argparse
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, os.environ.get("SEMBENCH_SRC", "/home/developer/Projects/semantic-communication-evaluation/src"))
from sembench.core import canonical, seed, write_json  # noqa: E402
from sembench.data import audit, read_manifest  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest")
    ap.add_argument("outdir")
    ap.add_argument("--final", type=float, required=True)
    ap.add_argument("--calibration", type=float, default=0.15)
    ap.add_argument("--development", type=float, default=0.10)
    ap.add_argument("--chronological", action="store_true")
    ap.add_argument("--seed", type=int, default=739)
    ap.add_argument(
        "--one-per-group",
        action="store_true",
        help="calibration/final keep one (seeded) record per group: the claim uses one sentinel per group",
    )
    ap.add_argument("--exclude", action="append", default=[], help="manifest whose groups are spent: never reused")
    ap.add_argument(
        "--not-final",
        action="append",
        default=[],
        help="manifest whose groups may go to any split except final (used in earlier development or calibration)",
    )
    a = ap.parse_args()
    source = Path(a.manifest).resolve()
    out = Path(a.outdir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    rows = read_manifest(source, load=False)
    unique = {}
    for r in rows:
        unique.setdefault((r["modality"], r["contenthash"]), r)
    spent = set()
    for path in a.exclude:
        spent |= {r["group"] for r in read_manifest(path, load=False, verify=False)}
    groups = {}
    for r in unique.values():
        if r["group"] in spent:
            continue
        groups.setdefault(r["group"], []).append(r)
    if a.chronological:
        keys = sorted(groups, key=lambda k: min(r["timestamp"] for r in groups[k]))
    else:
        keys = sorted(groups, key=lambda k: seed(a.seed, k))
    # chronological order: train, calibration, development, final (latest data last)
    edges = [1 - a.final - a.development - a.calibration, 1 - a.final - a.development, 1 - a.final]
    buckets = {k: [] for k in ("train", "calibration", "development", "final")}
    blocked = set()
    for path in a.not_final:
        blocked |= {r["group"] for r in read_manifest(path, load=False, verify=False)}
    # Final comes from the last eligible groups; the rest fill the other splits in order.
    size = len(keys) - int(np.ceil(edges[2] * len(keys)))
    eligible = [k for k in keys if k not in blocked]
    if size > len(eligible):
        raise SystemExit(f"final needs {size} groups, only {len(eligible)} are eligible")
    final = set(eligible[len(eligible) - size :])
    keys = [k for k in keys if k not in final] + [k for k in keys if k in final]
    for i, k in enumerate(keys):
        f = i / len(keys)
        sp = "train" if f < edges[0] else "calibration" if f < edges[1] else "development" if f < edges[2] else "final"
        members = groups[k]
        if a.one_per_group and sp in ("calibration", "final"):
            members = [min(members, key=lambda r: seed(a.seed, "member", r["id"]))]
        for original in members:
            r = {key: v for key, v in original.items() if key != "contenthash"}
            if "path" in r:
                r["path"] = str((source.parent / r["path"]).resolve())
            buckets[sp].append(r)
    paths = {}
    for sp, rr in buckets.items():
        p = out / f"{sp}.jsonl"
        p.write_bytes(b"".join(canonical(r) + b"\n" for r in rr))
        paths[sp] = str(p)
    report = audit(paths)
    write_json(
        out / "split_audit.json",
        {
            "seed": a.seed,
            "strategy": "chronological" if a.chronological else "group-random",
            "fractions": {"final": a.final, "calibration": a.calibration, "development": a.development},
            "splits": report,
            "deduplicated": len(rows) - len(unique),
            "excluded_spent_groups": len(spent),
            "excluded_from": a.exclude,
            "not_final": a.not_final,
        },
    )
    for sp, rr in buckets.items():
        print(sp, len(rr), "records", len({r["group"] for r in rr}), "groups")


if __name__ == "__main__":
    main()
