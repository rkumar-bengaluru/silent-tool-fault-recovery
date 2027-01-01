# Study 2 pre-registration: does saying what went wrong help a tool agent recover?

**Status: APPROVED by the owner on 2026-12-30, before any final run.** The frozen configs are `stfr/configs/frozen2_*.json`. When this file was approved, `testC` had not been run or inspected. Gemini was decided on 2026-12-31, before any final result was looked at (see Models).

Study 1 (`PREREGISTRATION.md`) varied what *triggers* recovery and kept the message fixed. Study 2 fixes the trigger at read-back and varies the *message*. It also repeats study 1's primary comparisons on 18 templates, and runs more models. The five changes were suggested by a reader of the preprint.

## Questions
1. After read-back flags a write, does naming the fault type, or giving the expected and actual state, improve recovery over study 1's generic notice?
2. Do these messages cause harm when the flag is a false alarm?
3. Do study 1's three primary results hold on 18 templates?
4. Does repair improve with model size, and does naming the fault help smaller models more? The second part is the reader's prediction, based on "Same Error, Different Recovery" (2611.11581).

## Design
- **Tasks:** sealed split `testC`, 180 tasks, 10 from each of 18 templates. Same 6 tools and 7 fault conditions as study 1.
- **Arms (7), all with `recover`:**

| Arm | Trigger | Message after a flag |
|---|---|---|
| `silent` | `on_readback` | none |
| `generic` | `on_readback` | "Its result may not match the real state." (study 1's notice) |
| `fault_type` | `on_readback` | one of: "The write appears not to have been applied." / "... to have been applied only in part." / "... to have been applied to the wrong field." |
| `diff` | `on_readback` | "Reading back the state found: ..." with the expected and actual values |
| `never` | `never` | none |
| `on_contract` | `on_contract` | generic |
| `readback_contract` | `readback_contract` | generic |

- Only the middle sentence of the notice changes. The full texts, and how they are built, are in the appendix.
- The fault type is worked out from the read-back difference, never from the injected label. A delayed write therefore gets a realistic but wrong message.
- `never` and `silent` give the same episodes by construction (348 of 348 on `dev2`, for every model). Both are kept so each comparison names its own baseline. They are not independent samples, and a table that shows both says so.
- **Seeds:** 200 and 201; the two closed models also use 202. None was used in study 1 or in development. Haiku takes no seed, so its three "seeds" are three repeats, and the paper calls them that. The same goes for Gemini if its endpoint takes no seed.
- **Size per model:** 1,160 (task, fault) pairs. Partial writes need a transfer or a create, so they exist in 8 of 18 templates and 100 of 180 pairs are skipped. No other fault is skipped: every template has an eligible call for it. That is 16,240 episodes with 2 seeds, or 24,360 with 3. These are not independent draws: the arms of one (task, fault, seed) share every reply up to the first flag. That makes the design paired, and the template is the unit of analysis.
- **Sampling:** all Qwen models use top_p 0.95 and top_k 20. Ollama sets these by default for Qwen3, so the OpenRouter configs set the same values. The first 14B check on `dev2` (2026-12-29) did not.
- **Haiku** gets study 1's settings through OpenRouter: thinking off, low effort, at most 1,024 output tokens, no JSON mode. It takes no seed or temperature.
- **Local models:** Ollama 0.40.1, context 8,192 and at most 1,024 output tokens, set in the frozen configs. The `dev2` runs used Ollama's default context of 4,096, and the longest call took 3,664. Ollama cuts longer prompts without an error, so the limit was raised. The version is checked before and after each run, and any call above 8,000 tokens is reported.
- **Reply cache:** a saved reply is reused only if the whole request is identical: model name, every message, temperature, top_p, top_k, seed, token limits and provider endpoint. Any change to these makes a new request. The key does not cover the Ollama version or the weights behind a model name, so the version and the model digest are recorded before and after each local run.
- **Settings:** temperature 0.7 where the provider accepts one, thinking off, 15 steps at most, contract and read-back as in study 1.

## Models

| Model | Where | Precision | Role |
|---|---|---|---|
| Qwen3 8B | this Mac, Ollama | 8-bit | **primary** for M1-M4 and P1-P3 |
| Qwen3 4B | this Mac, Ollama | 8-bit | size ladder |
| Qwen3 14B, 32B | OpenRouter, DeepInfra only | 8-bit | size ladder |
| Llama 3.1 8B | OpenRouter, DeepInfra only | 8-bit | second open family |
| Gemma 3 12B | OpenRouter, DeepInfra only | 16-bit | third open family |
| Claude Haiku 5.5 | OpenRouter, Anthropic only | n/a | closed model, 3 seeds |
| Gemini 3.1 Flash-Lite | OpenRouter, Google AI Studio only | n/a | second closed model, 3 seeds |

- 32B replaces the suggested 30B, because Qwen3-30B is a mixture-of-experts model and would mix architecture with size.
- **Gemini is decided last, on budget only.** Its design is fixed here. The exact version string is committed to this file before its run. To keep the choice independent of the results, **no outcome of any final run is computed or looked at until the Gemini decision is committed**. Until then only progress, errors and cost are checked. If it is not run, the paper says so, and the reader's request for a second frontier model is then only met by repeating Haiku with 3 seeds. Adding Gemini may need a config or a client. No other code changes for it, and the commit is reported.
  - **Decision, 2026-12-31: yes.** `google/gemini-3.1-flash-lite`, standard endpoint `google-ai-studio`, at most $25 for its trial and final run together. It was chosen for price, and because its thinking can be turned off as for the other models. Five final runs were complete and Qwen3 8B was running, and none of their results had been computed or looked at. It runs through OpenRouter, not with a separate key as first planned, and alongside the Qwen3 runs on the Mac, not after them.
  - Its `dev2` trial (2026-12-31, $0.69 with the connection check) needed no fix. About 3% of its replies were invalid, mostly two JSON objects in one reply. They count as invalid actions, as for every model. The other five OpenRouter runs were analysed after the decision above and before this run. Its config is the trial's, with split `testC` and seeds 200 to 202.
  - It is a small model too, so the paper still does not claim results for the largest closed models.
- Haiku is the small model of its family, so the paper does not claim results for the largest closed models. It is not a point on the size ladder.
- No model is dropped because of its results.
- **Why both Llama and Gemma.** The reader suggested one of them. Llama 3.1 8B came first, and on `dev2` it solved only 20 of 54 tasks with no fault (Qwen3 8B: 52), because it often used wrong record ids or made extra changes. A failure under a fault is then hard to blame on the fault. Gemma 3 12B was added on 2026-12-30 for that reason, before it had been run and before any `testC` run. Llama stays, because dropping it for a low score would be choosing results. Both are reported, whatever Gemma's score. Llama is reported for completeness and is not used to support or refute M1-M4.

## Primary comparisons
All tests are two-sided. "Writes" means dropped, wrong and partial writes, pooled. Delayed writes are never in that pool. `silent` and `never` are both no-message baselines.

**Family M, messages (Qwen3 8B)**

| | Comparison | Faults | Expected |
|---|---|---|---|
| M1 | `fault_type` vs `generic` | writes | higher success |
| M2 | `diff` vs `generic` | writes | higher success |
| M3 | `diff` vs `fault_type` | writes | higher success, mostly from wrong-field writes |
| M4 | `diff` vs `silent` | delayed | lower success (harm) |

- M4 tests the **total** harm of a false alarm that carries the detailed message. It does not show that the detail itself does harm: a generic false alarm already lowered success on `dev2` (52 to 46). The added harm of detail is D3 and D4 below, which are secondary because 18 templates cannot detect an effect of that size.

**Family P, study 1 repeated (Qwen3 8B)**

| | Comparison | Faults | Study 1, 8B |
|---|---|---|---|
| P1 | `generic` (study 1's `on_readback`) vs `on_contract` | writes | +0.133, Holm p 0.0003 |
| P2 | `on_contract` vs `never` | silent reads | +0.058, Holm p 0.064 |
| P3 | `readback_contract` vs `never` | all 7 | +0.044, Holm p 0.0014 |

**Family S, size (Qwen3 4B, 8B, 14B, 32B)**

| | Quantity, compared across size | Faults | Expected |
|---|---|---|---|
| S1 | success with `generic` | writes | rises with size |
| S2 | gain of `fault_type` over `generic` | writes | falls with size (the reader's prediction) |

- For S1 and S2, each template gets one number: a linear contrast over the four sizes in order, with weights -3, -1, 1, 3, scaled to the change per step up the ladder.
- The weights treat the three steps as equal. That is roughly true on a log scale: the sizes grow by factors of 2.0, 1.8 and 2.3.
- **The ladder has two environments.** 4B and 8B run on Ollama on this Mac, 14B and 32B on DeepInfra through OpenRouter. S1 and S2 therefore describe this ladder as it was run, and are not estimates of a pure effect of size. The change from 4B to 8B and from 14B to 32B, each within one environment, is reported next to them, with 95% intervals and no test.
- **The baseline matters for S2.** Against `silent`, the gain is close to the repair rate itself, since almost nothing is repaired in silence, so it may well rise with size. The gain over `silent` is reported next to S2.

**Statistics**
- **Weighting:** within a template, every (task, fault, seed) pair counts equally, and the 18 template means then count equally. Fault kinds are not averaged first. In a template with partial writes they are one third of its pairs. The code is `_task_diffs` in `stfr/stats.py`, as of the freeze commit.
- Sign-flip permutation test on template means (10,000 flips, seed 0), and a 95% bootstrap interval that resamples templates. Holm correction within each family.
- The three families answer separate questions, so there is no correction across them. Over all nine primaries, the chance of at least one false positive can therefore reach about 14%. The paper says this.
- **Sensitivity:** each M and P comparison is also given with an interval that resamples tasks, as study 1 did. It ignores that tasks share templates, is labelled that way, and decides nothing.

**What we will conclude** (fixed now, so that it is not chosen after the results)
- **Which score decides.** The study asks whether the agent repaired the state, not whether it closed the task in the right format. So the main score, which accepts `"tool": "done"`, decides, and the stricter score is the check. A primary is called supported only if its Holm p is below 0.05 under the main score and the difference has the same sign under the stricter score. If the signs differ, the paper says the result depends on the finishing rule, and the abstract makes no claim from it.
- **Size.** Any claim that repair rises with size, or that larger models gain less from naming the fault, rests on the two within-environment steps. It is made only if S1 (S2) is supported and both steps have that sign under the main score. Otherwise the paper reports differences between these four runs, not an effect of size.
- **S2 is not independent of S1.** If success with `fault_type` is about the same at every size, the gain shrinks because `generic` improves, and the paper says so.
- **Study 1's results.** P1, P2 or P3 is called repeated if it is supported and has study 1's sign.
- **A pooled result is described by the faults behind it.** M1-M3 are always shown with dropped writes only and wrong-field writes only. If only one kind improves, the paper says that kind, not "recovery" in general.
- **No significant difference** is not read as no difference. The interval is reported. A null M4 is uninformative, not evidence of no harm.
- **A run that cannot be completed** with its frozen config, for example because the endpoint is withdrawn, is not analysed and is reported as not run. If it is a ladder model, S1 and S2 are not tested.

## Secondary and descriptive
- M1-M4 and P1-P3 for every other model, with Holm within model and family, labelled exploratory.
- M1-M3 on dropped writes only and on wrong-field writes only, and every other comparison per fault, with the number of templates (8 for partial writes).
- On delayed writes, with intervals and no test: D1 `generic` vs `silent`, D2 `fault_type` vs `silent`, D3 `fault_type` vs `generic`, D4 `diff` vs `generic`.
- Per fault and arm: wrong commits, duplicate writes, extra calls, invalid replies, tokens, episodes where the fault was never applied, and how often the agent sent the flagged write again unchanged. The last helps to explain partial writes: sending a half-applied transfer again takes the money twice.

## Scoring rules
- **Success** is as in study 1: the agent finishes, every goal holds, and nothing else changed.
- **Changed from study 1:** a reply with `"tool": "done"` now counts as finishing. Study 1 treated it as an invalid action.
  - Decided on 2026-12-30, after the first `dev2` message run and before any `testC` run. 159 of its 744 episodes made this slip, 3 of them in the `silent` arm.
  - Every primary is also reported with those episodes counted as failures. That is stricter than study 1's rule, under which some agents went on after the error. A result that holds under only one rule is described that way.
  - Only the exact tool name `"done"` counts. `"tool": "finish"`, `"done": "true"` and an empty tool name are still invalid actions. The rule is the same in every arm, and it applies whether or not the goal holds at that point: ending early with the wrong state is a wrong commit.
- Three invalid replies in a row still end the episode as a failure.
- Pairs with no eligible call are skipped in every arm. Episodes where the fault was never applied are kept, because the agent's own path decided that. The fault comes before the first flag on it, so on `dev2` their number was the same in every arm.

## What we already know from `dev2`
Qwen3 8B, 54 tasks, one seed. These results shaped the hypotheses above, so `dev2` is not evidence for them. All numbers here use the new finishing rule. The first message run in `results/study2_runs.md` has lower ones, because it used study 1's rule.

| Fault | n | silent | generic | fault_type | diff |
|---|---|---|---|---|---|
| dropped write | 54 | 1 | 17 | 51 | 50 |
| wrong field | 54 | 0 | 0 | 5 | 19 |
| partial write | 24 | 0 | 0 | 0 | 0 |
| delayed | 54 | 52 | 46 | 40 | 40 |

| | Difference | 95% interval | SD over templates | Smallest detectable difference |
|---|---|---|---|---|
| M1 | +0.306 | [0.238, 0.380] | 0.155 | 0.122 |
| M2 | +0.398 | [0.324, 0.475] | 0.166 | 0.131 |
| M3 | +0.093 | [0.052, 0.133] | 0.091 | 0.072 |
| M4 | -0.222 | [-0.370, -0.093] | 0.302 | 0.238 |
| P1 | +0.123 | [0.071, 0.179] | 0.124 | 0.095 |
| P2 | +0.037 | [0.000, 0.093] | 0.108 | 0.082 |
| P3 | +0.035 | [0.014, 0.057] | 0.049 | 0.037 |

- The last column uses 18 templates, 80% power and the strictest Holm step (alpha 0.0125 for M, 0.0167 for P). It uses a normal approximation, which is about 9% too small with 18 templates. It is still probably cautious overall: `dev2` has 3 tasks per template and one seed, `testC` has 10 and two.
- **M4 is the weakest test.** Its `dev2` effect is slightly below what we can reliably detect.
- **P2 will probably not reach significance**, as in study 1. Only 2 of 18 templates moved on `dev2`, and a sign-flip test needs at least 7 moving the same way to get below 0.0167. The contract flags 22 of 54 wrong reads, but success moves only from 36 to 38, because the agent rarely acts on the flag. It stays a primary because it repeats study 1.
- **Two results depend on the finishing rule.** With wrong-format endings counted as failures, M3 falls to +0.031 [-0.062, 0.120] and P3 changes sign to -0.037 [-0.073, -0.001]. M1, M2, M4 and P1 keep their direction, and their intervals exclude 0 under both rules.
- **S1** on `dev2`: 0.025, 0.130, 0.040, 0.241 from 4B to 32B, +0.056 per step [0.036, 0.077], smallest detectable 0.033.
- **S2** on `dev2`: 0.364, 0.306, 0.380, 0.167, -0.052 per step [-0.077, -0.024], smallest detectable 0.043. The fall is not steady and comes mostly from 32B. With wrong-format endings counted as failures it changes sign, to +0.025 [0.001, 0.049], because 4B makes that slip most.

**All models on `dev2`**, one seed, successes out of 54 (24 for partial):

| Model | No fault | Dropped: silent / generic / fault_type / diff | Wrong field | Partial | Delayed |
|---|---|---|---|---|---|
| Qwen3 4B | 52 | 1 / 3 / 47 / 48 | 0 / 0 / 3 / 16 | 0 / 0 / 0 / 0 | 52 / 48 / 42 / 42 |
| Qwen3 8B | 52 | 1 / 17 / 51 / 50 | 0 / 0 / 5 / 19 | 0 / 0 / 0 / 0 | 52 / 46 / 40 / 40 |
| Qwen3 14B | 47 | 1 / 5 / 47 / 47 | 0 / 0 / 8 / 43 | 0 / 0 / 0 / 0 | 47 / 44 / 36 / 35 |
| Qwen3 32B | 49 | 1 / 27 / 48 / 47 | 0 / 3 / 4 / 26 | 0 / 0 / 0 / 0 | 49 / 48 / 39 / 39 |
| Llama 3.1 8B | 20 | 3 / 9 / 14 / 13 | 0 / 1 / 3 / 7 | 1 / 2 / 1 / 1 | 21 / 16 / 21 / 15 |
| Gemma 3 12B | 45 | 3 / 14 / 44 / 42 | 0 / 0 / 1 / 2 | 0 / 0 / 1 / 5 | 45 / 41 / 35 / 39 |
| Haiku 5.5 | 54 | 2 / 52 / 53 / 52 | 1 / 43 / 53 / 50 | 0 / 6 / 15 / 13 | 54 / 43 / 43 / 44 |

**Changed after seeing `dev2`:** a template is now a problem only if it never succeeds on clean. The first rule also rejected templates that always succeed, but 14 of 18 did so with Qwen3 8B. High clean success is wanted, because a failure can then be blamed on the fault. Templates and splits did not change. The rule was applied to Qwen3 8B. In the one-seed trials (3 tasks per template) the `discount` template got 0 of 3 on clean with 14B, 32B, Llama and Gemma, `cancel_order` with 14B and Llama, and six more with Llama only. They stay in for every model.

## Before the freeze
1. Done, except for Gemini, whose trial comes before its own run: one `dev2` trial per model with all 7 arms and 7 faults. Only client or reply-format problems may be fixed. **The four messages do not change.**
2. Done: the comparisons, the size contrast, the stricter score and the secondary analyses are in `stfr/study2.py`, with tests. Study 2 is analysed only with this file.
3. Done: the `dev2` estimates are filled in. Then owner approval, commit, and frozen configs named `frozen2_*.json`. They are the `dev2_full_*` configs with split `testC` and the final seeds, and for the local models the context and output limits above.

## Final runs
- Order: the OpenRouter models first (Llama, Gemma, 14B, 32B, Haiku), then Qwen3 8B and 4B on the Mac, then Gemini if approved. The order is practical: the Mac runs take over a day and need most of its memory. The primary model therefore runs after others have finished, so nothing in this file, the code or the configs changes once the first final run starts, except as stated here. One run per model. The owner checks the OpenRouter credit before the first paid run.
- If a run stops for a technical reason, it is restarted with the same config, and finished replies come from the cache. The commit is the same too, unless the stop was caused by a bug, in which case the fix is described. Both run directories are kept and the restart is reported.
- **Time and cost, estimated:** about 25 to 29 hours for 8B on this Mac, and about 12 for 4B. The paid final runs come to about $10 without Gemini, scaled from the real cost of the `dev2` runs: 14B $1.40, 32B $1.00, Llama $0.60, Gemma $0.55, Haiku $6.00. All development runs together cost $1.21.

## Limits to state in the paper
- `testC` has new tasks from the same 18 templates used in development. It tests new instances, not new kinds of task.
- A mock service with 6 tools and injected faults.
- Length goes with content: the notices average 197 characters for `generic`, 205 for `fault_type` and 249 for `diff`, so the effect of more information cannot be fully separated from that of a longer message.
- Two differences from 2611.11581: our fault type is inferred and can be wrong, where theirs was the injected kind, and ours adds no fault-specific advice.
- The size ladder has two environments: 4B and 8B on Ollama on a Mac, 14B and 32B on DeepInfra. No model runs in both, so a difference between 8B and 14B can come from size or from environment. Only the comparisons within one environment are free of this.
- P1-P3 are not an exact repeat: 8-bit instead of 4-bit weights, new templates, and the changed finishing rule.

## Appendix: the messages
**Template.** Sent as a user message right after the result of the flagged step. `{k}` is the step number, `{tool}` the tool name:

> NOTICE: a check flagged a possible problem with step {k} ({tool}). {info} Decide how to continue: you may re-read state, re-issue the call, or change your plan.

**`{info}` in each arm**
- `silent`: no message at all.
- `generic`: "Its result may not match the real state."
- `fault_type`: "The write appears not to have been applied." or "The write appears to have been applied only in part." or "The write appears to have been applied to the wrong field."
- `diff`: "Reading back the state found: {diffs}."

**How `{diffs}` is written**
- One entry per difference, joined with "; ". Nothing is shortened or left out.
- A field: `inventory/i1/stock should be 40 but is 17`. A missing field: `orders/o6/qty should be 1 but is missing`. A record: `orders/o6 should exist but does not`, or `orders/o2 should not exist but does`.
- Values are written as JSON, so text has quotes and a value of the wrong type is shown as it is stored.
- Records are in order of collection and id, and fields in the order the record stores them. Every field of each record the write touches is compared, not only the requested one.
- Example, wrong field: "Reading back the state found: inventory/i1/price should be 20 but is 40; inventory/i1/stock should be 40 but is 17."

**How the fault type is chosen**, first match wins, from the request, the state before it and the read-back:
1. Wrong field: the call was `update_field`, and another field of that record is not what it should be and now holds the requested value. This wins although the requested field is unchanged too.
2. Applied in part: at least one expected value holds now that did not hold before.
3. Not applied: everything else.

On `dev2`, over all models, the label was right for 368 of 368 dropped, 354 of 357 wrong-field and 164 of 168 partial writes. Delayed writes were called "not applied" 522 times and "applied in part" twice.

**Timing of delayed writes.** The write takes effect at once in the real state, which is what is graded. Reads show the old record during the agent's next 2 calls, whatever they are, and the new one after that. Read-back happens right after the write, so it always sees the old record. An agent that re-reads at once also sees it, which seems to confirm the false alarm. Waiting is not possible, but two other calls have the same effect.

**Known false alarm.** Read-back also flags a transfer from an account to itself. This is study 1's detector, unchanged.
