"""The evaluator's own `develop` and `calibrate`, with profiles run in parallel.

The evaluator runs profiles one at a time and has no sharded calibration, which takes
days on this grid. Only `sembench.runner.execute` is replaced, keeping its contract:
the same worker process per profile, the same fail-fast order and checks (each rank of
profiles finishes before its checkpoint runs, so a stop decides the same thing), and the
same outputs. Finished profiles are kept in out/parts, so a stopped run resumes.

Every other command, including seal, test --shard, merge-shards, check and report, is
`sembench` itself. Never use this for a final test.

python tools/official.py develop --config C --train T --data DEV --track text --output runs/dev --fail-fast [--workers 8]
python tools/official.py calibrate --config C --train T --data CAL --track text --output runs/cal --fail-fast [--workers 8]
"""

import itertools
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MPLBACKEND", "Agg")
ROOT = Path(__file__).resolve().parents[1]
EVAL = Path(os.environ.get("SEMBENCH_SRC", "/home/developer/Projects/semantic-communication-evaluation/src"))
sys.path[:0] = [str(ROOT), str(EVAL)]

WORKERS = int(os.environ.get("SEMBENCH_WORKERS", os.cpu_count()))


def run_one(request_path, result, timeout):
    # The evaluator's worker in its own process, with this repository importable.
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT), str(EVAL)])}
    proc = subprocess.run(
        [sys.executable, "-m", "sembench.worker", str(request_path), str(result)],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-8000:])


def parallel_execute(
    config, train, data, out, track, phase, allowed=None, states=None, conditions=None, checkpoint=None
):
    from sembench.core import MODALITIES, EarlyStop, digest, filehash, write_json
    from sembench.protocol import snapshot
    from sembench.runner import run_rank
    from sembench.statistics import load_observations, summarize

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "observations.jsonl"
    if raw.exists():
        raise FileExistsError(f"refusing to overwrite {raw}")
    initial = snapshot(config)
    hashes = {str(p): filehash(p) for p in (train, data)}
    modalities = MODALITIES if track == "mixed" else (track,)
    selected = [p for p in config["profiles"] if allowed is None or p["id"] in allowed]
    selected = [p for p in selected if set(p.get("modalities", MODALITIES)) & set(modalities)]
    selected.sort(key=run_rank)
    # SEMBENCH_SHARD=i/n: run only every n-th profile (by rank order), with no checks and no
    # selection. A normal run afterwards over the gathered parts does both; see docs/EVALUATION.md.
    shard = os.environ.get("SEMBENCH_SHARD")
    if shard:
        index, count = map(int, shard.split("/"))
        selected = [p for i, p in enumerate(selected) if i % count == index]
    parts = out / "parts"
    parts.mkdir(exist_ok=True)
    timeout = config.get("profile_timeout_seconds", 3600)
    part = lambda p: parts / (digest(p["id"]) + ".jsonl")

    def run(profile):
        # A state left by an interrupted profile would block its exclusive re-creation.
        for m in modalities:
            (out / "states" / (digest([profile["id"], m]) + ".bin")).unlink(missing_ok=True)
        request = parts / (digest(profile["id"]) + ".request.json")
        write_json(
            request,
            {
                "config": config,
                "profile": profile,
                "train": str(Path(train).resolve()),
                "data": str(Path(data).resolve()),
                "phase": phase,
                "track": track,
                "artifact_dir": str((out / "states").resolve()),
                "states": states,
                "conditions": (conditions or {}).get(profile["id"]) if conditions else None,
            },
        )
        tmp = part(profile).with_suffix(".tmp")
        run_one(request, tmp, timeout)
        tmp.rename(part(profile))
        request.unlink()

    finished = []
    alpha = config["claims"].get("alpha", 0.05)
    done = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        for _, group in itertools.groupby(selected, key=run_rank):
            group = list(group)
            futures = {pool.submit(run, p): p["id"] for p in group if not part(p).exists()}
            for f in as_completed(futures):
                try:
                    f.result()
                except Exception as e:
                    for other in futures:
                        other.cancel()
                    write_json(
                        out / "FAILED.json",
                        {
                            "failures": [{"profile": futures[f], "exception": f"{type(e).__name__}: {e}"}],
                            "status": "INVALID; no winners may be claimed",
                        },
                    )
                    raise RuntimeError(f"profile failed; benchmark invalid, see {out / 'FAILED.json'}") from e
                done += 1
                print(f"[{done}] {phase} {futures[f]}", flush=True)
            if any(filehash(p) != h for p, h in hashes.items()):
                raise RuntimeError("input manifests changed DURING run")
            if snapshot(config) != initial:
                raise RuntimeError("implementation/environment changed DURING run; discard and rerun")
            if not checkpoint or shard:
                continue
            for profile in group:
                new = load_observations(part(profile))
                finished.extend(new)
                problems = checkpoint(profile, new, finished)
                if problems:
                    write_json(out / "summary.json", summarize(finished, alpha))
                    write_json(
                        out / "STOPPED_EARLY.json",
                        {
                            "phase": phase,
                            "after_profile": profile["id"],
                            "problems": problems,
                            "status": "INCOMPLETE; the claim cannot hold, and no claim may be made from this run",
                        },
                    )
                    raise EarlyStop(phase, problems)
    if shard:
        print(f"SHARD_DONE {shard}: {len(selected)} profiles; gather parts and states, then run without SEMBENCH_SHARD", flush=True)
        raise SystemExit(0)
    with raw.open("wb") as sink:
        for profile in selected:
            sink.write(part(profile).read_bytes())
    rows = load_observations(raw)
    if not rows:
        raise ValueError("no observations produced")
    write_json(out / "summary.json", summarize(rows, alpha))
    return rows


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("develop", "calibrate"):
        raise SystemExit(__doc__)
    import sembench.runner as runner
    from sembench.cli import main as cli

    runner.execute = parallel_execute
    cli()


if __name__ == "__main__":
    main()
