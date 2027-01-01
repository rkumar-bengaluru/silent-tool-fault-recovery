# Study 2 run record

One entry per run. The run directories are in `results/runs/` (not in git); `results/study2_dev_runs.tar.gz` holds a copy, and the final set goes to Zenodo.

## dev-qwen3_8b-q4_K_M-20261229T140259710354Z
- Purpose: item 1 check, clean success per template on `dev2` (config `stfr/configs/dev2_clean.json`)
- Commit: `83b5f5851ba305ce78ff3af722f6ffcc23616784`, `stfr/` unmodified
- Machine: Apple M5, 24 GB, macOS 26.6.2
- Ollama: 0.40.1, llamacpp runner, 100% GPU, context 4096 (Ollama's default; not set by our code)
- Model digest: `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`
- Result: complete, 97/108 succeeded, 1,751 s. No template at 0/6; 14 of 18 at 6/6. Below 6/6: discount 1, cancel_order 3, qty_change 4, stock_move 5

## pilot-qwen_qwen3-14b-20261229T143049242871Z
- Purpose: first real OpenRouter calls (config `stfr/configs/dev2_clean_qwen3_14b.json`, 3 tasks, 1 seed)
- Commit: `7980bec`, `stfr/` unmodified
- Model: `qwen/qwen3-14b` on OpenRouter, endpoint `deepinfra/fp8`, no fallbacks, reasoning off, 1,024 max output tokens
- Result: complete, 2/3 succeeded, $0.0009

## dev-qwen_qwen3-14b-20261229T143104979586Z
- Purpose: clean success per template on `dev2` with 14B; 10 episodes at once
- Commit, model and endpoint: as in the pilot above; all 460 paid calls answered by DeepInfra
- Result: complete, 100/108 succeeded, 70 s, $0.041. No template at 0/6; 15 of 18 at 6/6. Below 6/6: cancel_order 2, discount 4, price_match 4

## dev-qwen3_8b-q8_0-20261229T144850700282Z
- Purpose: item 2 message wording test on `dev2`; 4 messages, the 4 faults that trigger read-back, seed 0 (config `stfr/configs/dev2_messages.json`)
- Commit: `340a1ac`, `stfr/` unmodified
- Machine: Apple M5, 24 GB, macOS 26.6.2; Ollama 0.40.1, llamacpp runner, context 4096 (Ollama's default)
- Model: `qwen3:8b-q8_0` (8-bit), digest `e56358ca25dd14db6853a9f68a92d717aaa6f0a94250a72d1a0f3d86a9f30130`
- Result: complete, 744/744, 13,572 s, $0. Successes, silent / generic / fault_type / diff:

  | Fault | n | As graded | Wrong-format "done" accepted |
  |---|---|---|---|
  | silent_drop | 54 | 1 / 14 / 45 / 42 | 1 / 18 / 51 / 49 |
  | silent_wrong | 54 | 0 / 0 / 3 / 11 | 0 / 0 / 5 / 19 |
  | silent_partial | 24 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
  | delayed | 54 | 52 / 24 / 29 / 31 | 52 / 42 / 40 / 37 |

- Parse failures: 128 episodes (generic 58, fault_type 32, diff 38, silent 0). In all 128 the agent reported completion as `"tool": "done"` or similar instead of `"done": true`. The last column regrades them on their final state as if they had finished; it is a post-hoc check, not a rerun
- Partial writes: never repaired. A common reply was to send the same transfer again, which debits the sender twice; the tools do allow a repair (`update_field` on the balance)
- 4 of 216 silent_wrong episodes never had the fault applied; they are counted as graded

## dev-qwen3_8b-q8_0-20261230T044623565301Z
- Purpose: the same config and seed as the run above, after `"tool": "done"` was accepted as finished
- Commit: `5f55c76ab548e9ee7866e5a459e8853dbd238e8a`, `stfr/` unmodified
- Machine and model: as in the run above, same digest
- Not a new sample: all replies came from the cache (0.6 s), so this shows only the effect of the rule
- Result: complete, 744/744, no parse failures, 17 hit the step budget. 159 episodes ended with the wrong-format "done" (silent / generic / fault_type / diff: 3 / 70 / 35 / 51). Successes in the same order:

  | Fault | n | New rule | Those episodes counted as failures |
  |---|---|---|---|
  | silent_drop | 54 | 1 / 17 / 51 / 50 | 1 / 14 / 45 / 42 |
  | silent_wrong | 54 | 0 / 0 / 5 / 19 | 0 / 0 / 3 / 11 |
  | silent_partial | 24 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
  | delayed | 54 | 52 / 46 / 40 / 40 | 52 / 24 / 29 / 31 |

## dev-qwen3_8b-q8_0-20261230T051342927154Z
- Purpose: practice run of the full study 2 design on `dev2`, seed 0 (config `stfr/configs/dev2_full_qwen3_8b.json`)
- Commit: `6ebf3d129f2fa3afd5e6c9c1799f925e50f56ed7`, `stfr/` unmodified at the start; analysis added while it ran
- Machine and model: as in the runs above, same digest
- Result: complete, 2,436/2,436, 2,190 s (message-arm replies came from the cache), no parse failures. Estimates are in `PREREGISTRATION-2.md`. Successes, never / on_contract / readback_contract / silent / generic / fault_type / diff:
  - clean (54): 52 in every arm. loud (54): 51 in every arm
  - silent_drop (54): 1 / 1 / 17 / 1 / 17 / 51 / 50. silent_wrong (54): 0 / 0 / 0 / 0 / 0 / 5 / 19. silent_partial (24): 0 in every arm
  - silent_read (54): 36 / 38 / 38 / 36 / 36 / 36 / 36. delayed (54): 52 / 52 / 46 / 52 / 46 / 40 / 40

## Qwen3 4B, full design on `dev2`
- Purpose: practice run, seed 0 (config `stfr/configs/dev2_full_qwen3_4b.json`)
- Commit: `3aaed53b54a3e305e8aac8c59c77af5ef8c53d48`, `stfr/` unmodified
- Machine: as above. Model: `qwen3:4b-q8_0` (8-bit), digest `6461746fd6b5a2327ba63d5cd1359af119852d82aa8c981efe948d1868a4dc20`
- First run `dev-qwen3_4b-q8_0-20261230T055022995734Z` (failed): stopped after 2,110 of 2,436 episodes and 5,434 s with a TypeError. A silent_wrong fault had written text into an account balance, and a later transfer from that account crashed the service. Fixed in `7288ea0a003eb349ab2a195e2d70fb66021624df`: the transfer now returns an error. The runs that finished never reached this case
- Second run `dev-qwen3_4b-q8_0-20261230T072142481891Z`, commit `7288ea0`: complete, 2,436/2,436, 891 s with the finished replies from the cache, no parse failures. Successes, never / on_contract / readback_contract / silent / generic / fault_type / diff:
  - clean (54): 52 in every arm. loud (54): 49 in every arm
  - silent_drop (54): 1 / 1 / 3 / 1 / 3 / 47 / 48. silent_wrong (54): 0 / 0 / 0 / 0 / 0 / 3 / 16. silent_partial (24): 0 in every arm
  - silent_read (54): 36 / 38 / 38 / 36 / 36 / 36 / 36. delayed (54): 52 / 52 / 48 / 52 / 48 / 42 / 42
- 939 of the 2,436 episodes ended with `"tool": "done"`. With those counted as failures, readback_contract vs never on delayed is -0.56 instead of -0.07

## dev-meta-llama_llama-3.1-8b-instruct-20261230T064304245488Z
- Purpose: practice run of the full design on `dev2`, seed 0 (config `stfr/configs/dev2_full_llama31_8b.json`), 10 workers
- Commit: `acaf1ebd7de962fe7f33ac39cc38f29b6398d809`, `stfr/` unmodified. All 4,357 paid calls answered by DeepInfra (8-bit)
- Result: complete, 2,436/2,436, 451 s, $0.089. Successes, never / on_contract / readback_contract / silent / generic / fault_type / diff:
  - clean (54): 20 in every arm. loud (54): 14 in every arm
  - silent_drop (54): 3 / 3 / 9 / 3 / 9 / 14 / 13. silent_wrong (54): 0 / 0 / 1 / 0 / 1 / 3 / 7. silent_partial (24): 1 / 1 / 2 / 1 / 2 / 1 / 1
  - silent_read (54): 17 / 18 / 18 / 17 / 17 / 17 / 17. delayed (54): 21 / 21 / 16 / 21 / 16 / 21 / 15
- Low success without any fault: 8 of 18 templates 0/3 on clean. The logs show wrong record ids and extra changes, not a format or client problem

## dev-qwen_qwen3-32b-20261230T065035237457Z
- Purpose: as above (config `stfr/configs/dev2_full_qwen3_32b.json`), top_p 0.95 and top_k 20, 10 workers
- Commit: `acaf1ebd7de962fe7f33ac39cc38f29b6398d809`, `stfr/` unmodified. All 2,108 paid calls answered by DeepInfra (8-bit)
- Result: complete, 2,436/2,436, 1,302 s, $0.152, every episode ended as done. Successes, never / on_contract / readback_contract / silent / generic / fault_type / diff:
  - clean (54): 49 in every arm. loud (54): 47 in every arm
  - silent_drop (54): 1 / 1 / 27 / 1 / 27 / 48 / 47. silent_wrong (54): 0 / 0 / 5 / 0 / 3 / 4 / 26. silent_partial (24): 0 in every arm
  - silent_read (54): 37 / 38 / 38 / 37 / 37 / 37 / 37. delayed (54): 49 / 49 / 48 / 49 / 48 / 39 / 39

## dev-qwen_qwen3-14b-20261230T071217072875Z (failed)
- Commit: `5a401892cb12e35bbfbfe5214e1928d82c97e27a`. Stopped after 240 s with 0 episodes logged, 53 paid calls, $0.005: DeepInfra returned HTTP 429 for longer than the client's 100 s of retries
- Fix: retries now cover about 14 minutes (`00aa4d3d303602ce31794c9417b69602ecbdce89`), and 14B uses 5 workers

## pilot-anthropic_claude-haiku-5.5-20261230T071634353050Z
- Purpose: check Haiku's settings through OpenRouter; 3 tasks. Commit: `5a401892cb12e35bbfbfe5214e1928d82c97e27a`
- Result: complete, 133/133 ended as done, 100 succeeded, $0.029, all 153 paid calls answered by Anthropic

## dev-anthropic_claude-haiku-5.5-20261230T071740581432Z
- Purpose: practice run of the full design on `dev2`, seed 0 (config `stfr/configs/dev2_full_haiku55.json`). Commit: `00aa4d3`
- Result: complete, 2,436/2,436, 549 s, $0.600, all 2,932 paid calls answered by Anthropic. Successes, never / on_contract / readback_contract / silent / generic / fault_type / diff:
  - clean (54) and loud (54): 54 in every arm
  - silent_drop (54): 2 / 2 / 52 / 2 / 52 / 53 / 52. silent_wrong (54): 1 / 1 / 23 / 1 / 43 / 53 / 50. silent_partial (24): 0 / 0 / 2 / 0 / 6 / 15 / 13
  - silent_read (54): 35 / 45 / 45 / 35 / 35 / 35 / 35. delayed (54): 54 / 54 / 43 / 54 / 43 / 43 / 44

## dev-qwen_qwen3-14b-20261230T072650116576Z
- Purpose: as above (config `stfr/configs/dev2_full_qwen3_14b.json`), top_p 0.95 and top_k 20, 5 workers. Commit: `050621c`
- Result: complete, 2,436/2,436, 1,157 s, $0.209, all 1,845 paid calls answered by DeepInfra (8-bit), every episode ended as done. Same order:
  - clean (54) and loud (54): 47 in every arm
  - silent_drop (54): 1 / 1 / 5 / 1 / 5 / 47 / 47. silent_wrong (54): 0 / 0 / 2 / 0 / 0 / 8 / 43. silent_partial (24): 0 in every arm
  - silent_read (54): 34 in every arm. delayed (54): 47 / 47 / 44 / 47 / 44 / 36 / 35

## Size ladder on `dev2` (4B, 8B, 14B, 32B; the four runs above)
| Silent writes | 4B | 8B | 14B | 32B | Change per step | Wrong-format endings as failures |
|---|---|---|---|---|---|---|
| S1, success with generic | 0.025 | 0.130 | 0.040 | 0.241 | +0.056 [0.036, 0.077] | +0.053 [0.034, 0.073] |
| S2, fault_type minus generic | 0.364 | 0.306 | 0.380 | 0.167 | -0.052 [-0.077, -0.024] | **+0.025 [0.001, 0.049]** |
| fault_type minus silent | 0.383 | 0.429 | 0.414 | 0.401 | +0.004 [-0.013, 0.020] | +0.076 [0.052, 0.104] |

## dev-google_gemma-3-12b-it-20261230T074613832998Z
- Purpose: practice run of the full design on `dev2`, seed 0 (config `stfr/configs/dev2_full_gemma3_12b.json`), 5 workers. Commit: `f5f98e6`
- Result: complete, 2,436/2,436, 1,246 s, $0.082, all 1,739 paid calls answered by DeepInfra (16-bit), every episode ended as done. Successes, never / on_contract / readback_contract / silent / generic / fault_type / diff:
  - clean (54): 45 in every arm. loud (54): 39 in every arm
  - silent_drop (54): 3 / 3 / 14 / 3 / 14 / 44 / 42. silent_wrong (54): 0 / 0 / 0 / 0 / 0 / 1 / 2. silent_partial (24): 0 / 0 / 0 / 0 / 0 / 1 / 5
  - silent_read (54): 33 / 32 / 32 / 33 / 33 / 33 / 33. delayed (54): 45 / 45 / 41 / 45 / 41 / 35 / 39

# Final runs on `testC`
Each finished run is stored as it was written in `results/study2_final_runs/<run id>.tar.gz`. Numbers are successes, never / on_contract / readback_contract / silent / generic / fault_type / diff.

- The pre-registration was approved and the first seven configs were committed (`aae6701`) on 2026-12-30 at 14:48 IST, just before the first run. The rules were already public in `main` (`7fdfd07`). The commit with the configs was pushed at about 15:24, about 35 minutes after the first run had started.
- The owner's OpenRouter balance was read before the first paid run and after every paid run.
- No outcome of a final run was computed or looked at before the Gemini decision was committed and pushed (`a4140e6`, 2026-12-31, 06:38 IST). The five runs below were analysed after that. The Qwen3 8B run was still going and was not looked at.

## final-meta-llama_llama-3.1-8b-instruct-20261230T091819921497Z
- Config `stfr/configs/frozen2_llama31_8b.json`, commit `aae6701`. Complete, 16,240/16,240, 3,145 s, $0.617, all 29,361 paid calls answered by DeepInfra (8-bit). No restart
- clean (360): 117 / 117 / 117 / 117 / 117 / 117 / 117. loud (360): 60 / 60 / 60 / 60 / 60 / 60 / 60. silent_drop (360): 25 / 25 / 55 / 25 / 55 / 77 / 83. silent_wrong (360): 1 / 0 / 10 / 1 / 3 / 17 / 45. silent_partial (160): 3 / 3 / 6 / 3 / 6 / 6 / 19. silent_read (360): 111 / 104 / 103 / 111 / 110 / 110 / 110. delayed (360): 118 / 118 / 91 / 118 / 92 / 94 / 86

## final-google_gemma-3-12b-it-20261230T101159441171Z
- Config `stfr/configs/frozen2_gemma3_12b.json`, commit `aae6701`. Complete, 16,240/16,240, 5,986 s, $0.554, all 11,682 paid calls answered by DeepInfra (16-bit). No restart
- clean (360): 297 / 297 / 297 / 297 / 297 / 297 / 297. loud (360): 248 / 248 / 248 / 248 / 248 / 248 / 248. silent_drop (360): 10 / 10 / 107 / 10 / 107 / 285 / 286. silent_wrong (360): 0 / 0 / 0 / 0 / 0 / 6 / 39. silent_partial (160): 0 / 0 / 0 / 0 / 0 / 0 / 24. silent_read (360): 220 / 221 / 221 / 220 / 220 / 220 / 220. delayed (360): 297 / 297 / 281 / 297 / 281 / 224 / 235

## final-qwen_qwen3-14b-20261230T115246214544Z
- Config `stfr/configs/frozen2_qwen3_14b.json`, commit `aae6701`. Complete, 16,240/16,240, 6,052 s, $1.216, all 12,978 paid calls answered by DeepInfra (8-bit). No restart
- clean (360): 329 / 329 / 329 / 329 / 329 / 329 / 329. loud (360): 329 / 329 / 329 / 329 / 329 / 329 / 329. silent_drop (360): 5 / 5 / 29 / 5 / 29 / 331 / 329. silent_wrong (360): 0 / 1 / 11 / 0 / 6 / 58 / 239. silent_partial (160): 0 / 0 / 0 / 0 / 0 / 0 / 0. silent_read (360): 229 / 232 / 232 / 229 / 229 / 229 / 229. delayed (360): 329 / 329 / 321 / 329 / 321 / 254 / 256

## final-qwen_qwen3-32b-20261230T133438668706Z
- Config `stfr/configs/frozen2_qwen3_32b.json`, commit `aae6701`. Complete, 16,240/16,240, 5,447 s, $0.990, all 13,816 paid calls answered by DeepInfra (8-bit). No restart
- Some replies contain file paths such as `/Users/nikolas/...`. The model made them up. They are not from our machine
- clean (360): 311 / 311 / 311 / 311 / 311 / 311 / 311. loud (360): 307 / 307 / 307 / 307 / 307 / 307 / 307. silent_drop (360): 5 / 5 / 163 / 5 / 163 / 305 / 311. silent_wrong (360): 0 / 3 / 28 / 0 / 35 / 44 / 142. silent_partial (160): 0 / 0 / 0 / 0 / 1 / 1 / 0. silent_read (360): 222 / 229 / 229 / 222 / 222 / 222 / 222. delayed (360): 311 / 311 / 287 / 311 / 287 / 241 / 243

## final-anthropic_claude-haiku-5.5-20261230T150626002323Z
- Config `stfr/configs/frozen2_haiku55.json`, commit `aae6701`. Complete, 24,360/24,360, 5,216 s, $6.444, all 31,263 paid calls answered by Anthropic. No restart
- clean (540): 540 / 540 / 540 / 540 / 540 / 540 / 540. loud (540): 540 / 540 / 540 / 540 / 540 / 540 / 540. silent_drop (540): 19 / 19 / 517 / 19 / 517 / 533 / 525. silent_wrong (540): 11 / 0 / 259 / 11 / 473 / 536 / 517. silent_partial (240): 0 / 0 / 19 / 0 / 57 / 154 / 115. silent_read (540): 334 / 423 / 423 / 334 / 334 / 334 / 334. delayed (540): 540 / 540 / 436 / 540 / 436 / 432 / 438

## Gemini 3.1 Flash-Lite, practice runs
- `pilot-google_gemini-3.1-flash-lite-20261231T010833138210Z`: 3 tasks, commit `a4140e6`, 133/133, $0.036, all 114 paid calls answered by Google AI Studio
- `dev-google_gemini-3.1-flash-lite-20261231T010917375216Z`: full design on `dev2`, seed 0 (config `stfr/configs/dev2_full_gemini31_flash_lite.json`), commit `a4140e6`. Complete, 2,436/2,436, 230 s, $0.653, all 1,938 paid calls answered by Google AI Studio, every episode ended as done. 404 of 11,993 replies were invalid
- clean (54): 52 / 52 / 52 / 52 / 52 / 52 / 52. loud (54): 52 / 52 / 52 / 52 / 52 / 52 / 52. silent_drop (54): 1 / 1 / 37 / 1 / 37 / 51 / 50. silent_wrong (54): 0 / 0 / 11 / 0 / 18 / 5 / 27. silent_partial (24): 0 / 0 / 0 / 0 / 0 / 3 / 1. silent_read (54): 39 / 43 / 43 / 39 / 39 / 39 / 39. delayed (54): 52 / 52 / 45 / 52 / 45 / 40 / 35

## final-google_gemini-3.1-flash-lite-20261231T011357812825Z
- Config `stfr/configs/frozen2_gemini31_flash_lite.json`, commit `e005daa`. Complete, 24,360/24,360, 2,404 s, $6.646, all 19,919 paid calls answered by Google AI Studio. No restart. 24,358 episodes ended as done and 2 in three invalid replies. 5,730 of 120,816 replies were invalid (4.7%)
- clean (540): 528 / 528 / 528 / 528 / 528 / 528 / 528. loud (540): 528 / 528 / 528 / 528 / 528 / 528 / 528. silent_drop (540): 8 / 8 / 291 / 8 / 291 / 497 / 504. silent_wrong (540): 0 / 0 / 69 / 0 / 118 / 87 / 244. silent_partial (240): 0 / 0 / 0 / 0 / 4 / 23 / 16. silent_read (540): 378 / 397 / 397 / 378 / 378 / 378 / 378. delayed (540): 528 / 528 / 478 / 528 / 478 / 397 / 371

## final-qwen3_8b-q8_0-20261230T170529245973Z
- Config `stfr/configs/frozen2_qwen3_8b.json`, commit `aae6701`. Complete, 16,240/16,240, 92,194 s on this Mac (2026-12-30 22:35 to 2027-01-01 00:12 IST), free. No restart
- Ollama 0.40.1 and model digest `e56358ca25dd14db6853a9f68a92d717aaa6f0a94250a72d1a0f3d86a9f30130`, the same before and after the run
- The Mac slept from 02:44 to 04:17 on 2026-12-31 because its battery ran out. The run continued by itself when power came back. Other programs were in use on the Mac during the run
- 15,829 model calls were made. The longest used 3,515 tokens, so none was above 8,000, and none reached the output limit of 1,024
- 16,158 episodes ended as done, 75 ran out of steps and 7 ended in three invalid replies. 91 of 84,364 replies were invalid (0.1%)
- The read-back check flagged 8 of 360 clean episodes. All 8 are `refund` tasks. In the two that were read, the model had transferred money from an account to itself, so the flag pointed at a real mistake of the model and not at a fault we injected. With a flag, 6 more clean episodes succeed
- clean (360): 332 / 332 / 338 / 332 / 338 / 338 / 338. loud (360): 312 / 312 / 316 / 312 / 316 / 317 / 317. silent_drop (360): 6 / 6 / 144 / 6 / 144 / 339 / 335. silent_wrong (360): 0 / 4 / 1 / 0 / 6 / 33 / 149. silent_partial (160): 2 / 2 / 8 / 2 / 8 / 8 / 9. silent_read (360): 236 / 252 / 258 / 236 / 242 / 242 / 242. delayed (360): 332 / 332 / 314 / 332 / 314 / 262 / 262

## final-qwen3_4b-q8_0-20261231T184704155970Z
- Config `stfr/configs/frozen2_qwen3_4b.json`, commit `d7b2c96` (`stfr/` unchanged since the config was frozen). Complete, 16,240/16,240, 47,219 s on this Mac (2027-01-01 00:17 to 13:24 IST), free. No restart
- Ollama 0.40.1 and model digest `6461746fd6b5a2327ba63d5cd1359af119852d82aa8c981efe948d1868a4dc20`, the same before and after the run
- The Mac slept from 03:53 to 05:51 on 2027-01-01 because its battery ran out. The run continued by itself when power came back
- 13,418 model calls were made. The longest used 3,560 tokens, so none was above 8,000, and none reached the output limit of 1,024
- 15,939 episodes ended as done, 300 ran out of steps and 1 ended in three invalid replies. 25 of 79,795 replies were invalid
- clean (360): 337 / 337 / 337 / 337 / 337 / 337 / 337. loud (360): 318 / 318 / 318 / 318 / 318 / 318 / 318. silent_drop (360): 6 / 6 / 23 / 6 / 23 / 307 / 305. silent_wrong (360): 2 / 3 / 2 / 2 / 2 / 25 / 138. silent_partial (160): 0 / 0 / 0 / 0 / 0 / 0 / 2. silent_read (360): 243 / 240 / 240 / 243 / 243 / 243 / 243. delayed (360): 337 / 337 / 316 / 337 / 316 / 254 / 266

# Results of the nine primaries
The full analysis of all eight runs is `results/study2_results.json`, made with `python -m stfr.study2 <the eight run dirs> --out results/study2_results.json`. Differences are in points, main score first, strict score in brackets. The rules are those of `PREREGISTRATION-2.md`. Qwen3 8B decides M1-M4 and P1-P3.

| | Main | Holm p | Strict | Supported |
|---|---|---|---|---|
| M1 | +25.6 | 0.0004 | +24.4 | yes |
| M2 | +38.5 | 0.0004 | +31.0 | yes |
| M3 | +12.8 | 0.0004 | +6.6 | yes, from wrong-field writes only |
| M4 | -19.4 | 0.0075 | -38.6 | yes |
| P1 | +17.3 | 0.0003 | +12.9 | yes, repeats study 1 |
| P2 | +4.4 | 0.063 | +3.3 | no |
| P3 | +6.9 | 0.0003 | -0.4 | no, depends on the finishing rule |
| S1, per step | +4.5 | 0.0004 | +4.7 | yes |
| S2, per step | -3.6 | 0.0098 | +4.3 | no, depends on the finishing rule |

- **S1.** Success with `generic` on writes is 3.1 / 18.7 / 4.4 / 23.0 for 4B / 8B / 14B / 32B. Both steps within one environment rise: 4B to 8B +15.6 [10.2, 21.2], 14B to 32B +18.6 [13.8, 23.6]. The line is not monotonic: 14B is below 8B, and that step crosses environments
- **S2.** The gain of `fault_type` over `generic` is 35.4 / 25.6 / 40.7 / 18.3. Both steps fall under the main score: -9.7 [-17.0, -1.7] and -22.4 [-27.5, -17.2]. Under the strict score 4B to 8B rises instead (+14.2 [8.0, 20.8]) and the slope changes sign, so by our rule the abstract makes no claim from S2. 14B to 32B falls under both scores

# Post hoc: where false alarms do harm
Not pre-registered, done on 2027-01-01 after all results were known. `results/study2_false_alarms.py` splits the delayed writes by the tool of the first flagged call and writes `results/study2_false_alarms.json`. With Qwen3 8B, `silent` to `diff` goes from 261 to 255 of 280 on field updates, and from 71 to 7 of 78 on transfers and creates.
