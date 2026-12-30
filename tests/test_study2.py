import json

import pytest

from stfr import study2

WRITES = ("silent_drop", "silent_wrong", "silent_partial")
FAULTS = ("clean", "loud", *WRITES, "silent_read", "delayed")
ARMS = [("on_readback", m) for m in ("silent", "generic", "fault_type", "diff")] + \
       [(t, "generic") for t in ("never", "on_contract", "readback_contract")]


def rows(success, templates=6, last=None):
    """One task per template, one seed, every fault and arm. success(template_no, fault, trigger, message) -> bool."""
    return [{"task_id": f"t{i}", "template": f"T{i}", "fault": f, "seed": 0, "trigger": t, "message": m, "response": "recover",
             "status": "done", "steps": [{"action": last or {"done": True}, "error": None, "flagged": False, "tool": None, "args": None}], "tokens_in": 3, "tokens_out": 1,
             "grade": {"success": success(i, f, t, m), "wrong_commit": False, "duplicates": 0, "extra_calls": 1, "fault_applied": f != "clean"}}
            for i in range(templates) for f in FAULTS for t, m in ARMS]


def mk(tmp, model, rs, mode="final", complete=True, split="testC", seeds=(0,)):
    d = tmp / model.replace("/", "_").replace(":", "_")
    d.mkdir()
    (d / "config.json").write_text(json.dumps({"model": model, "seeds": list(seeds), "split": split}))
    (d / "summary.json").write_text(json.dumps({"run_id": d.name, "mode": mode, "complete": complete}))
    (d / "episodes.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rs))
    return d


def by_name(tests):
    return {t["name"]: t for t in tests}


def test_message_and_repeat_families(tmp_path):
    # only fault_type repairs writes; diff always fails on delayed
    ok = lambda i, f, t, m: m == "fault_type" if f in WRITES else not (f == "delayed" and m == "diff")
    r = study2.analyse([mk(tmp_path, study2.LADDER[1], rows(ok))])
    t = by_name(r["models"][study2.LADDER[1]]["tests"])
    assert set(t) == {"M1", "M2", "M3", "M4", "P1", "P2", "P3"}
    assert (t["M1"]["diff"], t["M2"]["diff"], t["M3"]["diff"], t["M4"]["diff"]) == (1, 0, -1, -1)
    assert t["M1"]["templates"] == 6 and t["M1"]["pairs"] == 18 and set(t["M1"]["by_fault"]) == set(WRITES)
    assert t["P1"]["diff"] == 0 and t["P1"]["p"] == 1.0
    assert t["M1"]["holm_p"] >= t["M1"]["p"] and r["models"][study2.LADDER[1]]["primary"] is True
    assert "size" not in r  # one model is not a ladder


def test_secondary_comparisons_and_cells(tmp_path):
    rs = rows(lambda i, f, t, m: not (f == "delayed" and m == "fault_type"))
    write = {"action": {}, "error": None, "tool": "transfer", "args": {"amount": 1}}
    rs[0]["steps"][:0] = [{"action": "x", "error": "invalid action: no", "flagged": False, "tool": None, "args": None},  # t0, clean, silent
                          {**write, "flagged": True}, {**write, "flagged": False}]
    m = study2.analyse([mk(tmp_path, study2.LADDER[1], rs)])["models"][study2.LADDER[1]]
    assert {t["name"]: t["diff"] for t in m["secondary"]} == {"D1": 0, "D2": -1, "D3": -1, "D4": 0}
    assert len(m["cells"]) == len(FAULTS) * len(ARMS)
    c = next(c for c in m["cells"] if (c["fault"], c["arm"]) == ("clean", study2.SILENT))
    assert (c["n"], c["successes"], c["tokens"]) == (6, 6, 4) and c["invalid_replies"] == pytest.approx(1 / 6)
    assert (c["fault_applied"], c["flagged"], c["resent"]) == (0, 1, 1)
    assert m["tests"][0]["task_level"]["diff"] == m["tests"][0]["diff"]  # one task per template here


def test_strict_rule_fails_done_named_as_a_tool(tmp_path):
    r = study2.analyse([mk(tmp_path, study2.LADDER[1], rows(lambda i, f, t, m: m == "diff", last={"tool": "done", "done": True}))])
    m = r["models"][study2.LADDER[1]]
    assert by_name(m["tests"])["M2"]["diff"] == 1 and by_name(m["tests_strict"])["M2"]["diff"] == 0


def test_size_contrast_direction(tmp_path):
    # generic repairs one more template per size; fault_type always repairs, so its gain falls with size
    def ok(n):
        return lambda i, f, t, m: m == "fault_type" or (m == "generic" and i < 2 * n)
    r = study2.analyse([mk(tmp_path, model, rows(ok(n), templates=6)) for n, model in enumerate(study2.LADDER)])
    s = by_name(r["size"]["tests"])
    assert s["S1"]["slope"] == pytest.approx(1 / 3) and s["S2"]["slope"] == pytest.approx(-1 / 3)
    assert s["S1"]["by_model"] == pytest.approx([0, 1 / 3, 2 / 3, 1])
    assert [w["diff"] for w in s["S1"]["within_environment"].values()] == pytest.approx([1 / 3, 1 / 3])
    assert list(s["S1"]["within_environment"]) == ["qwen3:4b-q8_0 to qwen3:8b-q8_0", "qwen/qwen3-14b to qwen/qwen3-32b"]
    assert s["S2_vs_silent"]["slope"] == 0 and "holm_p" not in s["S2_vs_silent"]  # reported, not a primary


def test_refuses_runs_that_do_not_belong_together(tmp_path):
    ok = lambda *a: True
    a = mk(tmp_path, study2.LADDER[1], rows(ok))
    with pytest.raises(ValueError, match="incomplete"):
        study2.analyse([mk(tmp_path, "x", rows(ok), complete=False)])
    with pytest.raises(ValueError, match="mix"):
        study2.analyse([a, mk(tmp_path, "y", rows(ok), mode="dev", split="dev2")])
    with pytest.raises(ValueError, match="two runs"):
        study2.analyse([a, a])
    with pytest.raises(ValueError, match="arm"):  # an arm lost some episodes
        study2.analyse([mk(tmp_path, "z", rows(ok)[1:])])


def test_size_needs_the_same_episodes_in_every_model(tmp_path):
    ok = lambda *a: True
    ds = [mk(tmp_path, m, rows(ok, templates=6 - (n == 3))) for n, m in enumerate(study2.LADDER)]
    with pytest.raises(ValueError, match="same tasks"):
        study2.analyse(ds)
