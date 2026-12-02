---
title: "Edge-Accelerated Heuristic Triage: Operating Tev Decision Models on an NVIDIA Jetson Cluster"
author: "Franklin E. Diaz"
orcid: "0000-0003-4586-8500"
affiliation: "University of Colorado Denver (Business School, Information Systems) & Bitsmasher Lab"
email:
  - "franklin.diaz@ucdenver.edu"
  - "franklin@bitsmasher.net"
date: "2026-12-02"
version: "1.2-draft"
status: "Working Draft"
keywords:
  - "Edge AI"
  - "NVIDIA Jetson"
  - "Tev Decision Models"
  - "Jev Protocol"
  - "OpenClaw"
  - "Dual-Tier Cognitive Architecture"
  - "AI Systems Economics"
  - "Circular IT"
canonical_pdf: "jetson-tev-cluster-whitepaper.pdf"
canonical_tex: "jetson-tev-cluster-whitepaper.tex"
data_files:
  - "results/task_completion_times.csv"
bibtex: "mybib.bib"
repository: "https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper"
---

# Edge-Accelerated Heuristic Triage: Operating Tev Decision Models on an NVIDIA Jetson Cluster

**University of Colorado Denver & Bitsmasher Lab Technical White Paper**  
**Principal Investigator / Author:** Franklin E. Diaz (Adjunct Faculty, Information Systems, Business School, University of Colorado Denver; Bitsmasher Lab) — ORCID: `0000-0003-4586-8500`  
**Contact:** `franklin.diaz@ucdenver.edu` / `franklin@bitsmasher.net`  
**Engineering Contributors:** Bitsmasher Lab Research Engineering  
**Date:** December 2, 2026  
**Status:** Working Draft (v1.2-draft)  
**Repository:** `https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper`  

---

## Structured Summary (Machine-Readable Overview)

- **Problem:** Routing routine agent triage, safety checks, and filtering through heavyweight System 2 ("Step 2") models (14B+ local or metered cloud) causes desktop VRAM fragmentation, multi-second latency, unnecessary cloud spend, and high capital barriers during DRAM/GPU scarcity.
- **Architecture:** A 4-node NVIDIA Jetson edge cluster (`node900`–`node903`, `10.10.12.90`–`93:11434`) running sub-1 GB `tev1:0.8b` decision models via the Jev `/v1/systemone` protocol (`noul` / `choice`, `output_tokens: 0`)—plus optional `nomic-embed-text` specialization on `node902`—in front of `chonk` (`10.10.8.60`, RX 9070 XT 16 GB) and cloud Step 2 models.
- **Core Hypothesis & Break-Even Equation:** In a paired A/B evaluation (**WITH `tev1` + Step 2** vs. **WITHOUT `tev1` / Step 2 only**), adding System 1 gating reduces mean task-completion time iff $T_{\text{with}} = T_1 + (1 - d)\,T_2 < T_2 \iff d > T_1 / T_2$, while saving full-context wake-ups (15k–60k tokens) subject to prompt-cache TTL and SRE maintenance trade-offs.
- **Data & Reproducibility Artifacts:** Canonical Markdown twin (`jetson-tev-cluster-whitepaper.md`), CSV-driven `pgfplots` inputs (`results/task_completion_times.csv`), full experimental protocol (`EXPERIMENTS-AND-USE-CASES.md`, Exps 0–14), and BibTeX (`mybib.bib`).
- **Limitations & Broader Impacts:** Empirical pilot tables are pending live benchmark runs; repurposing EOL hardware (`node903`, Ubuntu 18.04) requires strict untrusted-OS / trusted-function isolation, establishing a Hardware Viability Frontier that democratizes private agentic AI while reducing e-waste and embodied carbon.

---

## 1. Executive Summary

As local autonomous multi-agent environments scale in complexity, high-frequency decisioning presents a severe architectural and economic bottleneck. Traditional agent architectures route every intermediate triage decision—such as filtering telemetry streams, classifying inbound messages, or verifying tool execution safety rubrics—through primary generative large language models (14B+ parameters). This pattern leads to three compounding failure modes:

1. **VRAM Exhaustion & Resource Contention:** Desktop GPUs (such as the 16 GB Radeon RX 9070 XT on `chonk`) experience severe memory fragmentation when multiplexing heavyweight context windows (e.g., 32k–64k KV caches) with continuous background triage tasks.
2. **Inference Latency & Energy Inefficiency:** Generating conversational text tokens to answer simple binary or categorical routing questions introduces 1–5 second round-trip latencies and excessive thermal overhead for queries that require only a probability scalar or discrete classification.
3. **Hardware Scarcity, Equitable Access & Circular Computing:** Surging DRAM, NAND/NVMe, and GPU capital costs reinforce an industry assumption that capable agentic AI requires either 64–128 GB workstations or perpetual cloud API rent—quietly locking out public universities, students, small clinics, and independent researchers while accelerating premature hardware obsolescence. Running sub-1 GB decision models (`tev1:0.8b`) decouples routine agentic gating from the memory/storage price wall and extends the useful life of modest or depreciated silicon organizations already own.

To resolve this bottleneck, Bitsmasher Lab has deployed a dedicated **NVIDIA Jetson edge cluster** running specialized **Tev decision models** (`tev1:0.8b`). Operating via the **Jev `/v1/systemone` protocol**, this infrastructure establishes a **Dual-Tier Cognitive Architecture**:

- **System 1 (Edge Heuristic Reflex):** Sub-100ms, low-power (<15W/node) distributed classification and probability scoring across edge nodes.
- **System 2 / "Step 2" (Workstation & Cloud Deliberation):** Deep reasoning, code generation, and complex trajectory execution hosted on the primary workstation GPU (`qwen3.6`, `devstral-small-2` on `chonk`) or upstream cloud models (Gemini, Vertex AI, OpenRouter).

This white paper documents the hardware topology, communication protocols, operational workloads, privacy guarantees, paired **WITH vs. WITHOUT `tev1`** empirical evaluation framework (Section 6), and architectural roadmap of the Jetson/Tev subsystem.

---

## 2. Cluster Topology & Physical Infrastructure

The Jetson cluster consists of four dedicated edge compute nodes (`node900`, `node901`, `node902`, and `node903`) residing on the lab's isolated management subnet (`10.10.12.0/24`). These four nodes operate directly in conjunction with the **OpenClaw orchestration instance** running on the primary workstation host **`chonk`** (`10.10.8.60`), which manages System 2 deliberation, local storage exports, and stateless request routing to the edge tier.

```mermaid
flowchart TB
    chonk["chonk (10.10.8.60)<br/>OpenClaw Orchestrator &amp; System 2 Host<br/>Radeon RX 9070 XT (16 GB) | Local Storage"]
    subnet["Edge Subnet: 10.10.12.0/24<br/>POST :11434/v1/systemone &amp; /api/embed"]

    n900["node900 (jetson-node01)<br/>Jetson Orin NX | 10.10.12.90<br/>tev1:0.8b"]
    n901["node901 (jetson-node02)<br/>Jetson Orin NX | 10.10.12.91<br/>tev1:0.8b"]
    n902["node902 (jetson-node03)<br/>Jetson Orin NX | 10.10.12.92<br/>tev1:0.8b / nomic-embed-text"]
    n903["node903 (jetson-node04)<br/>NVIDIA Tegra (EOL-OS Isolated) | 10.10.12.93<br/>tev1:0.8b"]

    pool["Ollama Edge Inference Pool<br/>(Homogeneous Round-Robin or Role-Specialized Shards)"]

    chonk --> subnet
    subnet --> n900
    subnet --> n901
    subnet --> n902
    subnet --> n903
    n900 --> pool
    n901 --> pool
    n902 --> pool
    n903 --> pool
```

### 2.1 Hardware Specifications

| Node Identifier | Hardware Platform | Compute & Memory Architecture | Primary Role |
| :--- | :--- | :--- | :--- |
| **`chonk` (`10.10.8.60`)** | Primary Developer Workstation | 16 GB AMD Radeon RX 9070 XT GPU, local NVMe & NFS storage exports | OpenClaw orchestrator, System 2 generative reasoning, and edge client router |
| **jetson-node01 (`node900`)** | NVIDIA Jetson Orin NX | 16 GB unified LPDDR5, Ampere GPU, 8-core ARMv8.2 | Primary System 1 inference worker (`10.10.12.90:11434`) |
| **jetson-node02 (`node901`)** | NVIDIA Jetson Orin NX | 16 GB unified LPDDR5, Ampere GPU, 8-core ARMv8.2 | Secondary System 1 inference worker (`10.10.12.91:11434`) |
| **jetson-node03 (`node902`)** | NVIDIA Jetson Orin NX | 16 GB (Upgrading to 32 GB), Ampere GPU | Inference worker & telemetry collector (`10.10.12.92:11434`) |
| **jetson-node04 (`node903`)** | NVIDIA Tegra SoC | aarch64, Ubuntu 18.04 LTS (kernel 4.9.337-tegra), 60 GB eMMC | Edge application runtime & auxiliary decisioning (`10.10.12.93:11434`) |

### 2.2 OpenClaw Integration, Storage & Network Fabric

- **OpenClaw <-> Jetson Orchestration:** The OpenClaw runtime on `chonk` (`10.10.8.60`) acts as the control plane and System 2 execution host, dispatching high-frequency triage and gating queries to the 4-node Jetson pool (`node900`–`node903`) over the local lab network without contending for `chonk`'s 16 GB desktop VRAM.
- **Workstation-Backed Storage:** Model artifacts, evaluation traces, and lab backups are hosted on `chonk`'s local storage volumes (exported to lab subnets via NFS as needed), keeping the four Jetson edge nodes lightweight and stateless.
- **Thermal & Power Envelope:** Each Orin NX module draws between 10W and 15W under active inference load, allowing 24/7 continuous triage operations at a fraction of desktop idle power.
- **Node Redundancy & Role Specialization:** All four edge inference endpoints (`node900`–`node903`) expose standard HTTP sockets on port `11434`, supporting both homogeneous stateless round-robin load distribution and *role-specialized heterogeneous topologies*—for example, dedicating `node902` to dense embeddings (`nomic-embed-text`) while sharding parallel `tev1:0.8b` rubrics across `node900`, `node901`, and `node903` (Section 4.4).

---

## 3. The Tev Model Family & Jev Protocol

The core intelligence powering the edge tier is the **Tev model family** (primarily `tev1:0.8b`), an open-weight, Jev-inspired decision model family engineered specifically for fast, deterministic heuristic classification rather than conversational prose generation [1, 3, 4].

### 3.1 Model Characteristics

- **Parameter Footprint:** ~800 Million parameters (quantized Q4_K_M / Q8_0), requiring ~500 MB to 1.2 GB of unified RAM.
- **Latency Profile:** Sub-80ms evaluation on Orin NX Ampere Tensor Cores.
- **Context Handling:** Optimized for concise state injection (256 to 2,048 tokens), matching the typical footprint of email headers, syslog alerts, or agent action prompts.

### 3.2 The Jev Protocol (`/v1/systemone`)

Unlike conversational chat completion endpoints (`/v1/chat/completions`) that generate token streams, Tev communicates via the **Jev Protocol** at `/v1/systemone`. This protocol accepts a contextual `state` block and an array of structured evaluation `questions`, returning machine-readable JSON probabilities and category decisions.

#### API Request Structure

```json
POST http://10.10.12.90:11434/v1/systemone
Content-Type: application/json

{
  "model": "tev1:0.8b",
  "state": "From: billing@cloud-vendor.com\nSubject: Invoice #8912 Due\nSnippet: Your monthly infrastructure charges for compute resources...",
  "questions": {
    "is_bill": {
      "type": "noul",
      "instructions": "Is this email probably a bill, invoice, payment request, or statement of account due?"
    }
  }
}
```

#### Evaluation Primitives

The protocol defines two foundational primitive types:

1. **`noul` (Continuous Probability Scoring):**
   - Evaluates a hypothesis against the state text and returns a normalized float probability score `[0.0, 1.0]`.
   - Used for threshold-based gating, anomaly detection, and relevance filtering.

   ```json
   {
     "answers": {
       "is_bill": {
         "noul": 0.9421
       }
     }
   }
   ```

2. **`choice` (Structured Multi-Class Taxonomy):**
   - Evaluates state text against an explicit dictionary of categorical criteria, returning the winning label and confidence metric.

   ```json
   {
     "category": {
       "type": "choice",
       "instructions": "What category of expense or bill is this?",
       "criteria": {
         "utilities": "Electricity, gas, water, internet, or trash",
         "cloud_saas": "Software, cloud compute, or hosting infrastructure",
         "telecom": "Mobile phone, cellular, or data carrier"
       }
     }
   }
   ```

### 3.3 Client-Side Load Balancing

Workstation and agent client scripts utilize lightweight round-robin load distribution across the cluster. If an individual node is rebooting or under maintenance (such as during SD card flashing or firmware updates), the client seamlessly shifts inference to the next healthy node:

```python
JETSON_NODES = [
    "http://10.10.12.90:11434",
    "http://10.10.12.91:11434",
    "http://10.10.12.92:11434",
    "http://10.10.12.93:11434",
]
```

---

## 4. Operational Workloads & In-Lab Applications

### 4.1 Two-Stage High-Volume Inbox & Document Triage (`find_bills_tev.py`)

A production demonstration of the Jetson/Tev pipeline is the automated document and email triage engine. When scanning hundreds of raw messages:

- **Stage 1 (Coarse Gate):** Tev evaluates an initial `noul` query (`is_bill`) across candidate headers in parallel across the Jetson nodes. Messages scoring below threshold (e.g., `< 0.80`) are immediately discarded in under 100ms.
- **Stage 2 (Fine Taxonomy):** Only candidates exceeding the threshold trigger a secondary `choice` request to determine expense categorization.
- **Result:** Zero external LLM token expenditure, zero latency degradation on the primary workstation, and complete avoidance of cloud API billing.

### 4.2 Agentic Tool-Execution Safety Gating

Autonomous agents frequently require confirmation before dispatching disruptive bash commands, deleting files, or pushing network changes. Routing safety rubrics through Tev allows the system to evaluate:

- *Is this command destructive to permanent storage?*
- *Does this action cross environmental trust boundaries?*
Tev provides an instantaneous policy check before yielding execution to the agent loop, analogous to test-time action verification for generative policies [5].

### 4.3 Memory Compaction & Candidate Promotion

During agent "dreaming" and memory flush cycles, hundreds of raw interaction traces are evaluated. Tev acts as an automated filter, ranking interaction candidates by durability value before promoting high-signal facts into long-term `MEMORY.md` registers.

### 4.4 Multi-Stage Opportunity & Recruiting Triage (`job_scout.py` + `jetson_scorer.py`)

A high-volume, asynchronous production workload demonstrating **role-specialized heterogeneous execution** across all four Jetson nodes is the lab's end-to-end automated opportunity-scouting and application pipeline, which compresses thousands of noisy public Applicant Tracking System (ATS) postings into a high-signal shortlist before ever waking up metered Step 2 frontier models with multi-file ground-truth context:

```mermaid
flowchart TD
    S0["Stage 0: Public ATS Ingestion (job_scout.py on chonk)<br/>Ashby · Greenhouse · Lever · Remotive · Arbeitnow<br/>0.5s Pacing · Composite Dedupe · Zero-Token Pre-Flight"]
    S1a["Stage 1a: Edge Embedding Filter (node902 · 10.10.12.92)<br/>nomic-embed-text → Cosine Similarity vs. Candidate Profile"]
    S1b["Stage 1b: Parallel Sharded System 1 Triage (jetson_scorer.py)<br/>ThreadPoolExecutor(3) → /v1/systemone (tev1:0.8b, output_tokens: 0)<br/>node900: gate + logistics | node901: pillars 1-2 | node903: pillars 3-4"]
    Gate{"3-Tier Routing + Binary Gate<br/>DISQUALIFY | DEFER (&lt;65) | TAILOR (65–79) | APPLY (≥80)"}
    Drop["Dropped / Cached Locally<br/>(Zero Cloud LLM Token Burn)"]
    S2["Stage 2: Workspace Scaffolding (--ingest)<br/>notes.txt · README.md · evaluation.json"]
    S3["Stage 3: Step 2 Escalation &amp; Ground-Truth Tailoring (evaluator.py)<br/>Injects Canonical LaTeX Ground Truth · Strict Word Budgets"]
    S4["Stage 4: Deterministic PDF Build &amp; Assertion<br/>Semantic HTML/CSS → Headless Chromium · Assert pages == 1"]
    S5["Stage 5: Unidirectional Audit Ledger (sync_tracker.py)<br/>YAML SSOT → Statutory Metadata Audit · Staleness Alert · Atomic Sync"]

    S0 --> S1a --> S1b --> Gate
    Gate -- "DEFER / DISQUALIFY" --> Drop
    Gate -- "APPLY / TAILOR" --> S2 --> S3 --> S4 --> S5
```

- **Stage 0 (Public ATS Ingestion & Deterministic Pre-Flight — `job_scout.py`):** Polls unauthenticated JSON job-board APIs directly (Ashby, Greenhouse, Lever, Remotive, Arbeitnow) with `0.5s` pacing, exponential backoff on HTTP `429`/`503`, HTML/boilerplate stripping, and 30-day composite deduplication (`company::title::location` in `scouted_cache.json`). Zero-token Python heuristics drop clear non-matches (mandatory active clearances, out-of-corridor on-site roles, below-floor compensation bands, negative title keywords). In a representative production scan, ingestion compressed **7,763 raw postings → 7,556 deduplicated → 320 qualified candidates** (with **13,939** public postings cached locally).
- **Stage 1a (Edge Embedding Pre-Filter — `node902`):** `node902` (`10.10.12.92:11434`) serves `nomic-embed-text` (`POST /api/embeddings`, `keep_alive: "30m"`) over the first 1,200 characters of each sanitized description, computing dense cosine similarity against a cached candidate capability profile and logging `embed_similarity` and `embed_ms`.
- **Stage 1b (Parallel Sharded `tev1:0.8b` Rubric — `node900`, `node901`, `node903`):** Rather than issuing six sequential evaluations, `jetson_scorer.py` dispatches six structured `choice` questions (`state = description[:750]`) in **three concurrent two-question `/v1/systemone` shards** via `ThreadPoolExecutor(max_workers=3)` at **zero generated output tokens** (`output_tokens: 0`):

  | Edge Node | Hardware | 2-Question Shared-Prefill Shard | Rubric Role / Weight |
  | :--- | :--- | :--- | :--- |
  | **`node900`** (`10.10.12.90`) | Jetson Orin NX | `clearance_blocker`, `location_comp_fit` | Hard binary gate + Pillar 5 (**15%**) |
  | **`node901`** (`10.10.12.91`) | Jetson Orin NX | `cloud_security`, `telemetry_secops` | Pillar 1 (**25%**) + Pillar 2 (**20%**) |
  | **`node903`** (`10.10.12.93`) | Legacy Tegra SoC | `ai_agents_stack`, `architecture_leadership` | Pillar 3 (**25%**) + Pillar 4 (**15%**) |

  Instead of relying on brittle argmax labels, each 4-level pillar (`strong=1.0`, `moderate=0.6`, `weak=0.2`, `none=0.0`) computes a continuous 0–100 score via **probability-weighted expectation** over its calibrated `choice` distribution:

  $$\text{Score} = \sum_{p=1}^{5} w_p \sum_{k \in \{\text{strong, moderate, weak, none}\}} v_k \cdot P_p(k)$$

  combined with a hard binary override (`DISQUALIFY`) and three-tier routing (`APPLY ≥ 80`, `TAILOR 65–79`, `DEFER < 65`).
- **Stage 2–3 (Workspace Scaffolding & Grounded Step 2 Escalation — `evaluator.py`):** Only shortlisted `APPLY`/`TAILOR` postings are scaffolded (`notes.txt`, `README.md`, `evaluation.json`) and escalated to heavyweight Step 2 models (e.g., via OpenRouter). Every Step 2 drafting/audit prompt injects canonical multi-file LaTeX ground truth (`load_ground_truth()`) to prevent hallucination and enforces strict preventative word budgets (400–450 words for a 1-page cover letter; 600–680 words for a 1-page tailored resume).
- **Stage 4–5 (Deterministic PDF Verification & Audit Ledger — `sync_tracker.py`):** Tailored drafts compile from print-engineered HTML5/CSS via headless Chromium (`--print-to-pdf`) gated by a hard `pypdf`/`pdfinfo` assertion (`pages == 1`). Lifecycle state transitions (`draft → tailored → sent → interview/rejected`) write to an authoritative YAML ledger (`applications.yaml`), running automated statutory work-search metadata audits, 14-day staleness alerts, and atomic spreadsheet sync (`os.replace`).

**Straggler & Reproducibility Takeaway:** Because the three parallel shards join on a thread-pool barrier, wall-clock scoring latency per candidate is governed by $\max(T_{900}, T_{901}, T_{903})$—making this live production workload a zero-PII demonstration of both shared-prefill 2-question batching and the legacy `node903` straggler effect evaluated in Section 6, while logging per-node telemetry (`embed_ms`, `tev1_node_ms`, `wall_ms`) directly in `evaluation.json`.

---

## 5. Security & Privacy Advantages

Deploying Tev models to dedicated on-premise edge silicon provides fundamental architectural safeguards:

1. **Air-Gapped Privacy Boundaries:** Sensitive operational records—such as credential alerts, internal host IP mappings, invoices, and server logs—are evaluated entirely within the `10.10.12.x` perimeter. No customer, personal, or infrastructure data leaves the physical lab, unlocking zero-egress compliance arbitrage under HIPAA, FERPA, or CUI/defense data-residency mandates.
2. **Deterministic Governance:** Unlike open-ended conversational models that can suffer from prompt injection or instruction drift, the Jev `/v1/systemone` schema enforces strictly typed outputs (`float` or `enum`), making downstream agent decisions resistant to generative hijacking while supporting cost-weighted three-zone routing (`[2]`).
3. **Workstation VRAM Isolation:** By isolating heuristic inference on Jetson unified memory, the primary developer environment on `chonk` maintains 100% of its VRAM dedicated to heavy coding models and interactive reasoning loops.
4. **Legacy-Hardware Containment (Untrusted-OS / Trusted-Function Isolation):** Repurposing end-of-life edge hardware (such as `node903` running Ubuntu 18.04 / kernel 4.9) inside a safety gating plane requires strict architectural containment. Legacy workers are isolated via VLAN micro-segmentation (accepting inbound TCP `11434` solely from `chonk` with zero outbound internet egress), read-only root filesystems, zero stored credentials or tokens, pure-function stateless `/v1/systemone` execution, and randomized canary cross-verification against Orin NX nodes (`node900–902`).

---

## 6. Empirical Evaluation & Results (WITH vs. WITHOUT `tev1`)

### 6.1 Experimental Premise & Paired A/B Methodology

The core empirical premise of Project Tev is a **paired A/B ablation** comparing identical OpenClaw agent workloads executed **WITHOUT `tev1`** versus **WITH `tev1`** in front of heavyweight System 2 ("Step 2") models:

- **Control Arm (WITHOUT `tev1` — Step 2 Only):** Every triage, safety-gating, memory-compaction, telemetry-filtering, and complexity-routing prompt is dispatched directly to the configured Step 2 model—either locally on `chonk` (`qwen3.6`, `devstral-small-2`) or via upstream cloud APIs (Google Gemini `[6]`, Vertex AI, OpenRouter; exact API model snapshots and query dates are recorded per run in `decision_audit.jsonl`).
- **Treatment Arm (WITH `tev1` — System 1 + Step 2 Escalation):** Every decision first passes through `tev1:0.8b` (`POST /v1/systemone`) on `node900–903` using cost-weighted three-zone routing (`[2]`: Auto-Reject `< τ_low`, Escalate `[τ_low, τ_high]`, Auto-Approve `> τ_high`). The Step 2 model is invoked *only* on escalated tasks.

Because every escalated task pays a double latency tax ($T_1 + T_2$) while deflected tasks pay only $T_1$, adding `tev1` reduces mean end-to-end time to task completion if and only if the deflection rate $d$ satisfies the **Escalation Tax Break-Even Condition**:

$$T_{\text{with}} = T_1 + (1 - d)\,T_2 < T_2 \iff d > \frac{T_1}{T_2}$$

### 6.2 Task-Completion Time Graphs & Data Binding

The LaTeX build (`jetson-tev-cluster-whitepaper.tex`) renders **Figure 2** directly via `pgfplots` with two side-by-side panels:

- **Panel (a) — Time to Task Completion (`p50` ms, WITHOUT `tev1` vs. WITH `tev1` + Step 2):** Data-driven grouped bar chart bound directly to `results/task_completion_times.csv` (currently zero-initialized / marked *Pilot Data Pending* so no synthetic data is plotted). Overwriting `results/task_completion_times.csv` with pilot runs and executing `make` regenerates the figure automatically.
- **Panel (b) — Analytical Escalation-Tax Break-Even Region ($T_{\text{with}}/T_2$ vs. Deflection Rate $d$):** Closed-form curves illustrating net time saved ($T_{\text{with}} < T_2$) vs. latency penalty ($T_{\text{with}} > T_2$) across three $T_1/T_2$ ratios: Orin NX vs. local Step 2 (`0.03`), Orin NX vs. cloud Flash (`0.15`), and legacy `node903` vs. cloud Flash (`0.35`).

### 6.3 Paired Summary Results Tables (Pending Empirical Pilot Population)

**Table 2 — Paired Task-Completion Time, Callout Deflection & Three-Zone Fidelity (WITHOUT `tev1` vs. WITH `tev1` + Step 2):**

| Workload Category | Mode | Calls (No → With) | Deflection $d$ | `p50` Time (No → With) | `p95` Time (No → With) | Net Time $\Delta$ | 3-Zone Fidelity |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Inbox / Document Triage | Async | — | — | — | — | — | — |
| Tool-Execution Safety Gate | Sync | — | — | — | — | — | — |
| Memory Compaction | Async | — | — | — | — | — | — |
| Syslog / Telemetry Filtering | Async | — | — | — | — | — | — |
| Complexity Routing | Sync | — | — | — | — | — | — |
| Opportunity Triage (ATS) | Async | — | — | — | — | — | — |
| **Total / Weighted Mean** | — | — | — | — | — | — | — |

**Table 3 — Systems Economics, Prompt-Cache TTL & Workstation VRAM Impact:**

| Evaluation Dimension | Step 2 Only (No `tev1`) | With `tev1` + Step 2 | Delta ($\Delta$) | Measurement Source / Economic Lever |
| :--- | :---: | :---: | :---: | :--- |
| Full-Context Wake-Ups (15k–60k tok) | — | — | — | `decision_audit.jsonl` (`context_tokens_avoided`) |
| Upstream Prompt-Cache Hit Rate (%) | — | — | — | Cache-TTL drift (`seconds_since_last_s2_call` vs. 5 min) |
| `chonk` VRAM Swaps / KV Evictions | — | — | — | `rocm-smi` + reclaimed developer wait min/wk |
| Energy & Embodied Carbon (kJ / $\text{gCO}_2\text{e}$) | — | — | — | `tegrastats` vs. `chonk` (~\$50–\$80/yr) + 3–5 yr lifecycle extension |
| SRE Maintenance & Fine-Tune Cost | \$0 local | — | — | MTBI labor hrs + \$0 CURC / ~\$17 fine-tune (`[3, 4]`) |

### 6.4 Key Analytical Questions Evaluated by Pilot Data

1. **Synchronous vs. Asynchronous Latency Regimes:** Against local ~2.5 s Step 2 models on `chonk`, `tev1` becomes net time-positive at $d > 3\%$, whereas routing synchronous tasks through legacy `node903` against a ~500 ms cloud Flash endpoint requires $d > 35\%$ unless mitigated by latency-weighted routing, hedged requests, or shared-prefill batching ($k \in \{2, 4, 8\}$).
2. **Context-Wakeup ROI vs. Prompt-Cache TTL Expiration:** Deflecting routine OpenClaw events avoids 15k–60k token full-context turns (`[1]`), but stretching inter-escalation intervals past ~5-minute prompt-cache TTLs can trigger cache-miss prefill penalties on escalated turns; logging `upstream_cache_read_tokens` and `upstream_cache_creation_tokens` captures the true net USD delta.
3. **Hardware Viability Frontier, Circular Sustainability & Multi-Step Reliability:** Benchmarking Orin NX (`node900–902`), legacy Tegra (`node903`), and retired x86 hardware establishes both the *economic accessibility floor* (minimum capital required for viable local gating) and the *environmental payoff* (operational joules plus avoided embodied carbon from extending depreciated silicon 3–5 years). Simultaneously, stratifying three-zone calibration (`[2]`) across `Q4_K_M` vs. `Q8_0` and multi-step agent DAG depth (`[5]`) distinguishes stateless ingress gates safe for 0.8B deflection from mid-loop/egress actions requiring Step 2 verification.

---

## 7. Current Limitations & Roadmap

### 7.1 Known Constraints

- **Ollama Protocol Support:** While native `/v1/systemone` operates reliably across the Jetson cluster nodes, legacy Ollama v0.35 builds on certain workstation targets exhibited JSON parsing defects on object formats. Upgrading and standardizing runtime versions across all lab daemons remains an ongoing operational priority.
- **Edge Storage Endurance & SRE Maintenance Tax:** MicroSD card corruption on edge nodes under heavy random I/O (as observed during the `node902` maintenance event) and legacy OS quirks (`node903` Ubuntu 18.04 / kernel 4.9) demonstrate that depreciated hardware carries \$0 CapEx but non-zero operational TCO. Moving to NVMe M.2 solid-state storage and explicitly measuring Mean Time Between Interventions (MTBI) and SRE maintenance hours is essential for rigorous TCO accounting.
- **Prompt-Cache TTL Trade-Off & Escalation Tax:** High deflection rates (80–90%) can stretch intervals between System 2 escalations past ~5-minute upstream/local prompt-cache TTLs, risking cache-miss prefill storms on escalated turns; similarly, interactive workloads must satisfy the net timing break-even condition ($T_1 < d \cdot T_2$), and multi-step agent loops must guard against compounding error across decision hops (`[5]`).

### 7.2 Architectural Roadmap

1. **Minimal Empirical Pilot (Immediate Priority):** Replay 200–500 anonymized OpenClaw events across `node900–903` (see `EXPERIMENTS-AND-USE-CASES.md`) to populate three core empirical tables before expanding manuscript prose: (a) deflection rate and three-zone cost-weighted accuracy/ECE (`[2]`), (b) Orin NX vs. `node903` vs. `chonk`/Gemini Flash latency and $T_1 < d \cdot T_2$ break-even, and (c) avoided full-context wake-ups (15k–60k tokens), prompt-cache TTL impact, and `chonk` VRAM-swap savings.
2. **Dual Orin NX 64 GB Upgrade & Hardware Viability Frontier:** Complete the NVMe/32 GB rebuild of `node902` and benchmark Orin NX (`node900–902`), legacy Tegra (`node903`), and depreciated CPU-only x86 hardware to establish a concrete **Hardware Viability Frontier** and circular-IT embodied+operational carbon model.
3. **Native OpenClaw Integration & \$17 Domain Fine-Tuning Track:** Wire `agents.defaults.decisionModel` in `openclaw.json` directly to the Jetson cluster (`[1]`) and, where zero-shot `tev1:0.8b` exhibits miscalibration on Stash House / OpenClaw rubrics, apply a one-time ~\$17 domain fine-tune (`[3, 4]`)—or a \$0 run on CU Boulder CURC Alpine Trailhead GPUs—rather than incurring recurring cloud API spend.
4. **Continuous Benchmarking & Evals:** Build automated latency, calibration, perturbation-audit (`[2]`), temporal multi-step DAG (`[5]`), and legacy-OS containment suites in `evals/` to benchmark `tev1:0.8b` against emerging edge architectures (e.g., SmolLM, Qwen2.5-0.5B, MobileLLM).

---

## 8. Conclusion

The combination of the 4-node NVIDIA Jetson edge cluster (`node900`–`node903`), Tev decision models, and the OpenClaw orchestration host on `chonk` provides Bitsmasher Lab and CU Denver AI security research initiatives with a robust, energy-efficient, and air-gapped heuristic reflex layer. By offloading high-velocity classification from desktop GPUs to distributed edge nodes, the architecture achieves sub-second agent responsiveness while preserving workstation resources and strict data privacy.

**Broader Impacts:** Beyond single-lab performance, establishing an empirical Hardware Viability Frontier for sub-1 GB decision models directly addresses two coupled societal challenges: lowering the wealth barrier to private, capable agentic AI—enabling students, job seekers, public universities, clinics, and independent researchers to run high-volume workflows such as local opportunity screening or inbox triage on modest or depreciated silicon rather than paying recurring cloud API rent—while extending hardware lifecycles to reduce e-waste, embodied carbon, and reliance on perpetual new semiconductor extraction.

---

## 9. Funding Disclosure, Institutional Affiliation & Compliance Statement

- **Institutional Affiliation:** This research is conducted by Principal Investigator **Franklin E. Diaz**, Adjunct Faculty in Information Systems, Business School, **University of Colorado Denver** (Office: BUS 6204; ORCID: `0000-0003-4586-8500`), in collaboration with **Bitsmasher Lab**.
- **Funding Status & Federal Grant Compliance:** The baseline architecture, hardware deployment (`chonk` and `node900`–`node903`), and empirical design documented in this working draft were **independently self-funded** on private on-premises laboratory equipment; **no direct federal grant funds were expended** in the production of this draft. This research informs ongoing federal and institutional sponsored-project proposals routed through the **University of Colorado Denver Office of Grants and Contracts (OGC)** and **Research Development Office (RDO)** (including National Science Foundation Secure and Trustworthy Cyberspace [NSF SaTC] and cloud research credit programs). In accordance with **2 CFR Part 200** and **NSF Proposal & Award Policies & Procedures Guide (PAPPG)** requirements, any subsequent phases, derivative publications, or benchmark evaluations supported by federal awards or shared federally subsidized HPC infrastructure (such as the University of Colorado Research Computing Alpine cluster, jointly funded by CU Boulder, CU Anschutz, CSU, and NSF Award `#2201538`) will explicitly cite all applicable federal award numbers.
- **Federal Disclaimer:** Any opinions, findings, and conclusions or recommendations expressed in this material are those of the author(s) and do not necessarily reflect the views of the University of Colorado Denver, the National Science Foundation, or any other funding agency.
- **Conflict of Interest (COI) Disclosure:** The Principal Investigator maintains current institutional Conflict of Interest disclosures through the University of Colorado electronic Research Administration (`era.cu.edu`) system and completed CU Denver OGC sponsored-projects compliance training. This work is independent academic and laboratory research distinct from commercial employment affiliations.
- **Use of Generative AI and AI-Assisted Tools:** During the preparation of this manuscript and its supporting engineering artifacts, the author used Google Gemini models (via Google Antigravity) and local OpenClaw agent tooling to assist with experimental design refinement, GNU Autotools and LaTeX/`pgfplots` build scaffolding, script drafting, and editorial polishing. All architectural decisions, laboratory infrastructure configurations, empirical measurements, citations, and analytical claims were independently reviewed, verified, and approved by the human author, who assumes sole responsibility for the accuracy and integrity of this work.

---

## References

1. Ruslan Atnagulov. *Local Classification in OpenClaw with Ollama and Tev1*. DEV Community, October 11, 2026. Available at: <https://dev.to/metaguru/local-classification-in-openclaw-with-ollama-and-tev1-g6n> (accessed November 30, 2026).
2. Julien Delaunay. *Can the Confidence and Decisions of System 1 Models Be Trusted? An Explainability and Perturbation Audit of Jev-Style Decision Models*. arXiv preprint `arXiv:2611.12521v1` [cs.LG, cs.CL], November 9, 2026. Available at: <https://arxiv.org/html/2611.12521v1> (accessed November 30, 2026).
3. Hassan El Mghari. *How to Train Your Own Jev for $17*. Together AI Blog, September 23, 2026. Available at: <https://www.together.ai/blog/how-to-train-your-own-jev> (accessed November 30, 2026).
4. Together AI. *Tev1: Open-Weight, Jev-Inspired Decision Model, Training Data Recipe, and Code*. GitHub repository (MIT License), September 2026. Available at: <https://github.com/togethercomputer/tev1> (accessed November 30, 2026).
5. Haoxuan Wang, Wayne Wu, Yan Yan, and Bolei Zhou. *Looking Back to Move Forward: Temporal Verification for Generative Robot Policies*. arXiv preprint `arXiv:2609.39038v1` [cs.RO], September 30, 2026. Available at: <https://arxiv.org/html/2609.39038v1> (accessed November 30, 2026).
6. Gemini Team, Google. *Gemini: A Family of Highly Capable Multimodal Models*. arXiv preprint `arXiv:2312.11805` [cs.CL], December 2023. Available at: <https://arxiv.org/abs/2312.11805>.

Full BibTeX database: [`mybib.bib`](mybib.bib).
