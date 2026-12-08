"""Activity-level view of an IoRT run (development only; not an evaluator claim).

sembench judges messages one by one. In the IoRT scenario a shared activity needs the
messages of several agents to arrive. This reads the per-message rows of a devrun
output and reports, per profile and condition:

  msg      fraction of messages delivered within the contract
  coord    fraction of episodes whose coordination messages (intent, task, notify, ack,
           alert, fall, phase, grip, say) all arrived
  episode  fraction of episodes whose every message arrived
  per agent kind: message success for wearable / mobile_robot / manipulator / iot / hub
  uses     mean channel uses per message

python tools/iort_activity.py runs/x [--json out.json]
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

COORDINATION = {"intent", "task", "notify", "ack", "alert", "fall", "phase", "grip", "say"}
KINDS = ("wearable", "mobile_robot", "manipulator", "iot", "hub")


def load(run):
    for f in sorted(Path(run).glob("rows/*.jsonl")):
        for line in f.read_text().splitlines():
            yield json.loads(line)


def analyze(run):
    cells = defaultdict(lambda: {"n": 0, "ok": 0, "uses": 0.0, "kind": defaultdict(lambda: [0, 0]), "ep": defaultdict(lambda: [True, True]), "act": {}})
    meta = {}
    for r in load(run):
        key = (r["profile"], r["family"], r["condition"])
        c = cells[key]
        _, activity, kind, mtype = r["stratum"].split("/")
        ok = bool(r["success"])
        c["n"] += 1
        c["ok"] += ok
        c["uses"] += r["uses"]
        c["kind"][kind][0] += 1
        c["kind"][kind][1] += ok
        ep = c["ep"][r["group"]]
        ep[0] &= ok
        if mtype in COORDINATION:
            ep[1] &= ok
        c["act"][r["group"]] = activity
        meta[r["profile"]] = r["family"]
    out = []
    for (profile, family, condition), c in sorted(cells.items()):
        eps = c["ep"]
        by_act = defaultdict(lambda: [0, 0])
        for g, (all_ok, _) in eps.items():
            by_act[c["act"][g]][0] += 1
            by_act[c["act"][g]][1] += all_ok
        out.append(
            {
                "profile": profile,
                "family": family,
                "condition": condition,
                "messages": c["n"],
                "episodes": len(eps),
                "msg": c["ok"] / c["n"],
                "coord": sum(v[1] for v in eps.values()) / len(eps),
                "episode": sum(v[0] for v in eps.values()) / len(eps),
                "uses": c["uses"] / c["n"],
                "kind": {k: v[1] / v[0] for k, v in c["kind"].items()},
                "activity": {k: v[1] / v[0] for k, v in by_act.items()},
            }
        )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--json")
    a = ap.parse_args()
    res = analyze(a.run)
    conds = sorted({r["condition"] for r in res})
    for cond in conds:
        print(f"\n== {cond}")
        print(f"{'profile':48s} {'uses':>7s} {'msg%':>6s} {'coord%':>7s} {'ep%':>6s}  " + " ".join(f"{k[:6]:>6s}" for k in KINDS))
        for r in sorted((r for r in res if r["condition"] == cond), key=lambda r: (r["family"] != "semcom", r["uses"])):
            print(
                f"{r['profile'][:48]:48s} {r['uses']:7.0f} {100 * r['msg']:6.1f} {100 * r['coord']:7.1f} {100 * r['episode']:6.1f}  "
                + " ".join(f"{100 * r['kind'].get(k, float('nan')):6.1f}" for k in KINDS)
            )
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
