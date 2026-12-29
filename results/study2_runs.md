# Study 2 run record

One entry per run. The run directories are in `results/runs/` (not in git; to be archived on Zenodo).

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
