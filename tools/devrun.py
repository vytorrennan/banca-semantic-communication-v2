"""Parallel development runs on top of the sembench evaluator's own experiment code.

Each profile runs through `sembench.experiment.run_profile` (identical trials,
channels and accounting to `sembench develop`), in a process pool, resumably.
Analysis reuses sembench's summary, calibration rule and claim assessment.

python tools/devrun.py run --config C --train T --data D --track text --output runs/x [--limit 200] [--workers 4] [--only REGEX]
python tools/devrun.py analyze --config C --output runs/x [--calibration runs/y]
"""

import argparse
import json
import os
import re
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
ROOT = Path(__file__).resolve().parents[1]
EVAL = Path(os.environ.get("SEMBENCH_SRC", "/home/developer/Projects/semantic-communication-evaluation/src"))
sys.path[:0] = [str(ROOT), str(EVAL)]


def subset(manifest, limit, out):
    lines = Path(manifest).read_text().splitlines()
    if limit:
        lines = lines[:limit]
    base = Path(manifest).resolve().parent
    rows = []
    for line in lines:
        r = json.loads(line)
        if "path" in r:
            r["path"] = str((base / r["path"]).resolve())
        rows.append(json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
    out.write_text("\n".join(rows) + "\n")
    return out


def work(request, dest):
    import warnings

    warnings.filterwarnings("ignore")
    from sembench.experiment import run_profile

    try:
        rows = run_profile(request)
    except Exception:
        return request["profile"]["id"], traceback.format_exc()
    tmp = Path(str(dest) + ".tmp")
    tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
    tmp.rename(dest)
    return request["profile"]["id"], None


def run(a):
    cfg = json.loads(Path(a.config).read_text())
    out = Path(a.output)
    (out / "rows").mkdir(parents=True, exist_ok=True)
    (out / "states").mkdir(exist_ok=True)
    train = subset(a.train, 0, out / "train.jsonl")
    data = subset(a.data, a.limit, out / "data.jsonl")
    (out / "config.json").write_text(json.dumps(cfg))
    jobs = []
    for p in cfg["profiles"]:
        if a.track not in p.get("modalities", [a.track]):
            continue
        if a.only and not re.search(a.only, p["id"]):
            continue
        dest = out / "rows" / (re.sub(r"[^A-Za-z0-9_.-]", "_", p["id"]) + ".jsonl")
        if dest.exists():
            continue
        req = {
            "config": cfg,
            "profile": p,
            "train": str(train.resolve()),
            "data": str(data.resolve()),
            "phase": "calibration",
            "track": a.track,
            "artifact_dir": str((out / "states").resolve()),
            "states": None,
        }
        jobs.append((req, dest))
    # Slowest families first keeps the pool busy at the end.
    jobs.sort(key=lambda j: {"polar5g": 0, "conv": 1, "ldpc5g": 2}.get(j[0]["profile"]["family"], 3))
    print(f"{len(jobs)} profiles to run", flush=True)
    failed = 0
    with ProcessPoolExecutor(a.workers) as pool:
        futures = [pool.submit(work, *j) for j in jobs]
        for i, f in enumerate(as_completed(futures)):
            pid, err = f.result()
            if err:
                failed += 1
                print(f"FAILED {pid}\n{err[-2000:]}", flush=True)
            elif i % 10 == 0:
                print(f"[{i + 1}/{len(jobs)}] {pid}", flush=True)
    print("done, failures:", failed)


def load_rows(out):
    rows = []
    for f in sorted(Path(out).glob("rows/*.jsonl")):
        rows += [json.loads(line) for line in f.read_text().splitlines()]
    return rows


def select(summary, cfg, modalities):
    """The evaluator's calibration rule (runner.calibrate), applied to a summary."""
    policies = []
    roles = {p["id"]: p["role"] for p in cfg["profiles"]}
    for modality in modalities:
        for condition in cfg["channels"]:
            cells = [r for r in summary if r["modality"] == modality and r["condition"] == condition["id"]]
            for family in sorted({r["family"] for r in cells}):
                cands = [r for r in cells if r["family"] == family and r["clean_failures"] == 0]
                if not cands:
                    continue
                for session in cfg["session_lengths"]:
                    for budget in cfg["budgets"]:
                        cost = lambda r: r["uses_mean"] + r["state_bits"] / session  # noqa: E731
                        feasible = [r for r in cands if cost(r) <= budget]
                        pool = feasible or cands
                        ok = [r for r in feasible if r["success"] >= cfg["claims"]["target_success"]]
                        if ok:
                            w = min(ok, key=lambda r: (cost(r), -r["success"], r["profile"]))
                        else:
                            w = min(pool, key=lambda r: (-r["success"], cost(r), r["profile"]))
                        policies.append(
                            {
                                "family": family,
                                "modality": modality,
                                "condition": condition["id"],
                                "session": session,
                                "budget": budget,
                                "profile": w["profile"],
                                "calibration_target_met": bool(ok),
                                "role": roles[w["profile"]],
                                "_success": w["success"],
                                "_cost": cost(w),
                            }
                        )
    return policies


def analyze(a):
    from sembench.report import assess
    from sembench.statistics import summarize

    out = Path(a.output)
    cfg = json.loads((out / "config.json").read_text())
    rows = load_rows(out)
    modalities = sorted({r["modality"] for r in rows})
    track = modalities[0]
    present = {r["profile"] for r in rows}
    cfg["profiles"] = [p for p in cfg["profiles"] if p["id"] in present]
    calib_rows = load_rows(a.calibration) if a.calibration else rows
    policies = select(summarize(calib_rows), cfg, modalities)
    plan = {"selection": {"config": cfg, "selection": policies, "track": track, "snapshot": {"environment": None}}}
    test_rows = [r for r in rows if r["profile"] in {p["profile"] for p in policies}]
    for r in test_rows:
        r["phase"] = "final"
    result = assess(test_rows, plan, None)
    summary = {(r["profile"], r["condition"]): r for r in summarize(test_rows)}
    # Per condition table at each session length.
    fams = sorted({p["family"] for p in policies})
    lines = []
    for session in cfg["session_lengths"]:
        lines.append(f"\n=== {track} session={session}: success% / mean uses (incl. state) per family ===")
        lines.append(f"{'condition':18s}" + "".join(f"{f:>18s}" for f in fams))
        for c in cfg["channels"]:
            cell = ""
            for f in fams:
                p = next((p for p in policies if p["family"] == f and p["condition"] == c["id"] and p["session"] == session), None)
                if p is None:
                    cell += f"{'-':>18s}"
                    continue
                s = summary[(p["profile"], c["id"])]
                cost = s["uses_mean"] + s["state_bits"] / session
                cell += f"{100 * s['success']:7.1f}%/{cost:9.0f}"
            lines.append(f"{c['id']:18s}" + cell)
    # Descriptive view (point estimates): which cells are really worse or bigger.
    lines.append("\n=== descriptive: per competitor, cells where candidate is worse (>1pt) / bigger / better (>=2pt) ===")
    cand = [f for f in fams if any(p["family"] == f and p["role"] == "candidate" for p in policies)]
    for session in cfg["session_lengths"]:
        for f in fams:
            if f in cand:
                continue
            worse, bigger, better, target = [], [], [], []
            for c in cfg["channels"]:
                pc = next((p for p in policies if p["family"] == cand[0] and p["condition"] == c["id"] and p["session"] == session), None)
                pb = next((p for p in policies if p["family"] == f and p["condition"] == c["id"] and p["session"] == session), None)
                if not pc or not pb:
                    continue
                sc, sb = summary[(pc["profile"], c["id"])], summary[(pb["profile"], c["id"])]
                cc = sc["uses_mean"] + sc["state_bits"] / session
                cb = sb["uses_mean"] + sb["state_bits"] / session
                if sc["success"] < sb["success"] - 0.01:
                    worse.append(c["id"])
                if cc > cb:
                    (bigger if pb["calibration_target_met"] else target).append(f"{c['id']}({cc / cb:.2f}x)")
                if sc["success"] >= sb["success"] + 0.02:
                    better.append(c["id"])
            lines.append(
                f"vs {f:8s} session={session:<6} worse={worse} bigger_where_baseline_meets_target={bigger} "
                f"bigger_where_target_unmet={target} better_in={len(better)}"
            )
    lines.append("\n=== robustness claim (evaluator logic) ===")
    for r in result["robustness"]:
        lines.append(
            f"vs {r['baseline']:8s} session={r['session']:<6} supported={r['supported']!s:5s} "
            f"worse_or_bigger_in={r['worse_or_bigger_in']} better_in={len(r['significantly_better_in'])}"
        )
    cells = []
    for p in policies:
        s_ = summary.get((p["profile"], p["condition"]))
        if s_ is None:
            continue
        cells.append(
            {
                "session": p["session"],
                "condition": p["condition"],
                "family": p["family"],
                "role": p["role"],
                "profile": p["profile"],
                "target_met": p["calibration_target_met"],
                "success": s_["success"],
                "uses": s_["uses_mean"],
                "state_bits": s_["state_bits"],
                "cost": s_["uses_mean"] + s_["state_bits"] / p["session"],
                "silent_errors": s_["silent_errors"],
                "latency_p95_ms": s_["latency_ms_p95"],
            }
        )
    (out / "cells.json").write_text(json.dumps(cells, indent=1))
    text = "\n".join(lines)
    print(text)
    (out / "analysis.txt").write_text(text)
    (out / "assessment.json").write_text(json.dumps({k: v for k, v in result.items() if k != "comparisons"}, indent=1, default=str))
    (out / "policies.json").write_text(json.dumps(policies, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--config", required=True)
    r.add_argument("--train", required=True)
    r.add_argument("--data", required=True)
    r.add_argument("--track", required=True)
    r.add_argument("--output", required=True)
    r.add_argument("--limit", type=int, default=0)
    r.add_argument("--workers", type=int, default=os.cpu_count())
    r.add_argument("--only")
    s = sub.add_parser("analyze")
    s.add_argument("--output", required=True)
    s.add_argument("--calibration")
    a = ap.parse_args()
    run(a) if a.cmd == "run" else analyze(a)


if __name__ == "__main__":
    main()
