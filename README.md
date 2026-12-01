# Project Tev: Edge-Accelerated Decision Models on NVIDIA Jetson

This directory houses the architectural documentation, prototypes, and evaluation suites for Bitsmasher Lab's **Tev decision model subsystem** running across our 4-node NVIDIA Jetson edge cluster.

## Documents

- [**`jetson-tev-cluster-whitepaper.md`**](jetson-tev-cluster-whitepaper.md) — Markdown source for the technical white paper on cluster topology, the Jev `/v1/systemone` protocol, operational workloads (e.g. `find_bills_tev.py`), security boundaries, and future roadmap.
- [**`jetson-tev-cluster-whitepaper.tex`**](jetson-tev-cluster-whitepaper.tex) — Two-column LaTeX research white paper source (with `DRAFT` watermark, TikZ topology diagram, and `booktabs` hardware table).
- [**`jetson-tev-cluster-whitepaper.pdf`**](jetson-tev-cluster-whitepaper.pdf) — Compiled PDF white paper (`latexmk -pdf jetson-tev-cluster-whitepaper.tex`).

## Quick Reference

- **Model:** `tev1:0.8b` (Q8_0 / Q4_K_M quantized edge decision model)
- **Protocol:** Jev System 1 Protocol (`POST /v1/systemone`)
- **Endpoints:**
  - `http://10.10.12.90:11434` (`node900` / `jetson-node01`)
  - `http://10.10.12.91:11434` (`node901` / `jetson-node02`)
  - `http://10.10.12.92:11434` (`node902` / `jetson-node03`)
  - `http://10.10.12.93:11434` (`node903` / `jetson-node04`)
- **Storage:** ClusterFS NFSv4.3 mount from `node374` (`/mnt/clusterfs`)
