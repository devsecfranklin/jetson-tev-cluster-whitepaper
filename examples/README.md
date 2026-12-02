# Reference Production Use Cases (`examples/`)

This directory contains sanitized, runnable reference implementations of the production edge workloads documented in **Section 4** of [`jetson-tev-cluster-whitepaper.md`](../jetson-tev-cluster-whitepaper.md) and **Part 3** of [`EXPERIMENTS-AND-USE-CASES.md`](../EXPERIMENTS-AND-USE-CASES.md).

All personal credentials, private claim identifiers, and personal resume files have been removed or replaced with configurable environment variables and `*.example.*` templates so researchers and autonomous agents can inspect and replicate the exact Dual-Tier Cognitive Architecture safely.

## Directory Map

| Folder | White Paper Section | Architecture Pattern Demonstrated |
| :--- | :--- | :--- |
| [**`bills_triage/`**](bills_triage/) | Section 4.1 (`find_bills_tev.py`) | **Homogeneous round-robin** `noul` + `choice` two-stage triage across 4 Jetson nodes (`POST /v1/systemone`, `tev1:0.8b`) with zero cloud LLM exposure. |
| [**`opportunity_triage/`**](opportunity_triage/) | Section 4.4 (`job_scout.py` + `jetson_scorer.py` + `evaluator.py` + `build_verified_pdf.py` + `sync_tracker.py`) | **Role-specialized 4-node heterogeneous pipeline**: `node902` (`nomic-embed-text` dense embeddings) + parallel 2-question `tev1:0.8b` shards across `node900`, `node901`, and `node903` + probability-weighted expected-value scoring (`output_tokens: 0`) + Step 2 OpenRouter escalation + deterministic `pages == 1` PDF verification + YAML SSOT audit ledger. |

## Quick Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r examples/requirements.txt
```

### Edge Cluster Endpoints (Defaults)

By default, the scripts target the 4-node Jetson lab subnet (`10.10.12.90`–`93:11434`). Override via environment variables to run against your own Ollama / Jetson nodes or a single local host:

```bash
export JETSON_EMBED_URL="http://10.10.12.92:11434/api/embeddings"
export JETSON_NODE900_URL="http://10.10.12.90:11434/v1/systemone"
export JETSON_NODE901_URL="http://10.10.12.91:11434/v1/systemone"
export JETSON_NODE903_URL="http://10.10.12.93:11434/v1/systemone"
```

See each subdirectory's `README.md` for full execution commands and schema details.
