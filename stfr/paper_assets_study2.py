"""Study 2 part of paper/generated/: \\RTwo macros, tables and figure data from study2_results.json. No result is typed by hand."""
from __future__ import annotations

import json
from pathlib import Path

from .paper_assets import FAULTS, fmt

MODELS = {"qwen3:4b-q8_0": ("QwenFour", "Qwen3 4B"), "qwen3:8b-q8_0": ("QwenEight", "Qwen3 8B"), "qwen/qwen3-14b": ("QwenFourteen", "Qwen3 14B"),
          "qwen/qwen3-32b": ("QwenThirtyTwo", "Qwen3 32B"), "meta-llama/llama-3.1-8b-instruct": ("Llama", "Llama 3.1 8B"),
          "google/gemma-3-12b-it": ("Gemma", "Gemma 3 12B"), "anthropic/claude-haiku-5.5": ("Haiku", "Claude Haiku 5.5"),
          "google/gemini-3.1-flash-lite": ("Gemini", "Gemini 3.1 Flash-Lite")}
PRIMARY = "qwen3:8b-q8_0"
TESTS = {"M1": "MOne", "M2": "MTwo", "M3": "MThree", "M4": "MFour", "P1": "POne", "P2": "PTwo", "P3": "PThree",
         "S1": "SOne", "S2": "STwo", "S2_vs_silent": "STwoSilent", "D1": "DOne", "D2": "DTwo", "D3": "DThree", "D4": "DFour"}
ARMS = {"never/recover": "Never", "on_contract/recover": "Contract", "readback_contract/recover": "Both", "on_readback/recover/silent": "Silent",
        "on_readback/recover": "Generic", "on_readback/recover/fault_type": "Type", "on_readback/recover/diff": "Diff"}
MESSAGES = ["Silent", "Generic", "Type", "Diff"]
WRITES = ["silent_drop", "silent_wrong", "silent_partial"]
STEPS = {"qwen3:4b-q8_0 to qwen3:8b-q8_0": "StepSmall", "qwen/qwen3-14b to qwen/qwen3-32b": "StepLarge"}
# Study 1 corrections, as recorded in results/study1_done_slip.md: macro -> (value, text that must be in that file)
CORRECTIONS = {"FixFourPThree": ("$-$0.013", "-0.077 [-0.092, -0.061] to -0.013 [-0.024, -0.001]"), "FixFourPThreeHolm": ("0.19", "Holm p 0.19"),
               "FixFourSlip": ("2{,}070", "2,070 (30.3%)"), "FixFourSlipShare": ("30.3\\%", "2,070 (30.3%)"), "FixEightSlip": ("292", "292 (4.3%)"),
               "FixFourAlwaysOld": ("0.225", "0.792 vs 0.225"), "FixFourNever": ("0.875", "0.875 vs 0.825"), "FixFourAlways": ("0.825", "0.875 vs 0.825"),
               "FixEightNever": ("0.767", "0.767 vs 0.792"), "FixEightAlways": ("0.792", "0.767 vs 0.792"), "FixEightAlwaysOld": ("0.692", "0.767 vs 0.692"),
               "FixEightPOne": ("0.144", "+0.133 / +0.144"), "FixEightPThree": ("0.054", "+0.044 / +0.054")}


def supported(t, strict) -> bool:
    """The pre-registered rule: Holm p < 0.05 under the main score and the same sign under the strict score."""
    return t["holm_p"] < 0.05 and t["diff"] * strict["diff"] > 0


def _cells(v) -> dict:
    return {(c["fault"], ARMS[c["arm"]]): c for c in v["cells"]}


def writes_rate(cells, arm, key="successes") -> float:
    return sum(cells[f, arm][key] for f in WRITES) / sum(cells[f, arm]["n"] for f in WRITES)


def build_macros(res, alarms, slip_md: str) -> dict[str, str]:
    out = {}

    def put(name, value):
        if name in out or not name.isalpha():
            raise ValueError(f"bad or duplicate macro {name}")
        out[name] = value

    def test(pre, t, strict=None):
        put(pre + "Diff", fmt(t.get("diff", t.get("slope")), "prop"))
        put(pre + "CiLo", fmt(t["ci"][0], "prop")), put(pre + "CiHi", fmt(t["ci"][1], "prop"))
        if "holm_p" in t:
            put(pre + "HolmP", fmt(t["holm_p"], "p"))
        if strict:
            put(pre + "Strict", fmt(strict.get("diff", strict.get("slope")), "prop"))
            if "holm_p" in strict:
                put(pre + "StrictHolmP", fmt(strict["holm_p"], "p"))
        for f, d in t.get("by_fault", {}).items():
            put(pre + FAULTS[f], fmt(d["diff"], "prop"))
            put(pre + FAULTS[f] + "CiLo", fmt(d["ci"][0], "prop")), put(pre + FAULTS[f] + "CiHi", fmt(d["ci"][1], "prop"))

    for m, (mt, _) in MODELS.items():
        v, c = res["models"][m], _cells(res["models"][m])
        put(f"RTwo{mt}Episodes", fmt(v["episodes"], "count"))
        for kind in ("tests", "secondary"):
            for t, s in zip(v[kind], v[kind + "_strict"]):
                test(f"RTwo{mt}{TESTS[t['name']]}", t, s)
        for (f, a), x in c.items():
            put(f"RTwo{mt}{FAULTS[f]}{a}", fmt(x["successes"], "count"))
            put(f"RTwo{mt}{FAULTS[f]}{a}Resent", fmt(x["resent"], "count"))
            put(f"RTwo{mt}{FAULTS[f]}{a}WrongCommit", fmt(x["wrong_commit"], "prop"))
        for f, ft in FAULTS.items():
            put(f"RTwo{mt}{ft}N", fmt(c[f, "Silent"]["n"], "count")), put(f"RTwo{mt}{ft}Flagged", fmt(c[f, "Silent"]["flagged"], "count"))
        twice = [alarms[m].get(t, {"n": 0}) for t in ("transfer", "create_record")]  # repeating these changes the state again
        for pre, rows in (("Repeat", twice), ("Update", [alarms[m]["update_field"]])):
            put(f"RTwo{mt}{pre}N", fmt(sum(r["n"] for r in rows), "count"))
            for a, key in zip(MESSAGES, ("silent", "generic", "fault_type", "diff")):
                put(f"RTwo{mt}{pre}{a}", fmt(sum(r.get(key, 0) for r in rows), "count"))
    for t, s in zip(res["size"]["tests"], res["size"]["tests_strict"]):
        pre = f"RTwo{TESTS[t['name']]}"
        test(pre, t, s)
        for x, y, suffix in ((t, None, ""), (s, None, "Strict")):
            for m, val in zip(res["size"]["models"], x["by_model"]):
                put(f"{pre}{MODELS[m][0]}{suffix}", fmt(val, "prop"))
            for k, name in STEPS.items():
                d = x["within_environment"][k]
                put(f"{pre}{name}{suffix}", fmt(d["diff"], "prop"))
                put(f"{pre}{name}{suffix}CiLo", fmt(d["ci"][0], "prop")), put(f"{pre}{name}{suffix}CiHi", fmt(d["ci"][1], "prop"))
    put("RTwoTotalEpisodes", fmt(sum(v["episodes"] for v in res["models"].values()), "count"))
    for name, (value, source) in CORRECTIONS.items():
        if source not in slip_md:
            raise ValueError(f"{name}: {source!r} is not in study1_done_slip.md")
        put("R" + name, value)
    return out


def _table(cols, head, rows) -> str:
    return "\n".join([f"\\begin{{tabular}}{{@{{}}{cols}@{{}}}}", "\\toprule", head + " \\\\", "\\midrule", *rows, "\\bottomrule", "\\end{tabular}", ""])


def tab_primary(res) -> str:
    v, label = res["models"][PRIMARY], {"M1": "type $-$ generic, writes", "M2": "difference $-$ generic, writes", "M3": "difference $-$ type, writes",
             "M4": "difference $-$ silent, delayed", "P1": "read-back $-$ contract, writes", "P2": "contract $-$ never, wrong reads",
             "P3": "both $-$ never, all faults", "S1": "generic success, per size step", "S2": "gain of type, per size step"}
    rows = []
    for ts, ss in ((v["tests"], v["tests_strict"]), (res["size"]["tests"][:2], res["size"]["tests_strict"][:2])):
        for t, s in zip(ts, ss):
            if t["name"] in ("P1", "S1"):
                rows.append("\\addlinespace")
            m = "\\RTwo" + ("" if t["name"][0] == "S" else "QwenEight") + TESTS[t["name"]]
            t, s = ({**x, "diff": x.get("diff", x.get("slope"))} for x in (t, s))
            rows.append(f"{t['name']} & {label[t['name']]} & {m}Diff & [{m}CiLo, {m}CiHi] & {m}HolmP & {m}Strict & {'yes' if supported(t, s) else 'no'} \\\\")
    return _table("llrrrrl", "& Comparison & Diff. & 95\\% CI & Holm $p$ & Strict & Supported", rows)


def tab_models(res) -> str:
    rows = []
    for m, (mt, name) in MODELS.items():
        v = res["models"][m]
        cs = [f"\\RTwo{mt}{TESTS[t['name']]}Diff" + ("$^{*}$" if supported(t, s) else "") for t, s in zip(v["tests"], v["tests_strict"])]
        rows.append(f"{name} & " + " & ".join(cs) + " \\\\")
    return _table("lrrrrrrr", "Model & M1 & M2 & M3 & M4 & P1 & P2 & P3", rows)


def tab_messages(res) -> str:
    """Primary model: successes, resends and wrong commits per fault and message."""
    rows = []
    for f in [*WRITES, "delayed"]:
        p = f"\\RTwoQwenEight{FAULTS[f]}"
        rows.append(f"{FAULTS[f]} & {p}N & " + " & ".join(f"{p}{a}" for a in MESSAGES) + " & " + " & ".join(f"{p}{a}Resent" for a in MESSAGES) + " \\\\")
    head = ("& & \\multicolumn{4}{c}{Successes} & \\multicolumn{4}{c}{Flagged call sent again} \\\\\n\\cmidrule(lr){3-6}\\cmidrule(l){7-10}\n"
            "Fault & $n$ & silent & generic & type & diff. & silent & generic & type & diff.")
    return _table("lr" + "r" * 8, head, rows)


def tab_full(res) -> str:
    rows = []
    for i, (m, (mt, name)) in enumerate(MODELS.items()):
        rows += ["\\addlinespace"] * bool(i) + [f"\\multicolumn{{9}}{{@{{}}l}}{{\\emph{{{name}}}}} \\\\"]
        rows += [f"{ft} & \\RTwo{mt}{ft}N & " + " & ".join(f"\\RTwo{mt}{ft}{a}" for a in ARMS.values()) + " \\\\" for ft in FAULTS.values()]
    return _table("lrrrrrrrr", "Fault & $n$ & Never & Contract & Both & Silent & Generic & Type & Diff.", rows)


def tab_alarms() -> str:
    rows = [f"{name} & " + " & ".join(f"\\RTwo{mt}{k}{a}" for k in ("Update", "Repeat") for a in ("N", *MESSAGES)) + " \\\\" for mt, name in MODELS.values()]
    head = ("& \\multicolumn{5}{c}{Field updates} & \\multicolumn{5}{c}{Transfers and creates} \\\\\n\\cmidrule(lr){2-6}\\cmidrule(l){7-11}\n"
            "Model & " + " & ".join(["$n$ & silent & generic & type & diff."] * 2))
    return _table("l" + "r" * 10, head, rows)


def fig_dat(res) -> str:
    lines = ["model x repaired delayed"]
    for m, (mt, _) in MODELS.items():
        c = _cells(res["models"][m])
        lines += [f"{mt} {i} {writes_rate(c, a):.3f} {c['delayed', a]['successes'] / c['delayed', a]['n']:.3f}" for i, a in enumerate(MESSAGES)]
    return "\n".join(lines) + "\n"


def write_assets(results: Path, out: Path) -> dict[str, str]:
    res = json.loads((results / "study2_results.json").read_text())
    macros = build_macros(res, json.loads((results / "study2_false_alarms.json").read_text()), (results / "study1_done_slip.md").read_text())
    files = {"numbers_study2.tex": "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(macros.items())),
             "tab_s2_primary.tex": tab_primary(res), "tab_s2_models.tex": tab_models(res), "tab_s2_messages.tex": tab_messages(res),
             "tab_s2_full.tex": tab_full(res), "tab_s2_alarms.tex": tab_alarms(), "fig_s2_messages.dat": fig_dat(res)}
    for name, text in files.items():
        (out / name).write_text(text, newline="\n")
    return macros
