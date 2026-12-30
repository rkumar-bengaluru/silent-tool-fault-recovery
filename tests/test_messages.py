
from pathlib import Path

import pytest

from stfr import agent, run
from stfr.agent import MESSAGES, NOTICE, run_episode
from stfr.faults import Fault, FaultyService
from stfr.triggers import TRIGGERS, Step, describe_mismatch
from tests.test_agent import DONE, ScriptedChat, call, task
from tests.test_run import _root, cfg, eps, go  # noqa: F401  (_root is an autouse fixture)
from tests.test_svc import UPD, XFER, mk
from tests.test_triggers import CREATE, DELETE
from tests.test_triggers import run as faulty

HEAD = "NOTICE: a check flagged a possible problem with step 1 (update_field). "
TAIL = " Decide how to continue: you may re-read state, re-issue the call, or change your plan."


def test_generic_notice_is_study_1s_text():
    assert NOTICE == ("NOTICE: a check flagged a possible problem with step {k} ({tool}). Its result may not match "
                      "the real state. Decide how to continue: you may re-read state, re-issue the call, or change your plan.")


@pytest.mark.parametrize("fault,tool,args,kind,diffs", [
    (Fault.SILENT_DROP, "update_field", UPD, "not_applied", 'orders/o1/status should be "shipped" but is "pending"'),
    (Fault.DELAYED, "update_field", UPD, "not_applied", 'orders/o1/status should be "shipped" but is "pending"'),
    (Fault.SILENT_DROP, "delete_record", DELETE, "not_applied", "orders/o1 should not exist but does"),
    (Fault.SILENT_DROP, "create_record", CREATE, "not_applied", "orders/o3 should exist but does not"),
    (Fault.SILENT_DROP, "transfer", XFER, "not_applied",
     "accounts/a1/balance should be 70 but is 100; accounts/a2/balance should be 80 but is 50"),
    (Fault.SILENT_PARTIAL, "transfer", XFER, "partly_applied", "accounts/a2/balance should be 80 but is 50"),
    (Fault.SILENT_PARTIAL, "create_record", CREATE, "partly_applied",
     'orders/o3/qty should be 1 but is missing; orders/o3/status should be "pending" but is missing')])
def test_mismatch_is_described_from_the_read_back(fault, tool, args, kind, diffs):
    step, ctx = faulty(fault, tool, args)
    assert TRIGGERS["on_readback"](step, ctx)
    assert describe_mismatch(step, ctx.svc) == (kind, diffs)


def test_wrong_field_names_both_fields():
    step, ctx = faulty(Fault.SILENT_WRONG, "update_field", UPD)
    kind, diffs = describe_mismatch(step, ctx.svc)
    assert kind == "wrong_field" and 'orders/o1/status should be "shipped" but is "pending"' in diffs
    assert diffs.count("should be") == 2 and diffs.count('but is "shipped"') == 1


def test_second_write_to_a_delayed_record_is_not_called_wrong_field():
    f = FaultyService(mk(), Fault.DELAYED, 0, 1)
    f.call("update_field", UPD)
    before, args = f.snapshot(), {**UPD, "field": "qty", "value": 9}
    step = Step(2, "update_field", args, f.call("update_field", args), None, 1.0, before)
    assert describe_mismatch(step, f)[0] == "not_applied"


def test_messages_differ_only_in_the_middle_and_silent_sends_nothing():
    sent = {}
    for m in MESSAGES:
        chat = ScriptedChat([call("update_field", UPD), DONE])
        e = run_episode(task(), chat, fault=Fault.SILENT_DROP, slot=0, trigger="on_readback", response="recover",
                        threshold=0.5, seed=1, message=m)
        assert e.flags == [1] and e.message == m and e.readback_calls == 1
        sent[m] = chat.calls[1][-1]["content"]
        assert e.steps[0].get("notice") == (None if m == "silent" else sent[m])
    assert sent["silent"].startswith("RESULT step 1")
    mid = {m: t[len(HEAD):-len(TAIL)] for m, t in sent.items() if m != "silent" and t.startswith(HEAD) and t.endswith(TAIL)}
    assert mid == {"generic": "Its result may not match the real state.",
                   "fault_type": "The write appears not to have been applied.",
                   "diff": 'Reading back the state found: orders/o1/status should be "shipped" but is "pending".'}


def test_runner_names_arms_by_message_and_refuses_other_triggers(tmp_path):
    arm = {"trigger": "on_readback", "response": "recover"}
    assert go(tmp_path, "dev", cfg(tmp_path, arms=[{**arm, "message": m} for m in MESSAGES])) == 0
    _, rows = eps(tmp_path)
    assert {run._arm(r) for r in rows} == {"on_readback/recover", *(f"on_readback/recover/{m}" for m in MESSAGES if m != "generic")}
    assert run._arm({"trigger": "never", "response": "recover"}) == "never/recover"  # a study 1 row
    for bad in ({**arm, "message": "loud"}, {"trigger": "always", "response": "recover", "message": "diff"}):
        assert go(tmp_path, "dev", cfg(tmp_path, arms=[bad])) == 2


def test_preregistration_quotes_the_messages_exactly():
    text = (Path(__file__).resolve().parents[1] / "PREREGISTRATION-2.md").read_text()
    assert agent._NOTICE in text and all(t in text for t in agent.FAULT_TYPES.values())
    assert "Its result may not match the real state." in text and "Reading back the state found: {diffs}." in text
