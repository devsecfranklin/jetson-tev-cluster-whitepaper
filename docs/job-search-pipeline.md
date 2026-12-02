# Use Case: Autonomous Job Discovery & Application Pipeline

**Companion Case Study for:** *Edge-Accelerated Heuristic Triage: Operating Tev Decision Models on an NVIDIA Jetson Cluster* (`jetson-tev-cluster-whitepaper`)  
**Lab Topology:** `chonk` (`10.10.8.60`, OpenClaw Orchestrator & System 2 Host, RX 9070 XT 16 GB) $\leftrightarrow$ 4-Node Jetson Cluster (`node900`–`node903`, `10.10.12.90`–`93:11434`)  
**Pipeline Components:** `job_scout.py`, `jetson_scorer.py`, `evaluator.py`, `build_*_pdfs.py`, `sync_tracker.py`  
**Date:** December 2, 2026  

---

## 1. End-to-End Pipeline Overview

The **Autonomous Job Discovery & Application Pipeline** is an asynchronous, multi-stage production workload running on **`chonk`** (`10.10.8.60`) and the **4-node NVIDIA Jetson cluster** (`node900`–`node903`, `10.10.12.90`–`93:11434`). It illustrates a complete **Dual-Tier Cognitive Architecture**: aggressive zero-token deterministic filtering and sub-1 GB edge heuristic triage (`tev1:0.8b` + `nomic-embed-text`) compress thousands of noisy public job postings into a tiny high-signal shortlist before ever waking up metered Step 2 frontier models with multi-file ground-truth resume context.

```mermaid
flowchart TD
    S0["Stage 0: Public ATS Ingestion (job_scout.py on chonk)<br/>Ashby · Greenhouse · Lever · Remotive · Arbeitnow<br/>Pacing (0.5s) · Composite Dedupe · Deterministic Pre-Flight"]
    S1a["Stage 1a: Edge Embedding Filter (node902 · 10.10.12.92)<br/>nomic-embed-text → Cosine Similarity vs. Candidate Profile"]
    S1b["Stage 1b: Parallel Sharded System 1 Triage (jetson_scorer.py)<br/>ThreadPoolExecutor(3) → /v1/systemone (tev1:0.8b, output_tokens: 0)<br/>node900: clearance + location/comp | node901: cloud + telemetry | node903: AI + leadership"]
    Gate{"3-Zone Routing + Binary Gate<br/>DISQUALIFY | DEFER (<65) | TAILOR (65–79) | APPLY (≥80)"}
    Drop["Dropped / Cached Locally<br/>(Zero Cloud LLM Token Burn)"]
    S2["Stage 2: Workspace Scaffolding (job_scout.py --ingest)<br/>applications/{company}/job{N}/ → notes.txt · README.md · evaluation.json"]
    S3["Stage 3: Step 2 Escalation & Grounded Tailoring (evaluator.py / career-agent)<br/>Loads franklin-resume/resume/sections/*.tex Ground Truth<br/>Enforces Word Budgets (CL: 400–450w · Resume: 600–680w)"]
    S4["Stage 4: Deterministic PDF Compilation & Assertion (build_*_pdfs.py)<br/>Semantic HTML/CSS → Headless Chromium --print-to-pdf<br/>Hard pypdf/pdfinfo Assertion: pages == 1"]
    S5["Stage 5: Ledger & CDLE Compliance (sync_tracker.py)<br/>applications.yaml (SSOT) → Atomic Excel Write + CDLE Audit + Staleness Alert"]

    S0 --> S1a --> S1b --> Gate
    Gate -- "DEFER / DISQUALIFY" --> Drop
    Gate -- "APPLY / TAILOR" --> S2 --> S3 --> S4 --> S5
```

---

## 2. Stage-by-Stage Architecture

### Stage 0 — Unauthenticated Public ATS Ingestion & Deterministic Pre-Flight (`job_scout.py`)

Rather than relying on brittle browser scraping or authenticated recruiter APIs, `job_scout.py` reads a declarative target watchlist (`scout_config.yaml`) and queries unauthenticated, public JSON job-board endpoints directly:

1. **Direct ATS Polling:**
   - **Ashby HQ:** `GET https://api.ashbyhq.com/posting-api/job-board/{slug}` — parses each job's `id`, `title`, primary `location` + `secondaryLocations`, `jobUrl`, `publishedAt`, and `descriptionPlain` (falling back to HTML-stripped `descriptionHtml`).
   - **Greenhouse:** `GET https://boards-api.greenhouse.io/v1/boards/{slug}/jobs` (index) and `/jobs/{id}` (full posting detail).
   - **Lever:** `GET https://api.lever.co/v0/postings/{slug}?mode=json`.
   - **Secondary Feeds:** Public remote aggregators (`Remotive`, `Arbeitnow`) and targeted recruiting portals (e.g., Algora company boards).
2. **Respectful Pacing & Retry Hygiene:** Enforces a `0.5s` inter-request delay, explicit `User-Agent` identification, and exponential backoff ($2^k$ seconds, up to 3 retries) respecting `Retry-After` on HTTP `429`/`503`.
3. **HTML Sanitization & Cross-Source Deduplication:** A custom `HTMLTextExtractor` strips markup and regex scrubs EEO/legal boilerplate. Postings are deduplicated across ATS feeds and aggregators via composite hashing (`company::title::location`) stored with a 30-day TTL in `scouted_cache.json`.
4. **Zero-Token Deterministic Pre-Flight Drop Rules (`preflight_drop_check`):** Before touching any GPU or inference node, fast Python heuristics reject clear non-matches:
   - Mandatory active clearances (*Active TS/SCI*, *Polygraph*, *Active Top Secret*).
   - Strict on-site roles outside the Denver/Boulder corridor.
   - Posted compensation ceilings below the \$135,000 floor.
   - Out-of-scope negative-keyword titles (*cryptographer*, *physical security*, *sales*, *legal counsel*, *intern*).
   - *Representative Funnel Compression:* **7,763 raw postings → 7,556 deduplicated → 320 qualified candidates** (with **13,939** public postings cached locally).

---

### Stage 1a — Edge Semantic Embedding Pre-Filter (`node902`)

Qualified postings pass to `jetson_scorer.py` for two-stage local System 1 evaluation on the isolated `10.10.12.0/24` edge subnet—keeping `chonk`'s 16 GB desktop GPU completely untouched:

- **Role-Specialized Embedding Node (`node902`, `10.10.12.92:11434`):** `chonk` dispatches `POST /api/embeddings` (`model: "nomic-embed-text"`, `keep_alive: "30m"`) on the first 1,200 characters of each sanitized job description and computes dense cosine similarity against a cached vector of the candidate capability profile (`FRANKLIN_PROFILE`).
- Logs `embed_similarity` and `embed_ms` telemetry per posting.

---

### Stage 1b — Parallel Sharded `tev1:0.8b` Rubric Evaluation (`node900`, `node901`, `node903`)

Each candidate posting (`state = job_description[:750]`) is evaluated against **six structured `choice` questions** using `tev1:0.8b` via the Jev `POST /v1/systemone` endpoint at **zero generated output tokens** (`output_tokens: 0`).

To maximize shared-prefill efficiency and parallelize across heterogeneous edge silicon, `jetson_scorer.py` fans out **three concurrent 2-question shards** via `ThreadPoolExecutor(max_workers=3)`:

| Edge Node | IP / Hardware | Shared-Prefill 2-Question Shard | Rubric Role / Weight |
| :--- | :--- | :--- | :--- |
| **`node900`** | `10.10.12.90` (Jetson Nano 2GB) | `clearance_blocker`, `location_comp_fit` | Binary gate (`disqualify`/`ok`) + Pillar 5 (**15%**) |
| **`node901`** | `10.10.12.91` (Jetson Nano 2GB) | `cloud_security`, `telemetry_secops` | Pillar 1 (**25%**) + Pillar 2 (**20%**) |
| **`node903`** | `10.10.12.93` (Jetson Nano 2GB) | `ai_agents_stack`, `architecture_leadership` | Pillar 3 (**25%**) + Pillar 4 (**15%**) |

- **Continuous Probability-Weighted Expectation:** Rather than snapping to coarse discrete buckets, each 4-level pillar (`strong=1.0`, `moderate=0.6`, `weak=0.2`, `none=0.0`) computes a continuous expected score from its calibrated `choice` probability distribution:
  $$\text{Score} = \sum_{p=1}^{5} w_p \sum_{k \in \{\text{strong, moderate, weak, none}\}} v_k \cdot P_p(k)$$
- **Hard Gate & Three-Tier Routing:** If `clearance_blocker == "disqualify"`, the posting is overridden to `DISQUALIFY`; otherwise it routes to `APPLY` ($\ge 80$), `TAILOR` ($65\text{–}79$), or `DEFER` ($< 65$).
- **Straggler Telemetry (Direct Tie-In to Section 6):** Because the three parallel shards join on a thread-pool barrier, per-posting wall-clock latency is bounded by $\max(T_{900}, T_{901}, T_{903})$. Per-node latencies (`tev1_node_ms`), embedding latency (`embed_ms`), and total `wall_ms` are recorded directly in each posting's `evaluation.json`.

---

### Stage 2 — Standardized Workspace Scaffolding (`job_scout.py --ingest`)

Only postings surviving System 1 triage (`APPLY` / `TAILOR`, or explicit user ingestion) are scaffolded via `job_scout.py --ingest <company_slug> <job_id>` into a deterministic directory structure `applications/{company_slug}/job{N}/`:

- `notes.txt`: Complete, sanitized raw job description, requisition ID, location, compensation, and canonical apply URL.
- `README.md`: Standardized 5-pillar scorecard, strengths, bridgeable gaps, and deliverables checklist.
- `evaluation.json`: Machine-readable rubric scores and Jetson edge telemetry.
- Automatic registration into the authoritative YAML ledger (`applications/applications.yaml`) under `status: draft`.

---

### Stage 3 — Step 2 Escalation & Ground-Truth Tailoring (`evaluator.py` + `career-agent`)

Only shortlisted roles invoke heavyweight **System 2 / Step 2** models (e.g., OpenRouter `deepseek/deepseek-chat` for deep JSON rubric auditing, `anthropic/claude-sonnet-5.5` or frontier coding/writing agents for drafting)—avoiding full-context wake-ups (15k–60k tokens) across the vast majority of public postings rejected in Stages 0–1.

Two strict governance invariants constrain Step 2 generation:

1. **Anti-Hallucination Ground-Truth Injection (`load_ground_truth()`):** Every evaluation and drafting prompt injects the candidate's canonical LaTeX source files directly from `career/franklin-resume/resume/sections/` (`experience.tex`, `skills/skills.tex`, `education.tex`, `activities.tex`). Employers, dates, architectures, and metrics (e.g., 1B+ events/day AWS FedRAMP High GovCloud telemetry at Salesforce, Palo Alto Networks Principal Consultant & Prisma AIRS enablement, CU Denver faculty appointment, `Peirates` contributions) must trace verbatim to ground truth. Any ungrounded keyword leakage from the job description is audited and pruned via versioned `v1` → `v2` revision before submission.
2. **Preventative Word Budgets:** Prompts enforce strict length ceilings before layout rendering—**400–450 words** for the 1-page cover letter and **600–680 words** for the 1-page tailored resume—eliminating runaway prose and layout overflow.

---

### Stage 4 — Deterministic PDF Compilation & Page-Count Verification (`build_*_pdfs.py`)

Tailored drafts are rendered into clean, ATS-parseable single-page PDFs through an automated, reproducible build step:

1. **Print-Engineered HTML/CSS Templating:** Tailored Markdown/text is wrapped in semantic HTML5 with explicit CSS print rules (`@page { size: letter; margin: 0.40in 0.52in; }`, compact typography, and subtle employer-aligned header accents) or compiled via XeLaTeX.
2. **Headless Deterministic Rendering:** Compiled locally via headless Chromium (`google-chrome --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf=<out.pdf> <in.html>`).
3. **Hard Post-Compilation Gate:** The build script immediately inspects both output PDFs with `pypdf` (`assert len(PdfReader(path).pages) == 1`) or `pdfinfo`, failing fast on any overflow so no 2-page spill ever reaches an employer portal.

---

### Stage 5 — Unidirectional State Ledger & CDLE Audit Compliance (`sync_tracker.py`)

Finally, `sync_tracker.py` closes the operational loop with deterministic auditability:

- **Single Source of Truth (SSOT):** Every lifecycle transition (`draft` → `tailored` → `sent` → `interview` / `rejected`) is written strictly to `applications.yaml`.
- **Automated Regulatory Audit (CDLE Claim `2026-01`):** On every sync, `check_cdle_compliance()` validates that 100% of submitted applications contain non-empty `role`, `applied_date`, and verifiable `url` or `sourced_from` metadata required for Colorado Department of Labor and Employment work-search auditing.
- **Staleness Alerting & Atomic Excel Sync:** Flags submitted roles awaiting response $> 14$ days, writes a timestamped backup under `.backups/`, and pushes updates unidirectionally to `franklin-diaz-job-search.xlsx` via atomic file replacement (`os.replace`).

---

## 3. Why This Is a Strong White Paper Case Study

1. **Zero-PII Public Reproducibility:** Unlike email or billing triage, the Stage 0–1b corpus (`scouted_cache.json`, 320 qualified public ATS postings) contains **zero PII**, making it immediately publishable in an `evals/` benchmark harness for paired **WITH vs. WITHOUT `tev1`** ablation (Experiment 0).
2. **End-to-End Heterogeneous Specialization:** Exercises all four Jetson nodes simultaneously—dedicating `node902` to dense embeddings while sharding three 2-question `tev1:0.8b` batches across `node900`, `node901`, and legacy `node903`—directly exposing both **shared-prefill batching** (Experiment 9) and the **legacy-node barrier straggler effect** (Experiment 1).
3. **Economic & Trust-Boundary Clarity:** Demonstrates how deterministic rules + System 1 edge gating eliminate ~96%+ of unnecessary Step 2 cloud invocations while preserving strict anti-hallucination grounding, deterministic build assertions, and statutory compliance auditing on the high-value tail.
