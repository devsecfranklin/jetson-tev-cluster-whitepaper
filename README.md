# Project Tev: Edge-Accelerated Decision Models on NVIDIA Jetson

[![ORCID](https://img.shields.io/badge/ORCID-0000--0003--4586--8500-brightgreen)](https://orcid.org/0000-0003-4586-8500) [![Build LaTeX White Paper](https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper/actions/workflows/latex.yaml/badge.svg)](https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper/actions/workflows/latex.yaml) [![Markdown Lint](https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper/actions/workflows/markdown.yaml/badge.svg)](https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper/actions/workflows/markdown.yaml) [![Examples & Data Validation](https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper/actions/workflows/examples-check.yaml/badge.svg)](https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper/actions/workflows/examples-check.yaml)

This repository houses the architectural documentation, LaTeX source, and compiled PDF for the **University of Colorado Denver (Information Systems, Business School) & Bitsmasher Lab** technical white paper on operating **Tev decision models** across a 4-node NVIDIA Jetson edge cluster (`node900`–`node903`) working in conjunction with the **OpenClaw** orchestration instance on **`chonk`**.

## Documents

- [**`jetson-tev-cluster-whitepaper.md`**](jetson-tev-cluster-whitepaper.md) — Markdown source for the technical white paper covering cluster topology (`chonk` + `node900`–`node903`), the Jev `/v1/systemone` protocol, operational workloads (e.g. `find_bills_tev.py`), security boundaries, roadmap, and federal grant funding disclosure.
- [**`jetson-tev-cluster-whitepaper.tex`**](jetson-tev-cluster-whitepaper.tex) — Two-column LaTeX research white paper source (with `DRAFT` watermark, TikZ topology diagram, `booktabs` hardware table, CU Denver affiliation, federal compliance funding disclosure, and BibTeX references).
- [**`mybib.bib`**](mybib.bib) — BibTeX bibliography database (`\bibliographystyle{plain}` per [`n0ctilucent/latex-tips`](https://github.com/n0ctilucent/latex-tips) conventions).
- [**`jetson-tev-cluster-whitepaper.pdf`**](jetson-tev-cluster-whitepaper.pdf) — Compiled PDF white paper (`./bootstrap.sh && make`).
- [**`docs/EXPERIMENTS-AND-USE-CASES.md`**](docs/EXPERIMENTS-AND-USE-CASES.md) — Experimental roadmap and lab use cases, including the flagship WITH vs. WITHOUT Tev callout-deflection study (OpenClaw, Vertex AI, Gemini, OpenRouter), timing/TCO economics, Hardware Viability Frontier, ATS opportunity triage, and AI security evaluations.
- [**`results/task_completion_times.csv`**](results/task_completion_times.csv) — Raw CSV input driving Figure 2(a) (`pgfplots`) in the LaTeX white paper (documented in [`results/README.md`](results/README.md)).
- [**`examples/`**](examples/README.md) — Sanitized, runnable reference source code for Section 4.1 (`bills_triage/find_bills_tev.py`) and Section 4.4 (`opportunity_triage/`: `job_scout.py`, `jetson_scorer.py`, `evaluator.py`, `build_verified_pdf.py`, `sync_tracker.py`, plus example configs and `requirements.txt`).
- [**`llms.txt`**](llms.txt), [**`CITATION.cff`**](CITATION.cff) & [**`.zenodo.json`**](.zenodo.json) — Machine-readable repository index for LLMs/agents, CFF 1.2.0 citation metadata, and Zenodo archival metadata (ORCID linked).
- [**`configure.ac`**](configure.ac) / [**`Makefile.am`**](Makefile.am) / [**`bootstrap.sh`**](bootstrap.sh) — Lightweight GNU Autotools build system (modeled on `template-latex` and [`n0ctilucent/latex-tips`](https://github.com/n0ctilucent/latex-tips)) checking LaTeX toolchain dependencies (`aclocal/latex-m4/`) and driving `latexmk` + visual QA targets.

## Building the White Paper (Autotools)

```bash
# 1. Generate configure and Makefile (checks pdflatex, bibtex, amsmath, fontenc, latexmk, pdftoppm)
./bootstrap.sh

# 2. Build jetson-tev-cluster-whitepaper.pdf (zero --shell-escape multi-pass latexmk)
make

# 3. Inspect log for warnings or box overflows
make check-log

# 4. Render 150 DPI PNGs into build/preview/ for visual layout QA
make preview

# 5. Clean auxiliary files (keeps PDF) or full clean (removes PDF too)
make clean-aux    # or: make clean
make mrproper
```

## Quick Reference

- **Principal Investigator:** Franklin E. Diaz — University of Colorado Denver (Business School, Information Systems) & Bitsmasher Lab — ORCID: [`0000-0003-4586-8500`](https://orcid.org/0000-0003-4586-8500)
- **Orchestrator / System 2 Host:** `chonk` (`10.10.8.60`) — OpenClaw instance & AMD Radeon RX 9070 XT (16 GB)
- **Model:** `tev1:0.8b` (Q8_0 / Q4_K_M quantized edge decision model)
- **Protocol:** Jev System 1 Protocol (`POST /v1/systemone`)
- **Edge Inference Endpoints (4-Node Jetson Cluster):**
  - `http://10.10.12.90:11434` (`node900` / `jetson-node01`)
  - `http://10.10.12.91:11434` (`node901` / `jetson-node02`)
  - `http://10.10.12.92:11434` (`node902` / `jetson-node03`)
  - `http://10.10.12.93:11434` (`node903` / `jetson-node04`)
