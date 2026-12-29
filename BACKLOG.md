# Study 2 backlog: five suggestions from a reader of the preprint

All five get done, one at a time, in this order. Each item ends with a review before the next starts.

**Setup** — status: done
- Create branch `study-2` from `main` and commit this backlog as `BACKLOG.md`, with a status per item.
- Study 1 stays frozen: its splits, configs, `results.json` and `PREREGISTRATION.md` don't change.

**1. More task templates (suggestion 5)** — status: in progress
- Grow from 6 to 18 templates in `stfr/tasks.py`, with at least 6 using a transfer or create (only 2 do now), so partial writes are properly tested.
- Generate new splits `dev2` and sealed `testC`. `testB` can't serve: it has the same 6 templates.
- Record each task's template, and cluster the statistics by template instead of by task.
- Done when: every reference solution passes the grader, the old split hashes still match, and a Qwen3-8B dev run shows no template that always or never succeeds on clean.

**2. Vary the recovery message (suggestion 1)** — status: to do
- Fix the trigger to `on_readback` and vary only the message: silent, current generic NOTICE, fault type, expected vs actual state.
- Work out the fault type from the read-back difference, never from the injected label, which a real system wouldn't have. False alarms on delayed writes then get a realistic wrong message.
- Try the wording on `dev2` only, then freeze it.
- Write `PREREGISTRATION-2.md` for approval: hypotheses, primary tests, models, seeds, and power at 18 templates.
- Done when: it is approved and committed, and the Qwen3-8B final run on `testC` is complete.

**3. Qwen size ladder (suggestion 2)** — status: to do
- Run 4B, 8B, 14B and a ~30B model on the same frozen design. I suggest the dense 32B, because 30B is mixture-of-experts and would blur the size comparison.
- 14B and up won't fit this laptop's 6 GB GPU, so they need a rented GPU or a hosted API. Use one quantisation across the ladder.

**4. Second open family (suggestion 3)** — status: to do
- Run one Gemma or Llama model close to 8B, same design and seeds. Check its JSON parse-failure rate on `dev2` first.

**5. Second frontier model (suggestion 4)** — status: to do
- Add a Gemini client with the existing cache and spend cap. Run it and Haiku with at least 3 seeds each.

**Then:** update the paper with study 2, and release new logs and code.

**Open decisions**
- Before item 3: rented GPU or hosted API, and a budget.
- Before item 5: Gemini API access and budget.
