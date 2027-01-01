"""Post hoc, not pre-registered: where false alarms on delayed writes do harm. Successes by message and by the tool of the first
flagged call (taken from the silent arm, which shares every step up to the first flag with the other messages).
Run: python results/study2_false_alarms.py results/runs/final-*-2026123*/  -> results/study2_false_alarms.json"""
import json
import sys
from collections import defaultdict
from pathlib import Path

MESSAGES = ["silent", "generic", "fault_type", "diff"]


def analyse(run: Path) -> dict:
    eps = defaultdict(dict)
    with open(run / "episodes.jsonl") as f:
        for line in f:
            e = json.loads(line)
            if e["fault"] == "delayed" and e["trigger"] == "on_readback":
                eps[e["task_id"], e["seed"]][e["message"]] = e
    out = defaultdict(lambda: {"n": 0, **{m: 0 for m in MESSAGES}})
    for arms in eps.values():
        tools = {next((s["tool"] for s in arms[m]["steps"] if s.get("flagged")), "not_flagged") for m in MESSAGES}
        assert len(tools) == 1, tools  # same first flag in every message arm
        row = out[tools.pop()]
        row["n"] += 1
        for m in MESSAGES:
            row[m] += arms[m]["grade"]["success"]
    return dict(sorted(out.items()))


if __name__ == "__main__":
    res = {json.loads((Path(d) / "config.json").read_text())["model"]: analyse(Path(d)) for d in sys.argv[1:]}
    Path(__file__).with_suffix(".json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
