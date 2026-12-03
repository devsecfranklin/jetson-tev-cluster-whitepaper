# Edge-Accelerated Heuristic Triage: Operating Tev Decision Models on an NVIDIA Jetson Cluster

[![DOI](https://zenodo.org/badge/407849291.svg)](https://zenodo.org/badge/latestdoi/407849291)

## Overview

This white paper details the deployment and empirical evaluation of a 4-node NVIDIA Jetson Nano 2GB edge cluster (node900--node903) operating specialized Tev decision models (tev1:0.8b) via the Jev `/v1/systemone` protocol in conjunction with an OpenClaw orchestration instance on the `chonk` workstation host.

## Key Results

- **Up to 80% callout deflection** (45.0% overall) with **zero false deflections**
- **Exact Step~2 accuracy parity** across all four cloud models
- **738,000 avoided context-wakeup tokens** (46.1% cloud wakeup-cost reduction)
- Well-calibrated probabilities: ECE=0.1052, Brier=0.0973

## Hardware Configuration

- 4-node NVIDIA Jetson Nano 2GB cluster (`node900`--`node903`)
- Dual-Tier Cognitive Architecture: System~1 (edge heuristic reflex) + System~2/workstation deliberation
- Jev Protocol routing via `/v1/systemone`

## Documentation

See [`jetson-tev-cluster-whitepaper.tex`](./jetson-tev-cluster-whitepaper.tex) for the full technical white paper.

## Citation

```bibtex
@report{jetson_tev_2026,
  title = {Edge-Accelerated Heuristic Triage: Operating Tev Decision Models on an NVIDIA Jetson Cluster},
  author = {Diaz, Franklin E.},
  year = {2026},
  doi = {10.5281/zenodo.19122572}
}
```

## License

MIT License - See LICENSE file for details.
