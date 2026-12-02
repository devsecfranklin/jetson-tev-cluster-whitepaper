# Empirical Results Data (`results/`)

This directory holds CSV inputs consumed directly by `pgfplots` inside [`jetson-tev-cluster-whitepaper.tex`](../jetson-tev-cluster-whitepaper.tex) when building the PDF via `make`.

## `task_completion_times.csv`

Paired A/B task-completion latency data from the $N=60$ empirical pilot (`evals/results/pilot_summary.json`, `local_chonk` `qwen3.5:9b` arm vs. 4× Jetson Nano 2GB `tev1:0.8b` under CUDA 10.2 CPU fallback) across all six OpenClaw workload categories:

| Column | Type | Description |
| :--- | :--- | :--- |
| `workflow` | string | Machine workflow identifier matching `evals/results/decision_audit.jsonl` |
| `label` | string | Short x-axis label rendered by `pgfplots` (`Inbox`, `Safety`, `Memory`, `Syslog`, `Routing`, `ATS`) |
| `mode` | string | Workload timing class (`sync` interactive vs. `async` background) |
| `without_tev_p50_ms` | float | Median (`p50`) end-to-end task completion time WITHOUT `tev1` (ms) |
| `with_tev_p50_ms` | float | Median (`p50`) end-to-end task completion time WITH `tev1` + Step 2 (ms) |
| `without_tev_p95_ms` | float | Tail (`p95`) end-to-end task completion time WITHOUT `tev1` (ms) |
| `with_tev_p95_ms` | float | Tail (`p95`) end-to-end task completion time WITH `tev1` + Step 2 (ms) |
| `deflection_pct` | float | Callout deflection rate $d$ (%) resolved locally without invoking Step 2 |

## `backend_comparison.csv`

Cross-arm summary comparing `local_chonk` (`qwen3.5:9b`), `gemini_flash` (`gemini-2.5-flash`), `openrouter_deepseek` (`deepseek/deepseek-chat`), and `openrouter_sonnet` (`anthropic/claude-sonnet-5.5`) across the same $N=60$ pilot corpus.

> **Verification Note:** All four arms (`local_chonk`, `gemini_flash`, `openrouter_deepseek`, and `openrouter_sonnet`) completed 60/60 calls with `0` errors (`--pace-ms 300` with exponential retry/backoff on HTTP 429/5xx and null-`choices` responses), achieving exact accuracy parity (`90.0%`, `95.0%`, `95.0%`, `93.3%`), `0` false deflections, and `-46.1%` cloud context-wakeup cost reduction across all three cloud backends.

### Regenerating the White Paper Graphs

1. Re-run `evals/scripts/bench_callout_deflection.py` to refresh `evals/results/pilot_summary.json`, `results/task_completion_times.csv`, and `results/backend_comparison.csv`.
2. Run `make && make check-log && make preview` — Automake tracks `results/task_completion_times.csv` and automatically recompiles `jetson-tev-cluster-whitepaper.pdf`.
