import json
import math

import numpy as np
import pytest

from iort import arm as K
from iort.activities import ACTIVITIES, episode
from iort.contract import contract, tolerances
from iort.generate import episode_records
from iort.world import Home


def float_paths(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from float_paths(v, path + "/" + k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from float_paths(v, f"{path}/{i}")
    elif isinstance(x, float):
        yield path


# Deliberately exact floats: constants of the scan message, and commanded targets
# (a command is not a measurement).
EXACT_FLOATS = {"/scan/amin", "/scan/inc", "/scan/rmax", "/task/x", "/task/y"}


def test_homes_are_connected_and_paths_clear():
    for s in range(40):
        h = Home(np.random.default_rng(s))
        for a, b in (("sofa", "counter"), ("counter", "bed"), ("door", "sink"), ("dock", "shelf")):
            p = h.path(h.places[a], h.places[b])
            assert all(h._clear(p[i], p[i + 1]) for i in range(len(p) - 1))


def test_ik_reaches_counter_targets():
    rng = np.random.default_rng(3)
    for _ in range(10):
        p = np.array([rng.uniform(-0.5, 0.5), rng.uniform(0.3, 0.6), rng.uniform(-0.4, 0.1)])
        q, err = K.ik(p, K.down(rng.uniform(-0.5, 0.5)), K.HOME)
        assert err < 1e-3


@pytest.mark.parametrize("activity", sorted(ACTIVITIES))
def test_every_activity_finishes_with_all_agents(activity):
    sim = episode(np.random.default_rng([5, len(activity)]), 1_750_000_000_000, activity)
    srcs = {m["src"] for m in sim.messages}
    assert {"watch-1", "tb-1", "arm-1", "hub-zb", "hub"} <= srcs
    closes = [m for m in sim.messages if m["type"] == "task" and m["value"]["task"]["cmd"] == "close"]
    assert len(closes) == 1
    stamps = [m["value"]["hdr"]["t"] for m in sim.messages]
    assert stamps == sorted(stamps)


def test_generation_is_deterministic_and_unique():
    a1, r1 = episode_records(11, 3)
    a2, r2 = episode_records(11, 3)
    assert a1 == a2 and r1 == r2
    ids = [r["id"] for r in r1]
    assert len(set(ids)) == len(ids)
    values = [json.dumps(r["value"], sort_keys=True) for r in r1]
    assert len(set(values)) == len(values)  # sembench drops exact duplicates; there are none
    assert {r["group"] for r in r1} == {"iort-ep-11-00003"}


def test_contract_covers_every_measured_float():
    tol = tolerances()
    seen = set()
    for ep in range(12):
        _, rows = episode_records(2, ep)
        for r in rows:
            for p in float_paths(r["value"]):
                seen.add(p)
                assert p in tol or p in EXACT_FLOATS, p
    assert "/odom/pose/x" in seen and "/joints/q/0" in seen
    assert contract("exact")["absolute_tolerances"] == {}
    assert all(v > 0 and math.isfinite(v) for v in tol.values())


def test_semcom_round_trip_within_contract():
    from sembench.metrics import structured

    from semcom.sources import StructuredSource

    rows = []
    for ep in range(6):
        rows += episode_records(9, ep)[1]
    train, test = [r["value"] for r in rows[:-200]], [r["value"] for r in rows[-200:]]
    for kind in ("exact", "telemetry"):
        c = contract(kind)
        src = StructuredSource({"prior": -1, "contract": c})
        state = src.train(train)
        peer = StructuredSource({"prior": -1, "contract": c}, state)
        for v in test:
            assert structured(v, peer.decode(src.encode(v)), c)["success"]
