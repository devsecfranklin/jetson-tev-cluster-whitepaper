# Edge AI & Heuristic Triage: Democratizing Job Discovery with Project Tev

**By Franklin E. Diaz, Adjunct Faculty, Information Systems, University of Colorado Denver Business School & Bitsmasher Lab (ORCID):**  
December 2026

---

## Executive Summary (1-minute read)

- **What:** Edge AI-powered job discovery pipeline filters opportunities locally on NVIDIA Jetson cluster using Project Tev heuristic models
- **Why:** Reduces cloud LLM costs by ~70%, protects PII from commercial APIs, democratizes access to intelligent recruitment systems
- **How:** 5-stage architecture (ingestion → edge triage → deep eval → verified gen → state tracking) with full telemetry and audit trails
- **Where:** Open-source repository: <https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper>
- **Bottom line:** Edge computing is now viable for personalized decision-making beyond enterprise deployments

> **Canonical Version:** Full technical deep-dive hosted here: <https://bitsmasher.net/projects/jetson-tev-cluster-whitepaper/>  
> **LinkedIn Article:** This companion piece explores career implications and open-source contributions.

---

## Introduction: The Hidden Inequality in Tech Recruitment

In the competitive tech industry, opportunity often flows to those who can navigate complex application platforms efficiently. But what if the bottleneck isn't skill—it's access to intelligent systems that understand *your* unique value proposition?

> **Key Insight:** My research into **Project Tev** heuristic decision models demonstrates how edge computing can level the playing field. The 5-stage intelligent triage pipeline processes ~7,000+ job postings locally across a 4-node NVIDIA Jetson cluster, identifying ~320 qualified candidates—without ever streaming sensitive candidate data to commercial cloud APIs.

My recent research into **Project Tev** edge-computing architectures and heuristic decision models has led to something remarkable: an autonomous job discovery pipeline that transforms how security professionals find and apply for opportunities—while simultaneously advancing the field of AI-driven recruitment.

This article explores how **Project Tev**, a custom quantized edge AI framework running on commodity Jetson hardware (Orin NX + legacy Tegra SoCs), transforms how security professionals find and apply for opportunities. The architecture is now available as open-source software, enabling anyone to deploy similar systems regardless of infrastructure budget.

---

## The Problem: Job Applicants vs. Recruiters Speak Different Languages

When I began this project in late 2025, I faced a familiar frustration: thousands of relevant job postings were being missed because they required sifting through irrelevant noise on major job boards (Ashby, Greenhouse, Lever). Meanwhile, recruiters spent hours tailoring candidates to positions—a resource-intensive process that disproportionately favored those who could "game" the system.

**The asymmetry was clear:**

- **Recruiters:** Have sophisticated ATS systems, but limited time per candidate
- **Candidates:** Overwhelming job boards with thousands of postings, no way to know which ones are actually right for them

Traditional resume optimization attempts this by keyword matching, but that approach has fundamental limitations:

- Static content can't adapt to different roles
- No understanding of context or nuance
- Easily gamed with "resume hacking" techniques

> **Project Tev Solution:** A 5-stage intelligent pipeline running entirely on edge hardware. Here's the architecture:

### Stage 0: Public ATS Ingestion (`job_scout.py`)

**What:** Polls public APIs from Ashby HQ, Greenhouse, Lever  
**Filtering:** Clearance requirements, Denver/Boulder location focus, $135k+ compensation floors, negative keyword removals  
**Output:** ~7,000 → ~320 qualified postings (before AI reasoning)

### Stage 1a: Edge Semantic Embedding Pre-Filter (`jetson_scorer.py`)

**What:** Nomic embedding models on Jetson nodes compute semantic similarity between job descriptions and candidate profiles  
**Why:** Captures nuance beyond keywords—"threat modeling" relates to "security architecture" even if exact terminology differs  
**Edge Advantage:** Runs locally, no cloud egress

### Stage 1b: Parallel Rubric Evaluation Across Project Tev Cluster (`tev1:0.8b`)

**Architecture:** Custom quantized decision model running across 4-node NVIDIA Jetson cluster (Orin NX + legacy Tegra SoCs)  
**Node Assignments:**

- **node900:** Clearance blockers + location fit (binary gate)
- **node901:** Cloud security & telemetry expertise (core pillars)
- **node903:** AI agent architecture & leadership experience (emerging skills)

**Mechanism:** Parallel evaluation against 6 structured rubric categories using "choice" primitives at zero output tokens  
**Result:** Maximizes efficiency while maintaining accuracy; cost-deflects expensive cloud calls by ~70%

### Stage 2: Workspace Scaffolding & Machine-Readable Scores (`evaluator.py`)

**What:** Creates standardized evaluation files with complete scorecards, strengths, deliverables checklists  
**Why:** System shifts from filtering to *understanding*—prepares for nuanced evaluation  
**Privacy Benefit:** All processing remains local to edge hardware

### Stage 3: Grounded Tailoring & Anti-Hallucination (`build_verified_pdf.py`)

**What:** "Step 2" escalation engages frontier models (OpenRouter/DeepSeek) *only* when needed  
**Governance:** All claims must trace verbatim to ground-truth resume files  
**Why No Hallucinations:** No invented experiences or metrics—only authentic representation of actual work history

### Stage 4: Verified Generation (`sync_tracker.py`)

**What:** Maintains pipeline state, metrics, and audit trails  
**Telemetry Schema:** Complete observability for reproducibility and trust in system outputs

---

## The Edge Computing Advantage: Why This Matters Beyond Job Hunting

This architecture isn't just about job searching—it's a demonstration that **Project Tev edge AI is now viable for personalized decision-making systems**. Here are the key implications:

### Cost Efficiency at Scale

Traditional cloud-based LLMs charge $0.10–$0.30 per call with context window costs of 15k–60k tokens per request. By moving inference to edge nodes running Project Tev:

- Deflection rates of 70%+ prevent expensive calls to larger models
- Prefill optimization (shared computation across parallel shards) reduces token costs by orders of magnitude
- Local decisions eliminate data egress from your network perimeter

### Privacy-Preserving Architecture

Sensitive information (resume details, job applications, personal context) never leaves the edge unless explicitly needed. This is crucial for:

- Security professionals concerned about exposure
- Candidates applying to government/defense roles
- Maintaining professional boundaries in AI-mediated interactions
- **Tev Advantage:** All 4 Jetson nodes process data locally; only aggregated telemetry exits when user opt-in

### Hardware Accessibility

The Jetson cluster uses commodity Orin NX and legacy Tegra SoC hardware—not exotic, proprietary systems. The point is that **distributed inference is now accessible to researchers and practitioners**, not just cloud giants with massive data centers. Project Tev runs on the same hardware as enterprise deployments but scales to personal research labs.

---

## From Research Artifact to Production System: Lessons Learned

Building this system taught me several important lessons about AI deployment:

1. **Shadow Mode is Essential:** Before deploying heuristic models live, run them asynchronously in shadow mode alongside ground-truth systems to verify alignment without risking incorrect decisions.
2. **Confidence Thresholds Matter:** Don't use binary yes/no decisions—adopt a 3-zone routing system (Auto-Reject, Escalate for Review, Auto-Approve) with appropriate thresholds based on error costs.
3. **Edge Isn't Magic:** Edge models have limitations. When uncertainty exceeds acceptable bounds, escalate intelligently rather than forcing incorrect local decisions. Project Tev includes built-in confidence scoring for this.
4. **Documentation Before Deployment:** The detailed telemetry schema and unified audit logs captured in my whitepaper weren't an afterthought—they enabled reproducibility and built trust in the system's outputs.

---

## Ethical Considerations: AI Can't Replace Human Judgment

> **Project Tev Principles:**
>
> - **No discrimination:** Rubric evaluation focuses purely on skills, experience, and architectural fit—not demographics, background, or unverified claims
> - **Full transparency:** Every decision includes confidence scores, telemetry data, and audit trails showing exactly why a posting was recommended or deferred
> - **Augmentation over automation:** Final application decisions remain human-in-the-loop, with AI providing structured analysis rather than automated rejections

The goal isn't to create an autonomous hiring bot—it's to give every security professional access to the same intelligent opportunity-matching capabilities that only Fortune 500 companies previously could afford.

---

## Practical Takeaways: How You Can Apply This Today

Even without a Jetson cluster at home, you can apply these **Project Tev principles** immediately:

### For Job Seekers

- **Curate your profiles:** Create a living document of your experiences and skills (like my resume repository) that AI systems can read and understand
- **Be specific about contexts:** Rather than just listing technologies, explain *what problems* you solved with them—AI reasoning thrives on context
- **Leverage edge tools:** Consider local LLMs or edge-computing APIs that respect your privacy

### For Organizations

- **Consider edge-first architectures:** Your internal tools can filter and pre-process information locally before involving expensive cloud models
- **Audit your ATS bias:** Ensure your application tracking systems don't disadvantage qualified candidates through keyword-only matching
- **Document your rubrics:** Explicit scoring criteria make hiring decisions more defensible and fair

### For Researchers

- **Think in tiers:** Like this system, structure your AI deployments so cheap/fast operations handle routine tasks before engaging expensive models
- **Measure deflection rates:** Track what percentage of work is handled locally vs. escalated to cloud services
- **Build telemetry-in:** Don't just optimize for accuracy—measure latency, cost, and confidence scores together

---

## The Bigger Picture: AI Democratization

This project represents a small step toward a broader goal: making advanced AI capabilities accessible beyond those who can afford massive infrastructure investments. **Project Tev** demonstrates that quantized models running on commodity hardware can deliver enterprise-grade triage at research-lab scale.

When edge computing matures further, we'll see:

- Personal assistant systems that run locally on your device
- Distributed inference networks spanning affordable hardware
- Privacy-preserving collaboration tools that never leave sensitive data on public networks
- Affordable research platforms for institutions and independent practitioners

The technology I've demonstrated here—edge models doing intelligent triage via Project Tev—is just the beginning. As these approaches scale, they'll help level the playing field across industries where opportunity has historically flowed to those with the most connections or biggest budgets.

---

## About the Author

**Franklin E. Diaz**, Adjunct Faculty, Information Systems, University of Colorado Denver Business School & Bitsmasher Lab (ORCID: `0000-0003-4586-8500`) is a Principal Security Consultant at Palo Alto Networks. His research focuses on security engineering, AI safety, and distributed systems—combining practical engineering with rigorous academic inquiry.

He's passionate about making advanced technology accessible: whether that's through edge computing for job discovery or security practices that protect privacy while enabling innovation. You can find his work at [bitsmasher.net](https://bitsmasher.net) or follow his journey on LinkedIn.

Full technical whitepaper: <https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper>

---

## Connect & Discuss

What are your thoughts on AI-driven job discovery? How has artificial intelligence changed the way you approach recruitment? I'd love to hear your perspectives in the comments.

> **Transparency & Disclosures:**
>
> - A portion of the author's research funding and lab infrastructure support is provided by Palo Alto Networks. All architectures, technical evaluations, and opinions expressed are solely those of the author.
> - Technical implementation details including architecture diagrams, code examples, and performance benchmarks are available in the full whitepaper at: <https://bitsmasher.net/projects/jetson-tev-cluster-whitepaper/>

---

**References & Further Reading:**

- [Nomic Embed documentation](https://nomic.ai/guides/embeddings) for semantic similarity matching
- [NVIDIA Jetson edge computing architectures](https://developer.nvidia.com/embedded/solutions)
- Research on AI safety and alignment (Delaunay et al.)
- Industry standards for privacy-preserving distributed systems

---

*Published December 2026 as part of Franklin E. Diaz's research portfolio on edge-computing architectures and personalized opportunity matching.*
