"""Kept for the record: how the finals before text attempt 3 were run and merged (evaluator 2a7e2cb and 4096cf7). Does not run on evaluator ee4e891.

Official sembench calibrate / seal / test / report, with profiles run in parallel.

Only `sembench.runner.execute` is replaced, by a process-pool version with the same
contract (same per-profile worker code, same observations.jsonl / summary.json /
FAILED.json outputs, rows in profile order). Calibration selection, sealing,
the one-use final ledger, frozen-state checks and the claim assessment are the
evaluator's own code, unchanged.

python tools/official.py calibrate --config C --train T --data CAL --track text --output runs/cal [--workers 8]
python tools/official.py seal --selection runs/cal/selection.json --final F --output runs/sealed
python tools/official.py test --plan runs/sealed/plan.json --output runs/final [--workers 8]
python tools/official.py report runs/final --plan runs/sealed/plan.json --doctor runs/qualification.json

Sharding across machines (identical environments, verified by snapshot):
python tools/official.py shard --config C --train T --data CAL --track text --shard 0/4 --output runs/cal-s0
python tools/official.py calibrate --config C --train T --data CAL --track text --merge runs/cal-s0,... --output runs/cal
python tools/official.py test --plan P --output runs/final --merge runs/fin-s0,...   (consumes the ledger, then
    waits for the final shards; each refuses to start before the ledger is spent)
python tools/official.py shard --plan P --shard 0/4 --output runs/fin-s0
"""

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MPLBACKEND", "Agg")
ROOT = Path(__file__).resolve().parents[1]
EVAL = Path(os.environ.get("SEMBENCH_SRC", "/home/developer/Projects/semantic-communication-evaluation/src"))
sys.path[:0] = [str(ROOT), str(EVAL)]

WORKERS = os.cpu_count()
SHARD = None  # (index, count): run only this share of the profiles
MERGE = None  # shard output directories to merge instead of running


def _one(request):
    import warnings

    warnings.filterwarnings("ignore")
    from sembench.experiment import run_profile

    return run_profile(request)


def parallel_execute(config, train, data, out, track, phase, allowed=None, states=None):
    from sembench.core import MODALITIES, canonical, digest, filehash, write_json
    from sembench.protocol import snapshot
    from sembench.statistics import summarize

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "observations.jsonl"
    if raw.exists():
        raise FileExistsError(f"refusing to overwrite {raw}")
    initial = snapshot(config)
    # (resume: finished profiles are read back from out/parts below)
    hashes = {str(p): filehash(p) for p in (train, data)}
    modalities = MODALITIES if track == "mixed" else (track,)
    selected = [p for p in config["profiles"] if allowed is None or p["id"] in allowed]
    selected = [p for p in selected if set(p.get("modalities", MODALITIES)) & set(modalities)]
    requests = [
        {
            "config": config,
            "profile": p,
            "train": str(Path(train).resolve()),
            "data": str(Path(data).resolve()),
            "phase": phase,
            "track": track,
            "artifact_dir": str((out / "states").resolve()),
            "states": states,
        }
        for p in selected
    ]
    if MERGE:
        return merge_shards(config, requests, out, raw, phase)
    if SHARD:
        # Slow families spread evenly: order by family, then deal round-robin.
        requests.sort(key=lambda r: (r["profile"]["family"], r["profile"]["id"]))
        requests = requests[SHARD[0] :: SHARD[1]]
    print(f"{phase}: {len(requests)} profiles on {WORKERS} workers", flush=True)
    results = {}
    # Each finished profile is kept, so a lost machine resumes where it stopped.
    parts = out / "parts"
    if True:
        parts.mkdir(exist_ok=True)
        for r in requests:
            f = parts / (digest(r["profile"]["id"]) + ".jsonl")
            if f.exists():
                results[r["profile"]["id"]] = [json.loads(x) for x in f.read_text().splitlines()]
    todo = [r for r in requests if r["profile"]["id"] not in results]
    if True:  # a state left by an interrupted profile would block its exclusive re-creation
        for r in todo:
            for m in modalities:
                (out / "states" / (digest([r["profile"]["id"], m]) + ".bin")).unlink(missing_ok=True)
    # One fresh process per profile, like the evaluator's subprocess isolation.
    with ProcessPoolExecutor(WORKERS, max_tasks_per_child=1) as pool:
        futures = {pool.submit(_one, r): r["profile"]["id"] for r in todo}
        for i, f in enumerate(as_completed(futures)):
            pid = futures[f]
            try:
                results[pid] = f.result()
                if True:
                    tmp = parts / (digest(pid) + ".tmp")
                    tmp.write_bytes(b"".join(canonical(row) + b"\n" for row in results[pid]))
                    tmp.rename(parts / (digest(pid) + ".jsonl"))
            except Exception as e:
                write_json(
                    out / "FAILED.json",
                    {"failures": [{"profile": pid, "exception": f"{type(e).__name__}: {e}"}],
                     "status": "INVALID; no winners may be claimed"},
                )
                raise RuntimeError(f"profile failed; benchmark invalid, see {out / 'FAILED.json'}") from e
            if i % 10 == 0:
                print(f"[{i + 1}/{len(todo)}] {pid}", flush=True)
    if any(filehash(p) != h for p, h in hashes.items()):
        raise RuntimeError("input manifests changed DURING run")
    if snapshot(config) != initial:
        raise RuntimeError("implementation/environment changed DURING run; discard and rerun")
    with raw.open("wb") as sink:
        for r in requests:
            sink.writelines(canonical(row) + b"\n" for row in results[r["profile"]["id"]])
    from sembench.statistics import load_observations

    rows = load_observations(raw)  # the evaluator's own compact records
    if not rows:
        raise ValueError("no observations produced")
    write_json(out / "summary.json", summarize(rows, config["claims"].get("alpha", 0.05)))
    if SHARD:
        write_json(out / "shard.json", {"snapshot": initial, "shard": list(SHARD), "profiles": [r["profile"]["id"] for r in requests]})
    return rows


def merge_shards(config, requests, out, raw, phase):
    """Rows of shard runs, verified: same environment, every profile exactly once."""
    import time

    from sembench.core import canonical, write_json
    from sembench.protocol import snapshot
    from sembench.statistics import summarize

    here = snapshot(config)
    dirs = [Path(d) for d in MERGE]
    while phase == "final" and not all((d / "shard.json").exists() for d in dirs):
        time.sleep(60)  # final shards start only after the ledger above was spent
    import tempfile

    from sembench.core import digest

    seen = {}
    with tempfile.TemporaryDirectory(dir=out) as td:
        handles = {}
        for d in dirs:
            meta = json.loads((d / "shard.json").read_text())
            if meta["snapshot"] != here:
                raise RuntimeError(f"shard {d} ran in a different code/environment snapshot")
            with (d / "observations.jsonl").open("rb") as f:  # streamed: one copy in memory at most
                for line in f:
                    row = json.loads(line)
                    if row["phase"] != phase:
                        raise RuntimeError(f"shard {d} has {row['phase']} rows")
                    pid = row["profile"]
                    if seen.setdefault(pid, str(d)) != str(d):
                        raise RuntimeError(f"profile {pid} ran in several shards")
                    if pid not in handles:
                        handles[pid] = open(Path(td) / (digest(pid) + ".jsonl"), "wb")
                    handles[pid].write(canonical(row) + b"\n")
        for h in handles.values():
            h.close()
        wanted = {r["profile"]["id"] for r in requests}
        if set(seen) != wanted:
            raise RuntimeError(f"shards miss {sorted(wanted - set(seen))[:5]} or add {sorted(set(seen) - wanted)[:5]}")
        with raw.open("wb") as sink:
            for r in requests:
                with open(Path(td) / (digest(r["profile"]["id"]) + ".jsonl"), "rb") as f:
                    for line in f:
                        sink.write(line)
    rows = []
    with raw.open("rb") as f:
        for line in f:
            rows.append(json.loads(line))
    write_json(out / "summary.json", summarize(rows, config["claims"].get("alpha", 0.05)))
    write_json(out / "merged_shards.json", {"shards": [str(d) for d in dirs]})
    return rows


def shard_final(plan_path, out):
    """One share of the final test of a sealed plan; only after the ledger is spent."""
    from sembench.core import digest, load_json
    from sembench.protocol import validate

    plan = load_json(plan_path)
    recorded = plan.pop("sha256")
    if digest(plan) != recorded:
        raise ValueError("sealed plan was edited")
    if not (Path(plan_path).parent / "FINAL_TEST_SPENT.json").exists():
        raise RuntimeError("final-test ledger not spent yet: start the main `test` first")
    lock = plan["selection"]
    cfg = validate(lock["config"])
    from sembench.statistics import frozen_profiles

    allowed = frozen_profiles(lock)  # cheapest-at-target and size-matched choices
    return parallel_execute(cfg, lock["train_path"], plan["final_path"], out, lock["track"], "final", allowed, lock["states"])


def finish_test(plan_path, out):
    """Complete a final test whose ledger is already spent, from its finished shards.

    Same checks as `runner.test`, except the ledger must already be spent (it is
    never re-spent). Shard rows are merged by streaming, keeping one copy in memory,
    then summary.json and provenance.json are written exactly as `runner.test` does.
    """
    import tempfile

    from sembench.core import canonical, digest, filehash, load_json, write_json
    from sembench.data import audit
    from sembench.protocol import snapshot, validate
    from sembench.statistics import frozen_profiles, summarize

    plan = load_json(plan_path)
    recorded = plan.pop("sha256")
    if digest(plan) != recorded:
        raise ValueError("sealed plan was edited")
    if not (Path(plan_path).parent / "FINAL_TEST_SPENT.json").exists():
        raise RuntimeError("ledger not spent: use `test`, which spends it before running")
    lock = plan["selection"]
    cfg = validate(lock["config"])
    here = snapshot(cfg)
    if here != lock["snapshot"]:
        raise ValueError("implementation or environment changed after sealing")
    if filehash(plan["final_path"]) != plan["final_sha256"]:
        raise ValueError("final manifest changed")
    audit_now = audit({"train": lock["train_path"], "calibration": lock["calibration_path"], "final": plan["final_path"]})
    if audit_now != plan["split_audit"]:
        raise ValueError("data changed since sealing")
    for per_modality in lock["states"].values():
        for state in per_modality.values():
            if filehash(state["path"]) != state["sha256"]:
                raise ValueError("frozen state artifact changed")
    allowed = frozen_profiles(lock)
    order = [p["id"] for p in cfg["profiles"] if p["id"] in allowed]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "observations.jsonl"
    if raw.exists():
        raw.rename(out / "observations.partial-from-crashed-merge.jsonl")
    seen = {}
    with tempfile.TemporaryDirectory(dir=out) as td:
        handles = {}
        for d in map(Path, MERGE):
            if json.loads((d / "shard.json").read_text())["snapshot"] != here:
                raise RuntimeError(f"shard {d} ran in a different snapshot")
            with (d / "observations.jsonl").open("rb") as f:
                for line in f:
                    row = json.loads(line)
                    if row["phase"] != "final":
                        raise RuntimeError(f"shard {d} has {row['phase']} rows")
                    pid = row["profile"]
                    if seen.setdefault(pid, str(d)) != str(d):
                        raise RuntimeError(f"profile {pid} in several shards")
                    if pid not in handles:
                        handles[pid] = open(Path(td) / (digest(pid) + ".jsonl"), "wb")
                    handles[pid].write(canonical(row) + b"\n")
        for h in handles.values():
            h.close()
        if set(seen) != set(order):
            raise RuntimeError(f"shards miss {sorted(set(order) - set(seen))[:5]} or add {sorted(set(seen) - set(order))[:5]}")
        with raw.open("wb") as sink:
            for pid in order:
                with open(Path(td) / (digest(pid) + ".jsonl"), "rb") as f:
                    for line in f:
                        sink.write(line)
    rows = []
    with raw.open("rb") as f:
        for line in f:
            rows.append(json.loads(line))
    write_json(out / "summary.json", summarize(rows, cfg["claims"].get("alpha", 0.05)))
    del rows
    write_json(out / "provenance.json", {
        "plan_sha256": recorded,
        "plan": str(Path(plan_path).resolve()),
        "data_audit": audit_now,
        "snapshot": lock["snapshot"],
        "track": lock["track"],
        "observations_sha256": filehash(raw),
        "status": "FINAL HOLDOUT SPENT",
    })
    write_json(out / "merged_shards.json", {
        "shards": list(MERGE),
        "note": "The first merge ran out of memory after the ledger was spent; rows were merged again "
                "from the same completed shards by tools/official.py finish (no final trial was re-run).",
    })


def main():
    import sembench.runner as runner

    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["calibrate", "seal", "test", "report", "shard", "finish"])
    ap.add_argument("run", nargs="?")
    for flag in ("config", "train", "data", "track", "output", "selection", "final", "plan", "doctor"):
        ap.add_argument("--" + flag)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--shard", help="i/n")
    ap.add_argument("--merge", help="comma-separated shard output directories")
    a = ap.parse_args()
    global SHARD, MERGE
    WORKERS = a.workers
    if a.shard:
        SHARD = tuple(int(x) for x in a.shard.split("/"))
    if a.merge:
        MERGE = a.merge.split(",")
    runner.execute = parallel_execute
    if a.cmd == "finish":
        finish_test(a.plan, a.output)
    elif a.cmd == "shard":
        if a.plan:
            shard_final(a.plan, a.output)
        else:
            from sembench.core import load_json
            from sembench.protocol import validate

            parallel_execute(validate(load_json(a.config)), a.train, a.data, a.output, a.track, "calibration")
    elif a.cmd == "calibrate":
        runner.calibrate(a.config, a.train, a.data, a.output, a.track)
    elif a.cmd == "seal":
        print(runner.seal(a.selection, a.final, a.output))
    elif a.cmd == "test":
        runner.test(a.plan, a.output)
    else:
        sys.argv = ["sembench", "report", a.run] + (["--plan", a.plan] if a.plan else []) + (
            ["--doctor", a.doctor] if a.doctor else []
        )
        from sembench.cli import main as cli

        cli()


if __name__ == "__main__":
    main()
