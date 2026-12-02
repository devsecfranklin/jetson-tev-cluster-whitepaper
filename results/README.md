# Empirical Results Data (`results/`)

This directory holds CSV inputs consumed directly by `pgfplots` inside [`jetson-tev-cluster-whitepaper.tex`](../jetson-tev-cluster-whitepaper.tex) when building the PDF via `make`.

## `task_completion_times.csv`

Paired A/B task-completion latency data comparing **WITHOUT `tev1` (Step 2 / System 2 Only)** vs. **WITH `tev1` (`tev1:0.8b` System 1 + Step 2 Escalation)** across the five OpenClaw workload categories:

| Column | Type | Description |
| :--- | :--- | :--- |
| `workflow` | string | Machine workflow identifier matching `evals/results/decision_audit.jsonl` |
| `label` | string | Short x-axis label rendered by `pgfplots` (`Inbox`, `Safety`, `Memory`, `Syslog`, `Routing`) |
| `mode` | string | Workload timing class (`sync` interactive vs. `async` background) |
| `without_tev_p50_ms` | float | Median (`p50`) end-to-end task completion time WITHOUT `tev1` (ms) |
| `with_tev_p50_ms` | float | Median (`p50`) end-to-end task completion time WITH `tev1` + Step 2 (ms) |
| `without_tev_p95_ms` | float | Tail (`p95`) end-to-end task completion time WITHOUT `tev1` (ms) |
| `with_tev_p95_ms` | float | Tail (`p95`) end-to-end task completion time WITH `tev1` + Step 2 (ms) |
| `deflection_pct` | float | Callout deflection rate $d$ (%) resolved locally without invoking Step 2 |

### Updating the White Paper Graphs

1. Replace the `0` placeholder rows in `results/task_completion_times.csv` with empirical measurements from the 200–500 event pilot replay.
2. Remove the `\node ... {PILOT DATA PENDING ...};` overlay comment in Figure 2 of `jetson-tev-cluster-whitepaper.tex` (and adjust `ymax` if needed) and fill in Tables 2–3.
3. Run `make` — Automake tracks `results/task_completion_times.csv` and automatically recompiles `jetson-tev-cluster-whitepaper.pdf`.
