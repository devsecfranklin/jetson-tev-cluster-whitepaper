# Multi-Stage Opportunity Triage Pipeline (White Paper Section 4.4)

Sanitized, runnable reference implementation of the **6-stage role-specialized heterogeneous pipeline** operating across `chonk` (orchestrator / Step 2 host) and the 4-node NVIDIA Jetson edge cluster (`node900`–`node903`).

## Pipeline Architecture & File Map

| Stage | Script / Artifact | Execution Host | What It Does |
| :--- | :--- | :--- | :--- |
| **Stage 0** | [`job_scout.py`](job_scout.py) + [`scout_config.example.yaml`](scout_config.example.yaml) | `chonk` (CPU) | Polls unauthenticated public ATS JSON APIs (Ashby, Greenhouse, Lever, Remotive, Arbeitnow) with `0.5s` pacing, exponential backoff on HTTP `429`/`503`, HTML stripping, 30-day composite deduplication (`scouted_cache.json`), and zero-token deterministic pre-flight drop rules. |
| **Stage 1a** | [`jetson_scorer.py`](jetson_scorer.py) + [`candidate_profile.example.txt`](candidate_profile.example.txt) | **`node902`** (`10.10.12.92`) | Computes dense cosine similarity via `nomic-embed-text` (`POST /api/embeddings`, `keep_alive: "30m"`) against the cached candidate profile, logging `embed_similarity` and `embed_ms`. |
| **Stage 1b** | [`jetson_scorer.py`](jetson_scorer.py) | **`node900`, `node901`, `node903`** | Fans out 6 structured `choice` rubric criteria as **three concurrent 2-question `/v1/systemone` shards** via `ThreadPoolExecutor(3)` at `output_tokens: 0`. Computes continuous 0–100 expected score $\sum_p w_p \sum_k v_k P_p(k)$ (`v = [1.0, 0.6, 0.2, 0.0]`), applies hard `DISQUALIFY` override, routes into `APPLY` ($\ge 80$), `TAILOR` ($65\text{–}79$), or `DEFER` ($<65$), and records per-node telemetry (`embed_ms`, `tev1_node_ms`, `wall_ms`). |
| **Stage 2** | [`job_scout.py`](job_scout.py) (`--ingest`) | `chonk` | Scaffolds standardized `applications/{company}/job{N}/` workspaces (`notes.txt`, `README.md`, `evaluation.json`) and appends draft entries to `applications.yaml`. |
| **Stage 3** | [`evaluator.py`](evaluator.py) | Step 2 (OpenRouter) | Escalates *only* shortlisted roles to Step 2 models (`deepseek/deepseek-chat`, frontier reasoning models) with canonical LaTeX ground-truth injection (`GROUND_TRUTH_DIR`) and preventative word budgets (400–450w CL / 600–680w resume). |
| **Stage 4** | [`build_verified_pdf.py`](build_verified_pdf.py) | `chonk` | Compiles print-engineered HTML5/CSS to PDF via headless Chromium (`--headless=new --no-pdf-header-footer --print-to-pdf`) and enforces a hard `pypdf` assertion (`pages == 1`). |
| **Stage 5** | [`sync_tracker.py`](sync_tracker.py) | `chonk` | Propagates `applications.yaml` (write-master SSOT) unidirectionally to `applications-tracker.xlsx` via atomic `os.replace`, with statutory work-search metadata audits and 14-day staleness alerts. |

## Replicating the Pipeline

### 1. Configure Watchlist & Candidate Profile

```bash
cp scout_config.example.yaml scout_config.yaml
cp candidate_profile.example.txt candidate_profile.txt
export CANDIDATE_PROFILE_FILE="$(pwd)/candidate_profile.txt"
```

### 2. Run Stage 0 (Public ATS Ingestion — Zero LLM Calls)

```bash
python3 job_scout.py --tier 1 --limit 25
# Or target a single public board:
python3 job_scout.py --company anthropic --no-save
```

### 3. Smoke-Test Stage 1a + 1b Directly on the 4-Node Jetson Cluster

```bash
python3 -c '
from jetson_scorer import score_job_jetson
res = score_job_jetson(
    "Principal Cloud Security Architect — US Remote. Multi-cloud AWS/GCP IAM, zero-trust, high-scale SIEM telemetry, and AI agent runtime guardrails.",
    title="Principal Cloud Security Architect",
    location="US Remote",
)
import json; print(json.dumps(res, indent=2))
'
```

*(Override `JETSON_EMBED_URL`, `JETSON_NODE900_URL`, `JETSON_NODE901_URL`, and `JETSON_NODE903_URL` if running against different node IPs or a single-node testbed.)*

### 4. Stage 3–5 (Shortlisted Escalation, PDF Gate & Audit Ledger)

```bash
# Stage 3 (requires OPENROUTER_API_KEY and LaTeX ground truth in GROUND_TRUTH_DIR/sections/)
export OPENROUTER_API_KEY="your-key"
export GROUND_TRUTH_DIR="/path/to/your/resume"
python3 evaluator.py --evaluate applications/example_co/job1/notes.txt

# Stage 4 (deterministic 1-page PDF gate)
python3 build_verified_pdf.py cover-letter.html cover-letter.pdf --expected-pages 1

# Stage 5 (audit compliance + atomic spreadsheet sync)
export AUDIT_CLAIM_ID="YOUR-CLAIM-ID"
python3 sync_tracker.py --check-cdle
```

## Notes on Sanitization & Reproducibility

- All personal identifiers, personal salary floors, private claim numbers, and personal resume `.tex` sources have been removed and replaced by environment variables and `*.example.*` templates.
- Public ATS endpoints polled in Stage 0 are unauthenticated JSON feeds, making Stage 0–1b immediately reproducible as a **zero-PII async batch benchmark** for **Experiment 0** (WITH vs. WITHOUT `tev1`) and **Experiment 1/9** ($\max(T_{900}, T_{901}, T_{903})$ barrier straggler and 2-question shared-prefill batching).
