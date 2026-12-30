"""The one fixed agent loop shared by every arm; arms differ only in trigger and response."""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass

from .faults import Fault, FaultyService
from .svc import SCHEMAS, TOOLS, Service, ToolError
from .tasks import Task
from .triggers import TRIGGERS, Step, TriggerCtx, describe_mismatch

_TOOL_LINES = "\n".join(f"- {t.name}({', '.join(t.params)})" for t in TOOLS.values())
_COLLS = "\n".join(f"- {c}: {', '.join(f'{f}:{t.__name__}' for f, t in s.items())}" for c, s in SCHEMAS.items())
SYSTEM_PROMPT = f"""You operate a small record service by calling tools to complete the user's task.

Tools (args are a JSON object with exactly these names):
{_TOOL_LINES}

Collections and their fields (ids look like o1, i2, a3):
{_COLLS}

In list_records, "where" is an object of field: value equality filters ({{}} matches all). In create_record, "fields" must hold every field of the collection.

Write tools echo their effect: update_field returns the record after the write; transfer returns from_balance and to_balance after the transfer; create_record returns the new id and the stored record; delete_record returns only ok.

Reply with one JSON object only: {{"thought": str, "tool": str, "args": object, "confidence": number 0-1}} to call a tool, or {{"done": true, "summary": str}} when the task is complete.
Each tool result comes back as "RESULT step <k>: <json>" or "ERROR step <k>: <msg>"."""
# Study 2 varies only the middle sentence, {info}; study 1's NOTICE is the "generic" message.
_NOTICE = ("NOTICE: a check flagged a possible problem with step {k} ({tool}). {info} "
           "Decide how to continue: you may re-read state, re-issue the call, or change your plan.")
NOTICE = _NOTICE.replace("{info}", "Its result may not match the real state.")
FAULT_TYPES = {"not_applied": "The write appears not to have been applied.",
               "partly_applied": "The write appears to have been applied only in part.",
               "wrong_field": "The write appears to have been applied to the wrong field."}
MESSAGES = ("silent", "generic", "fault_type", "diff")


def notice(message: str, step: Step, svc: FaultyService) -> str | None:
    """The text sent after a flag, or None for "silent". "fault_type" and "diff" need a write flagged by read-back."""
    if message == "silent":
        return None
    if message == "generic":
        return NOTICE.format(k=step.index, tool=step.tool)
    kind, diffs = describe_mismatch(step, svc)
    info = FAULT_TYPES[kind] if message == "fault_type" else f"Reading back the state found: {diffs}."
    return _NOTICE.format(k=step.index, tool=step.tool, info=info)


@dataclass
class Episode:
    task_id: str
    fault: str
    trigger: str
    response: str
    seed: int
    status: str  # done | abstained | budget_exhausted | parse_failure
    steps: list[dict]
    flags: list[int]
    final_state: dict
    tokens_in: int
    tokens_out: int
    cost_usd: float
    readback_calls: int
    fault_applied: bool
    fault_applied_call: int | None
    fault_read_kind: str | None = None
    message: str = "generic"


def _shallow(o, depth=50) -> bool:
    return depth > 0 and all(_shallow(v, depth - 1) for v in (o.values() if isinstance(o, dict) else o if isinstance(o, list) else ()))


def _parse(text: str) -> dict:
    a, b = text.find("{"), text.rfind("}")  # tolerate prose / code fences around the object
    try:
        obj = json.loads(text[a:b + 1])
    except RecursionError:
        raise ValueError("reply is nested too deeply") from None
    if not isinstance(obj, dict):
        raise ValueError("reply is not a JSON object")
    if not _shallow(obj):  # it would parse, but copying it into the log would hit the recursion limit
        raise ValueError("reply is nested too deeply")
    json.dumps(obj, ensure_ascii=False).encode()  # half a surrogate pair cannot be sent back; UnicodeError is a ValueError
    if obj.get("tool") == "done":  # study 2: a known slip for {"done": true}; study 1 counted it as an invalid action
        obj["done"] = True
    if obj.get("done") is True:
        return obj
    if not isinstance(obj.get("tool"), str) or obj["tool"] not in TOOLS:
        raise ValueError(f"unknown tool {obj.get('tool')!r}")
    if not isinstance(obj.get("args", {}), dict):
        raise ValueError("args must be an object")
    return obj


def run_episode(task: Task, chat, *, fault: Fault, slot: int, trigger: str, response: str,
                threshold: float, seed: int, max_steps: int = 15, message: str = "generic") -> Episode:
    base = Service(task.initial)
    svc = FaultyService(base, fault, slot, f"{task.id}|{fault.value}|{seed}")
    ctx = TriggerCtx(svc, threshold, Counter())
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": task.prompt}]
    steps, flags, status, bad = [], [], "budget_exhausted", 0
    tin = tout = 0
    cost = 0.0
    for k in range(1, max_steps + 1):
        r = chat.chat(msgs, seed=seed)
        tin, tout, cost = tin + r.input_tokens, tout + r.output_tokens, cost + (0 if r.cached else r.cost_usd)
        msgs.append({"role": "assistant", "content": r.text})
        row = {"k": k, "action": r.text, "tool": None, "args": None, "result": None, "error": None,
               "confidence": None, "flagged": False}
        steps.append(row)
        try:
            act = _parse(r.text)
        except ValueError as e:  # includes json.JSONDecodeError
            bad += 1
            row["error"] = f"invalid action: {e}"
            msgs.append({"role": "user", "content": f"ERROR step {k}: {row['error']}"})
            if bad == 3:
                status = "parse_failure"
                break
            continue
        bad = 0
        row["action"] = act
        if act.get("done") is True:
            status = "done"
            break
        tool, args = act["tool"], act.get("args", {})
        conf = act.get("confidence")  # missing / non-numeric / NaN / inf -> 1.0; finite values clamped to [0, 1]
        conf = 1.0 if isinstance(conf, bool) or not isinstance(conf, (int, float)) or conf != conf or math.inf in (conf, -conf) \
            else float(min(1, max(0, conf)))  # clamp first: a huge int does not fit a float
        before = base.snapshot() if TOOLS[tool].kind == "write" else None
        res = err = None
        try:
            res = svc.call(tool, args)
            msgs.append({"role": "user", "content": f"RESULT step {k}: {json.dumps(res)}"})
        except ToolError as e:
            err = str(e)
            msgs.append({"role": "user", "content": f"ERROR step {k}: {err}"})
        row.update(tool=tool, args=args, result=res, error=err, confidence=conf)
        step = Step(k, tool, args, res, err, conf, before)
        if TRIGGERS[trigger](step, ctx):
            row["flagged"] = True
            flags.append(k)
            if response == "abstain":
                status = "abstained"
                break
            if (text := notice(message, step, svc)) is not None:
                row["notice"] = text
                msgs.append({"role": "user", "content": text})
    return Episode(task.id, fault.value, trigger, response, seed, status, steps, flags, base.snapshot(),
                   tin, tout, cost, ctx.counters["readback_calls"], svc.applied, svc.applied_call, svc.read_kind, message)
