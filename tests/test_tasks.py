import json
from pathlib import Path

import pytest

from stfr import stats, tasks
from stfr.agent import Episode
from stfr.contracts import check_contract
from stfr.faults import Fault, _eligible
from stfr.grade import grade
from stfr.svc import TOOLS, Service
from stfr.tasks import SealBroken, SealedSplit, fault_slot, generate

DEV = range(30)
ALL = list(range(30)) + list(range(10000, 10060))


def test_generate_is_deterministic():
    assert generate(7) == generate(7)
    assert generate(7) != generate(8)


@pytest.mark.parametrize("seed", ALL)
def test_every_task_is_solvable_by_its_reference(seed):
    t = generate(seed)
    s = Service(t.initial)
    for st in t.ref_steps:
        s.call(st["tool"], st["args"])
    after = s.snapshot()
    for key, v in t.goal.items():
        c, i, f = key.split("/")
        assert after[c][i][f] == v, key
    allowed = {tuple(a) for a in t.allowed}
    for c in set(after) | set(t.initial):
        for i in set(after[c]) | set(t.initial[c]):
            if after[c].get(i) != t.initial[c].get(i):
                assert (c, i) in allowed, (c, i)
    assert 3 <= len(t.ref_steps) <= 6


def test_every_task_has_two_writes():
    for seed in ALL:
        t = generate(seed)
        assert t.n_writes >= 2
        assert t.n_writes == sum(TOOLS[s["tool"]].kind == "write" for s in t.ref_steps)
        assert t.n_reads == len(t.ref_steps) - t.n_writes


def _ref_result(t, kind, idx, fault):
    s, n = Service(t.initial), 0
    for st in t.ref_steps:
        res = s.call(st["tool"], st["args"])
        if TOOLS[st["tool"]].kind == kind:
            if n == idx:
                return st["tool"], res
            n += 1


def test_fault_slot_points_at_eligible_ref_call():
    for seed in DEV:
        t = generate(seed)
        for f in Fault:
            slot = fault_slot(t, f, seed)
            if f == Fault.CLEAN:
                assert slot == 0
            elif slot is not None:
                tool, res = _ref_result(t, "read" if f == Fault.SILENT_READ else "write", slot, f)
                assert _eligible(f, tool, res)
            else:
                assert f == Fault.SILENT_PARTIAL or f == Fault.SILENT_READ
            assert fault_slot(t, f, seed) == slot


def test_partial_has_coverage():
    n = sum(fault_slot(generate(s), Fault.SILENT_PARTIAL, s) is not None for s in DEV)
    assert n >= len(DEV) / 3


def test_prompts_do_not_mention_faults():
    for s in DEV:
        assert "fault" not in generate(s).prompt.lower()


@pytest.fixture
def splits(tmp_path, monkeypatch):
    tasks.write_splits(tmp_path)
    monkeypatch.setattr(tasks, "DATA", tmp_path)
    return tmp_path


def test_sealed_split_refused_without_flag(splits):
    assert len(tasks.load_split("dev")) == 30
    with pytest.raises(SealedSplit):
        tasks.load_split("testA")
    assert len(tasks.load_split("testA", allow_sealed=True)) == 60
    assert len(tasks.load_split("testB", allow_sealed=True)) == 60


def test_tampered_split_raises_seal_broken(splits):
    p = splits / "testA.jsonl"
    p.write_text(p.read_text() + "\n")
    with pytest.raises(SealBroken):
        tasks.load_split("testA", allow_sealed=True)


def test_splits_disjoint(splits):
    key = lambda t: json.dumps([t.prompt, t.initial], sort_keys=True)  # noqa: E731
    dev = {key(t) for t in tasks.load_split("dev")}
    for n in ("testA", "testB"):
        assert not dev & {key(t) for t in tasks.load_split(n, allow_sealed=True)}


# --- study 2 ---
S2 = [s for r in tasks.SPLITS2.values() for s in r]


def _run_ref(t):
    s = Service(t.initial)
    snaps = [s.snapshot()]
    for st in t.ref_steps:
        assert check_contract(st["tool"], st["args"], s.call(st["tool"], st["args"])) is None
        snaps.append(s.snapshot())
    return snaps


@pytest.mark.parametrize("seed", S2)
def test_study2_reference_passes_the_grader(seed):
    t = tasks.generate2(seed)
    snaps = _run_ref(t)
    for st, a, b in zip(t.ref_steps, snaps, snaps[1:]):  # every write matters, so a dropped one is a real fault
        assert (a != b) == (TOOLS[st["tool"]].kind == "write")
    ep = Episode(t.id, "clean", "never", "recover", 0, "done", [], [], snaps[-1], 0, 0, 0.0, 0, False, None)
    assert grade(t, ep)["success"]
    ep.final_state = snaps[0]
    assert not grade(t, ep)["success"]
    assert 3 <= len(t.ref_steps) <= 6 and t.n_writes >= 2
    assert "fault" not in t.prompt.lower()


@pytest.mark.parametrize("seed", S2)
def test_study2_every_fault_but_partial_has_a_slot(seed):
    t = tasks.generate2(seed)
    has_multi = any(st["tool"] in ("transfer", "create_record") for st in t.ref_steps)
    for f in Fault:
        assert (fault_slot(t, f, 0) is not None) == (f != Fault.SILENT_PARTIAL or has_multi), f


def test_study2_splits_are_balanced_over_templates():
    assert len(set(tasks.TEMPLATES2)) == 18
    for name, seeds in tasks.SPLITS2.items():
        got = [tasks.generate2(s).template for s in seeds]
        assert got == tasks.TEMPLATES2 * (len(seeds) // 18), name  # any prefix of 18k tasks is balanced too
    partial = {t.template for t in map(tasks.generate2, S2) if fault_slot(t, Fault.SILENT_PARTIAL, 0) is not None}
    assert len(partial) == 8


def test_committed_splits_match_the_generators(splits):
    repo = Path(tasks.__file__).parent / "data"
    for f in ("dev.jsonl", "testA.jsonl", "testB.jsonl", "dev2.jsonl", "testC.jsonl", "SEALED.json"):
        assert (splits / f).read_bytes() == (repo / f).read_bytes(), f
    sealed = json.loads((repo / "SEALED.json").read_text())
    assert sealed["testA"] == "9700deabf8056c1803b6602b4dd9d5cd170951f7ed817c4b968e76379f0a1c17"
    assert sealed["testB"] == "ef6b1cd2a102ac475e9c27244ceb28c35f998f2544d15b58212fd29a3944fa26"


def test_study2_splits_disjoint_and_sealed(splits):
    with pytest.raises(SealedSplit):
        tasks.load_split("testC")
    key = lambda t: json.dumps([t.prompt, t.initial], sort_keys=True)  # noqa: E731
    seen = [key(t) for n in ("dev", "testA", "testB", "dev2", "testC") for t in tasks.load_split(n, allow_sealed=True)]
    assert len(seen) == len(set(seen))


def test_statistics_cluster_by_template_when_present():
    rows = [{"task_id": f"t{i}", "seed": 0, "arm": a, "success": a == "x" and i < 2, "template": "p" if i < 3 else "q"}
            for i in range(4) for a in ("x", "y")]
    assert stats._task_diffs(rows, "x", "y") == [2 / 3, 0.0]
    for r in rows:
        del r["template"]
    assert stats._task_diffs(rows, "x", "y") == [1, 1, 0, 0]
