"""Markdown summary of development runs (cells.json written by `devrun.py analyze`).

python tools/results.py runs/text runs/radio-text ... > RESULTS-dev.md
"""

import json
import re
import sys
from pathlib import Path

LADDERS = {
    "AWGN": r"^awgn-(m?\d+)$",
    "BSC": r"^bsc-([\d.]+)$",
    "Cellular": r"^cellular-(m?\d+)$",
    "Wi-Fi": r"^wifi-(m?\d+)$",
    "Erasure": r"^erasure-([\d.]+)$",
    "IoT": r"^iot-(m?\d+)$",
}


def best_conventional(cells):
    base = [c for c in cells if c["role"] == "baseline"]
    met = [c for c in base if c["target_met"]]
    if met:
        return min(met, key=lambda c: c["cost"])
    return min(base, key=lambda c: (-c["success"], c["cost"]))


def table(run, session):
    cells = [c for c in json.loads((Path(run) / "cells.json").read_text()) if c["session"] == session]
    cfg = json.loads((Path(run) / "config.json").read_text())
    rows = []
    for ch in cfg["channels"]:
        here = [c for c in cells if c["condition"] == ch["id"]]
        cand = [c for c in here if c["role"] == "candidate"]
        if not cand or not any(c["role"] == "baseline" for c in here):
            continue
        b, c = best_conventional(here), cand[0]
        rows.append((ch["id"], b, c))
    return rows


def fmt(c):
    return f"{100 * c['success']:.1f}% / {c['cost']:,.0f}"


def main():
    out = []
    for run in sys.argv[1:]:
        name = Path(run).name
        cfg = json.loads((Path(run) / "config.json").read_text())
        for session in cfg["session_lengths"]:
            rows = table(run, session)
            if not rows:
                continue
            out.append(f"\n### {name}, session = {session} messages per provisioned prior\n")
            out.append("| Condition | Best conventional: success / channel uses | semcom: success / channel uses | Uses ratio |")
            out.append("|---|---|---|---:|")
            for cid, b, c in rows:
                fam = b["family"]
                out.append(f"| {cid} | {fmt(b)} ({fam}) | {fmt(c)} | {b['cost'] / c['cost']:.2f}x |")
            out.append("\nNoise tolerance (noisiest level still delivering >= 99%, point estimate):\n")
            out.append("| Ladder | Best conventional | semcom |")
            out.append("|---|---|---|")
            for ladder, pat in LADDERS.items():
                steps = [(cid, b, c) for cid, b, c in rows if re.match(pat, cid)]
                if not steps:
                    continue

                def reach(i):
                    last = "none"
                    for cid, *pair in steps:
                        if pair[i]["success"] < 0.99:
                            break
                        last = cid
                    return last

                out.append(f"| {ladder} | {reach(0)} | {reach(1)} |")
    print("\n".join(out))


if __name__ == "__main__":
    main()
