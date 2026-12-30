# Study 2 backlog: five suggestions from a reader of the preprint

All five get done, one at a time, in this order. Each item ends with a review before the next starts.

**Setup** — status: done
- Create branch `study-2` from `main` and commit this backlog as `BACKLOG.md`, with a status per item.
- Study 1 stays frozen: its splits, configs, `results.json` and `PREREGISTRATION.md` don't change.

**What the reader asked for, and what satisfies it** (check this list before each final run and before sending the paper)
- (1) Trigger held fixed; say nothing, the fault type, or what differs from the expected state: item 2, messages `silent`, `fault_type`, `diff`, plus study 1's `generic`. His prediction is about the *smaller* models, so all four messages also run on 4B.
- (2) Qwen 4B/8B/14B/30B, does repair scale with capability: item 3. 32B replaces 30B; tell him why.
- (3) Gemma or Llama: item 4.
- (4) A second frontier model with several seeds: item 5, at least 3 seeds, and the same for Haiku.
- (5) 15-20 templates, so study 1's result is more robust: item 1 has 18. **The final runs must therefore repeat study 1's three primary comparisons**, not only compare messages.

**1. More task templates (suggestion 5)** — status: done (2026-12-29)
- Grow from 6 to 18 templates in `stfr/tasks.py`, with at least 6 using a transfer or create (only 2 do now), so partial writes are properly tested.
- Generate new splits `dev2` and sealed `testC`. `testB` can't serve: it has the same 6 templates.
- Record each task's template, and cluster the statistics by template instead of by task.
- Done when: every reference solution passes the grader, the old split hashes still match, and a Qwen3-8B dev run shows no template that always or never succeeds on clean.
- Rule changed on 2026-12-29, after seeing the `dev2` results and before any `testC` run: only a template that never succeeds is a problem. 14 of 18 templates succeeded 6 out of 6 times on clean with Qwen3-8B, and none 0 out of 6. High clean success is wanted here, because a failure under a fault can then be blamed on the fault. The templates and splits were not changed. `PREREGISTRATION-2.md` must state this.
- Runs: `results/study2_runs.md`.

**2. Vary the recovery message (suggestion 1)** — status: in progress
- Fix the trigger to `on_readback` and vary only the message: silent, current generic NOTICE, fault type, expected vs actual state.
- Work out the fault type from the read-back difference, never from the injected label, which a real system wouldn't have. False alarms on delayed writes then get a realistic wrong message.
- Try the wording on `dev2` only, then freeze it.
- The final configs have 7 arms: the four messages, plus `never`, `on_contract` and `readback_contract` with the generic message. The last three repeat study 1's P1-P3 on 18 templates. They cost about 3% more model episodes, because they share almost every episode with the message arms.
- Partial writes exist in only 8 of the 18 templates, so report that number next to their result.
- Our fault type comes from read-back and gives no advice on what to do. The related paper's condition used the injected kind and added guidance. State both differences.
- Rule changed on 2026-12-30, after the first `dev2` message run and before any `testC` run: a reply with `"tool": "done"` now ends the episode as finished. Study 1 counted it as an invalid action. In that run 159 of 744 episodes made this slip, 3 of them in the silent arm. 128 ended in `parse_failure`, none of them silent, so the old rule mostly penalised the arms that send a message. `PREREGISTRATION-2.md` must state this, and the final results must also be reported with these episodes counted as failures. That is stricter than study 1's rule, under which some agents went on after the error.
- Write `PREREGISTRATION-2.md` for approval: hypotheses, primary tests, models, seeds, and power at 18 templates.
- Done when: it is approved and committed, and the Qwen3-8B final run on `testC` is complete.

**3. Qwen size ladder (suggestion 2)** — status: to do
- Run 4B, 8B, 14B and a ~30B model on the same frozen design. I suggest the dense 32B, because 30B is mixture-of-experts and would blur the size comparison.
- 14B and up won't fit this laptop's 6 GB GPU, so they need a rented GPU or a hosted API. Use one quantisation across the ladder.
- Decided: 14B and 32B run on OpenRouter (DeepInfra, 8-bit); 4B and 8B run on the Mac at 8-bit, because OpenRouter does not have them. 14B is not run on both (decided 2026-12-30): the paper states that the ladder has two environments, and reports 4B to 8B and 14B to 32B separately.

**4. Second open family (suggestion 3)** — status: to do
- Run one Gemma or Llama model close to 8B, same design and seeds. Check its JSON parse-failure rate on `dev2` first.
- Decided 2026-12-30: run both Llama 3.1 8B and Gemma 3 12B. Llama is weak even without faults (20 of 54 on `dev2`), but it stays, so that no model is dropped for its results.

**5. Second frontier model (suggestion 4)** — status: to do
- Add a Gemini client with the existing cache and spend cap. Run it and Haiku with at least 3 seeds each.

**Evidence for Zenodo** (collected during every item, not at the end)
- Keep every run directory in `results/runs/` (config, episodes, summary), dev and failed runs included. It is not in git, so back it up after each item.
- For each run, record the commit, machine, OS, Ollama version, model digest and context size in `results/study2_runs.md`.
- Keep the frozen configs, `PREREGISTRATION-2.md` and the split hashes in git.

**Then, in this order**
1. Aggregate the final runs and publish the study 2 logs and code on Zenodo.
2. Update the paper with study 2, citing the new DOIs. Also correct study 1's two Qwen3-4B/8B statements affected by the wrong-format "done" reply (`results/study1_done_slip.md`).
3. Send the paper to the reader who made the suggestions, for review.

**Open decisions**
- Gemini: version and budget are decided last, on budget only, with our own key. The rest of its design is fixed in `PREREGISTRATION-2.md`. The owner checks the OpenRouter credit before the first paid run.
- Haiku runs through OpenRouter, Anthropic's endpoint only (decided 2026-12-30).
