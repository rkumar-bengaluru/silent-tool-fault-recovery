"""Study 2's pre-registered comparisons (PREREGISTRATION-2.md): `python -m stfr.study2 <run dirs> --out <json>`.

Study 1's analysis stays in run.py. Dev runs are accepted for practice; "mode" in the output says which it was."""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from .run import ALL_FAULTS, SILENT_WRITE, _arm
from .stats import bootstrap_mean, cluster_bootstrap_diff, holm, permutation_p, sign_flip_p

LADDER = ["qwen3:4b-q8_0", "qwen3:8b-q8_0", "qwen/qwen3-14b", "qwen/qwen3-32b"]  # smallest first
PRIMARY_MODEL = LADDER[1]
SILENT, GENERIC, TYPE, DIFF = (f"on_readback/recover{m}" for m in ("/silent", "", "/fault_type", "/diff"))
NEVER, CONTRACT, BOTH = "never/recover", "on_contract/recover", "readback_contract/recover"
FAMILIES = {  # name: (arm, base, faults); Holm runs within each family
    "messages": {"M1": (TYPE, GENERIC, SILENT_WRITE), "M2": (DIFF, GENERIC, SILENT_WRITE),
                 "M3": (DIFF, TYPE, SILENT_WRITE), "M4": (DIFF, SILENT, ["delayed"])},
    "repeat": {"P1": (GENERIC, CONTRACT, SILENT_WRITE), "P2": (CONTRACT, NEVER, ["silent_read"]), "P3": (BOTH, NEVER, ALL_FAULTS)},
}
SECONDARY = {"D1": (GENERIC, SILENT, ["delayed"]), "D2": (TYPE, SILENT, ["delayed"]),  # reported with intervals, no test
             "D3": (TYPE, GENERIC, ["delayed"]), "D4": (DIFF, GENERIC, ["delayed"])}
SIZE = {"S1": (GENERIC, None), "S2": (TYPE, GENERIC), "S2_vs_silent": (TYPE, SILENT)}  # on silent writes; the last is descriptive
WEIGHTS = (-3, -1, 1, 3)


def _strict(r) -> bool:
    """Success, except that an episode ended by {"tool": "done"} counts as a failure."""
    a = r["steps"][-1]["action"] if r["steps"] else None
    return r["grade"]["success"] and not (isinstance(a, dict) and a.get("tool") == "done")


def _load(d: Path) -> dict:
    cfg, summ = (json.loads((d / f).read_text()) for f in ("config.json", "summary.json"))
    if summ["complete"] is not True:
        raise ValueError(f"{d} is incomplete")
    rows = [json.loads(l) for l in (d / "episodes.jsonl").read_text().splitlines()]
    units = defaultdict(list)
    for r in rows:
        r["arm"] = _arm(r)
        units[r["arm"]].append((r["task_id"], r["fault"], r["seed"]))
    sets = [set(u) for u in units.values()]
    if any(len(u) != len(set(u)) for u in units.values()) or any(s != sets[0] for s in sets):
        raise ValueError(f"{d}: an arm has missing or duplicate episodes")
    return {"run_id": summ["run_id"], "mode": summ["mode"], "split": cfg["split"], "model": cfg["model"], "rows": rows, "units": sets[0]}


def _resent(r) -> bool:
    """The agent sent the first flagged call again, unchanged."""
    i = next(n for n, s in enumerate(r["steps"]) if s["flagged"])
    f = r["steps"][i]
    return any((s["tool"], s["args"]) == (f["tool"], f["args"]) for s in r["steps"][i + 1:])


def _select(rows, faults, success):
    return [{"task_id": r["task_id"], "template": r["template"], "seed": (r["fault"], r["seed"]), "arm": r["arm"], "success": success(r)}
            for r in rows if r["fault"] in faults]


def _compare(rows, success) -> list[dict]:
    out = []
    for family, tests in FAMILIES.items():
        ts = []
        for name, (arm, base, faults) in tests.items():
            sel = _select(rows, faults, success)
            d, lo, hi = cluster_bootstrap_diff(sel, arm, base)
            by = {}
            for f in faults:
                if s := _select(rows, [f], success):
                    fd, flo, fhi = cluster_bootstrap_diff(s, arm, base)
                    by[f] = {"diff": fd, "ci": [flo, fhi], "templates": len({r["template"] for r in s})}
            td, tlo, thi = cluster_bootstrap_diff([{**r, "template": None} for r in sel], arm, base)  # clusters on the task, as study 1 did
            ts.append({"name": name, "family": family, "arm": arm, "base": base, "diff": d, "ci": [lo, hi],
                       "p": permutation_p(sel, arm, base), "pairs": sum(r["arm"] == arm for r in sel),
                       "templates": len({r["template"] for r in sel}), "by_fault": by,
                       "task_level": {"diff": td, "ci": [tlo, thi]}})
        hp = holm({t["name"]: t["p"] for t in ts})
        out += [{**t, "holm_p": hp[t["name"]]} for t in ts]
    return out


def _secondary(rows, success) -> list[dict]:
    out = []
    for name, (arm, base, faults) in SECONDARY.items():
        d, lo, hi = cluster_bootstrap_diff(_select(rows, faults, success), arm, base)
        out.append({"name": name, "arm": arm, "base": base, "faults": faults, "diff": d, "ci": [lo, hi]})
    return out


def _cells(rows) -> list[dict]:
    """Descriptive numbers per fault and arm."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["fault"], r["arm"]].append(r)
    out = []
    for (fault, arm), g in sorted(groups.items()):
        mean = lambda f: sum(f(r) for r in g) / len(g)
        flagged = [r for r in g if any(s["flagged"] for s in r["steps"])]
        out.append({"fault": fault, "arm": arm, "n": len(g), "templates": len({r["template"] for r in g}),
                    "successes": sum(r["grade"]["success"] for r in g), "successes_strict": sum(map(_strict, g)),
                    **{k: mean(lambda r: r["grade"][k]) for k in ("wrong_commit", "duplicates", "extra_calls")},
                    "fault_applied": sum(r["grade"]["fault_applied"] for r in g), "flagged": len(flagged), "resent": sum(map(_resent, flagged)),
                    "invalid_replies": mean(lambda r: sum(str(s["error"]).startswith("invalid action") for s in r["steps"])),
                    "tokens": mean(lambda r: r["tokens_in"] + r["tokens_out"])})
    return out


def _by_template(rows, arm, success) -> dict[str, float]:
    v = defaultdict(list)
    for r in rows:
        if r["arm"] == arm and r["fault"] in SILENT_WRITE:
            v[r["template"]].append(success(r))
    return {t: sum(x) / len(x) for t, x in v.items()}


def _size(runs, success) -> list[dict]:
    """Change per step up the ladder: one linear contrast per template, then the same test as everywhere else."""
    out = []
    for name, (arm, base) in SIZE.items():
        vals = []
        for r in runs:
            a, b = _by_template(r["rows"], arm, success), _by_template(r["rows"], base, success) if base else {}
            vals.append({t: a[t] - b.get(t, 0) for t in a})
        ts = sorted(vals[0])
        slopes = [sum(w * v[t] for w, v in zip(WEIGHTS, vals)) / 10 for t in ts]  # /10 turns the contrast into a slope per step
        d, lo, hi = bootstrap_mean(slopes)
        within = {}  # the ladder has two environments; these two steps stay inside one
        for a, b in ((0, 1), (2, 3)):
            m, mlo, mhi = bootstrap_mean([vals[b][t] - vals[a][t] for t in ts])
            within[f"{LADDER[a]} to {LADDER[b]}"] = {"diff": m, "ci": [mlo, mhi]}
        out.append({"name": name, "arm": arm, "base": base, "slope": d, "ci": [lo, hi], "p": sign_flip_p(slopes),
                    "templates": len(ts), "by_model": [sum(v.values()) / len(v) for v in vals], "within_environment": within})
    hp = holm({t["name"]: t["p"] for t in out if t["name"] in ("S1", "S2")})
    return [{**t, "holm_p": hp[t["name"]]} if t["name"] in hp else t for t in out]


def analyse(run_dirs) -> dict:
    runs = [_load(Path(d)) for d in run_dirs]
    if len({(r["mode"], r["split"]) for r in runs}) != 1:
        raise ValueError("runs mix modes or splits")
    if len({r["model"] for r in runs}) != len(runs):
        raise ValueError("two runs of the same model")
    normal = lambda r: r["grade"]["success"]
    out = {"mode": runs[0]["mode"], "split": runs[0]["split"], "models": {
        r["model"]: {"run_id": r["run_id"], "primary": r["model"] == PRIMARY_MODEL, "episodes": len(r["rows"]),
                     "tests": _compare(r["rows"], normal), "tests_strict": _compare(r["rows"], _strict),
                     "secondary": _secondary(r["rows"], normal), "secondary_strict": _secondary(r["rows"], _strict),
                     "cells": _cells(r["rows"])} for r in runs}}
    by = {r["model"]: r for r in runs}
    if all(m in by for m in LADDER):
        ladder = [by[m] for m in LADDER]
        if any(r["units"] != ladder[0]["units"] for r in ladder):
            raise ValueError("the ladder models did not run the same tasks, faults and seeds")
        out["size"] = {"models": LADDER, "tests": _size(ladder, normal), "tests_strict": _size(ladder, _strict)}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="python -m stfr.study2")
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    Path(a.out).write_text(json.dumps(analyse(a.runs), indent=1), newline="\n")
