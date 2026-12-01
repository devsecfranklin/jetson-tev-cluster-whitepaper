# Project Tev: Edge-Accelerated Decision Models on NVIDIA Jetson

This repository houses the architectural documentation, LaTeX source, and compiled PDF for the **University of Colorado Denver (Information Systems, Business School) & Bitsmasher Lab** technical white paper on operating **Tev decision models** across a 4-node NVIDIA Jetson edge cluster (`node900`–`node903`) working in conjunction with the **OpenClaw** orchestration instance on **`chonk`**.

## Documents

- [**`jetson-tev-cluster-whitepaper.md`**](jetson-tev-cluster-whitepaper.md) — Markdown source for the technical white paper covering cluster topology (`chonk` + `node900`–`node903`), the Jev `/v1/systemone` protocol, operational workloads (e.g. `find_bills_tev.py`), security boundaries, roadmap, and federal grant funding disclosure.
- [**`jetson-tev-cluster-whitepaper.tex`**](jetson-tev-cluster-whitepaper.tex) — Two-column LaTeX research white paper source (with `DRAFT` watermark, TikZ topology diagram, `booktabs` hardware table, CU Denver affiliation, federal compliance funding disclosure, and BibTeX references).
- [**`mybib.bib`**](mybib.bib) — BibTeX bibliography database (`\bibliographystyle{plain}` per [`n0ctilucent/latex-tips`](https://github.com/n0ctilucent/latex-tips) conventions).
- [**`jetson-tev-cluster-whitepaper.pdf`**](jetson-tev-cluster-whitepaper.pdf) — Compiled PDF white paper (`latexmk -pdf jetson-tev-cluster-whitepaper.tex`).
- [**`EXPERIMENTS-AND-USE-CASES.md`**](EXPERIMENTS-AND-USE-CASES.md) — Experimental roadmap and lab use cases, including the flagship WITH vs. WITHOUT Tev callout-deflection study (OpenClaw, Vertex AI, Gemini, OpenRouter), scaling/VRAM/energy benchmarks, and AI security evaluations.

## Quick Reference

- **Principal Investigator:** Franklin E. Diaz — University of Colorado Denver (Business School, Information Systems) & Bitsmasher Lab (ORCID: `0000-0003-4586-8500`)
- **Orchestrator / System 2 Host:** `chonk` (`10.10.8.60`) — OpenClaw instance & AMD Radeon RX 9070 XT (16 GB)
- **Model:** `tev1:0.8b` (Q8_0 / Q4_K_M quantized edge decision model)
- **Protocol:** Jev System 1 Protocol (`POST /v1/systemone`)
- **Edge Inference Endpoints (4-Node Jetson Cluster):**
  - `http://10.10.12.90:11434` (`node900` / `jetson-node01`)
  - `http://10.10.12.91:11434` (`node901` / `jetson-node02`)
  - `http://10.10.12.92:11434` (`node902` / `jetson-node03`)
  - `http://10.10.12.93:11434` (`node903` / `jetson-node04`)
