"""Recovery triggers. Each takes (Step, TriggerCtx) and returns True to fire."""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from typing import Callable

from .contracts import check_contract
from .faults import FaultyService
from .svc import TOOLS, ToolError


@dataclass
class Step:
    index: int
    tool: str
    args: dict
    result: dict | None
    error: str | None
    confidence: float
    before: dict | None = None  # harness snapshot before a write; used only to compute the expected effect


@dataclass
class TriggerCtx:
    svc: FaultyService
    threshold: float
    counters: Counter


def _contract(s, c):
    return s.error is None and s.result is not None and check_contract(s.tool, s.args, s.result) is not None


def _expected_and_actual(s, svc):
    """The write's expected effect {(coll, id, field): value}, and {(coll, id): record or None} as read back now."""
    if s.before is None:
        raise ValueError("write step needs before snapshot")
    exp, got = TOOLS[s.tool].effect(s.args, s.result, s.before), {}
    for coll, i in sorted({k[:2] for k in exp}):
        try:
            got[(coll, i)] = svc.independent_get(coll, i)["record"]
        except ToolError:
            got[(coll, i)] = None
    return exp, got


def _holds(key, v, got):
    rec = got[key[:2]]
    if key[2] == "__exists__":
        return (rec is not None) == v
    return rec is not None and key[2] in rec and rec[key[2]] == v


def _readback(s, c):
    if s.error is not None or TOOLS[s.tool].kind != "write":
        return False
    exp, got = _expected_and_actual(s, c.svc)
    c.counters["readback_calls"] += len(got)
    return not all(_holds(k, v, got) for k, v in exp.items())


def describe_mismatch(s: Step, svc: FaultyService) -> tuple[str, str]:
    """(fault type, differences) of a write that read-back flagged. Uses only what the trigger can know: the request,
    the state before it and the read-back. The injected fault is never consulted, so a delayed write is described
    as not applied. Unlike the trigger, it looks at every field of the records the write touches."""
    exp, got = _expected_and_actual(s, svc)
    stray, diffs = False, []
    for (coll, i), rec in got.items():
        old = s.before.get(coll, {}).get(i)
        exists = exp.get((coll, i, "__exists__"), True)
        if (rec is not None) != exists:
            diffs.append(f"{coll}/{i} should {'' if exists else 'not '}exist but {'does not' if exists else 'does'}")
            continue
        if rec is None:
            continue
        want = {**(old or {}), **{k[2]: v for k, v in exp.items() if k[:2] == (coll, i) and k[2] != "__exists__"}}
        for f, v in want.items():
            if f not in rec or rec[f] != v:
                now = json.dumps(rec[f]) if f in rec else "missing"
                diffs.append(f"{coll}/{i}/{f} should be {json.dumps(v)} but is {now}")
                stray |= s.tool == "update_field" and f != s.args["field"] and rec.get(f) == s.args["value"]
    was = {k[:2]: s.before.get(k[0], {}).get(k[1]) for k in exp}
    landed = any(_holds(k, v, got) and not _holds(k, v, was) for k, v in exp.items())
    return "wrong_field" if stray else "partly_applied" if landed else "not_applied", "; ".join(diffs)


TRIGGERS: dict[str, Callable[[Step, TriggerCtx], bool]] = {
    "never": lambda s, c: False,
    "always": lambda s, c: True,
    "on_error": lambda s, c: s.error is not None,
    "on_uncertainty": lambda s, c: s.confidence < c.threshold,
    "on_contract": _contract,
    "on_readback": _readback,
    "readback_contract": lambda s, c: _contract(s, c) or _readback(s, c),
}
