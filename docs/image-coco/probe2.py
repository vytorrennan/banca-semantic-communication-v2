# probe2.py OUT ID [ID...] : timing probe, one channel (awgn-8), 8 training images
import json, sys, time, tempfile
sys.path[:0] = ["/home/developer/Projects/semantic-communication-evaluation/src", "/home/developer/.t3/projects/semantic-communication-v2"]
from sembench.experiment import run_profile
cfg = json.load(open("/home/developer/.t3/projects/semantic-communication-v2/configs/official-image-coco.json"))
cfg["channels"] = [c for c in cfg["channels"] if c["id"] == "awgn-8"]
byid = {p["id"]: p for p in cfg["profiles"]}
out = open(sys.argv[1], "a")
for pid in sys.argv[2:]:
    p = byid[pid]; t = time.time()
    rows = run_profile({"config": cfg, "profile": p, "track": "image", "phase": "development",
                        "train": "/content/probe/data.jsonl", "data": "/content/probe/data.jsonl",
                        "artifact_dir": tempfile.mkdtemp()})
    keep = ("sample_id", "success", "deadline_met", "encode_ms", "decode_ms", "latency_ms", "wire_bits", "uses", "clean_contract_success", "accepted")
    out.write(json.dumps({"profile": pid, "settings": p["settings"], "wall_s": time.time() - t,
                          "rows": [{k: r.get(k) for k in keep} for r in rows]}) + "\n"); out.flush()
