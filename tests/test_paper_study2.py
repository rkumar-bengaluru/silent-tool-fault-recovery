import json
import re
from pathlib import Path

import pytest

from stfr import paper_assets_study2 as pa

ROOT = Path(__file__).resolve().parents[1]
RES = json.loads((ROOT / "results" / "study2_results.json").read_text())


def test_supported_primaries_follow_the_preregistered_rule():
    rows = [r for r in pa.tab_primary(RES).splitlines() if re.match(r"[MPS]\d &", r)]
    assert {r[:2]: r.split("& ")[-1].split()[0] for r in rows} == {"M1": "yes", "M2": "yes", "M3": "yes", "M4": "yes", "P1": "yes", "P2": "no",
                                                                   "P3": "no", "S1": "yes", "S2": "no"}


def test_generated_files_are_current_and_every_macro_used_exists(tmp_path):
    macros = pa.write_assets(ROOT / "results", tmp_path)
    gen = ROOT / "paper" / "generated"
    for f in tmp_path.iterdir():
        assert f.read_text() == (gen / f.name).read_text(), f.name
    old = json.loads((gen / "numbers.json").read_text())
    tex = [*(ROOT / "paper" / "sections").glob("*.tex"), ROOT / "paper" / "main.tex", *gen.glob("tab_*.tex")]
    used = set(re.findall(r"\\(R[A-Z][A-Za-z]+)", "".join(f.read_text() for f in tex)))
    assert used <= macros.keys() | old.keys(), used - macros.keys() - old.keys()
    assert macros["RTwoQwenEightMOneDiff"] == "0.256" and macros["RTwoQwenEightMFourDiff"] == "$-$0.194"


def test_false_alarm_split_adds_up_to_the_delayed_cells():
    alarms = json.loads((ROOT / "results" / "study2_false_alarms.json").read_text())
    for m, v in RES["models"].items():
        for c in v["cells"]:
            if c["fault"] == "delayed" and c["arm"].startswith("on_readback"):
                key = c["arm"].split("/")[2] if c["arm"].count("/") == 2 else "generic"
                assert sum(r[key] for r in alarms[m].values()) == c["successes"] and sum(r["n"] for r in alarms[m].values()) == c["n"]


def test_correction_must_be_in_the_record():
    alarms = json.loads((ROOT / "results" / "study2_false_alarms.json").read_text())
    with pytest.raises(ValueError, match="study1_done_slip"):
        pa.build_macros(RES, alarms, "nothing here")
