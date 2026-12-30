# Study 1: effect of the wrong-format "done" reply

Checked on 2026-12-30 from the published logs (10.5281/zenodo.24585902) with `results/study1_done_slip.py`. Nothing published was changed.

**The issue.** Some replies said the task was finished with `{"tool": "done"}` instead of `{"done": true}`. Study 1 counted this as an invalid action, as its pre-registration implied, and three in a row ended the episode as a failure. The published numbers follow that rule, but part of what they show is a formatting slip, not a failed task.

**The check.** Every episode is replayed from its logged replies and stopped at its first such reply. Under the old rule the replay reproduces all 3,420 Haiku and 6,840 Qwen3-8B episodes, and 6,830 of 6,840 Qwen3-4B episodes. The other 10 are failures in both.

| | Haiku | Qwen3-8B | Qwen3-4B |
|---|---|---|---|
| Episodes with the slip | 0 | 292 (4.3%) | 2,070 (30.3%) |
| P1, published / slip accepted | +0.842 / same | +0.133 / +0.144 | +0.004 / +0.008 |
| P2 | +0.183 / same | +0.058 / +0.058 | -0.017 / -0.017 |
| P3 | +0.250 / same | +0.044 / +0.054 | **-0.077 / -0.013** |

**What holds.** All three confirmatory results on Qwen3-8B: P1 (Holm p 0.0003), P2 (0.064, not significant) and P3 (0.0014, now 0.0003). Everything on Haiku.

**What does not hold.**
1. "On the smallest [model] the combined check lowers success" (abstract, results, discussion). P3 on Qwen3-4B goes from -0.077 [-0.092, -0.061] to -0.013 [-0.024, -0.001], Holm p 0.19. On delayed writes the drop is 0.875 to 0.800, not 0.792 to 0.308.
2. "Flagging every step hurt the small models on clean tasks" (results, discussion). `never` vs `always` on clean: Qwen3-8B 0.767 vs 0.692 as published, 0.767 vs 0.792 with the slip accepted. Qwen3-4B 0.792 vs 0.225, and 0.875 vs 0.825.
3. The parse-failure count for Qwen3-4B (1,895 of 6,840) is almost entirely this slip; 7 remain.

The updated paper should correct these and say why.
