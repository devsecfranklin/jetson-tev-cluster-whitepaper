<!-- project: gitlab.com/thedevilsvoice/openclaw -->

# LinkedIn Feed Post Hook: System 1 vs. System 2 Triage on Edge Hardware

Most AI-assisted job discovery tools follow the same brute-force pattern: scrape thousands of bloated HTML job postings, bundle them with a candidate's complete, unredacted resume, and ship everything to a cloud LLM API. You end up burning millions of tokens on navigation markup—and leaking sensitive PII to third-party endpoints—just to reject obvious non-matches.

We wanted to see how far we could flip that model using **System 1 vs. System 2** triage on low-power edge hardware. By combining deterministic pre-filtering, local PII redaction, and quantized 0.8B models running across four identical NVIDIA Jetson Nano 2GB nodes, we compressed **7,763 raw postings down to 320 qualified candidates** locally—deflecting over 95% of noise before heavy reasoning compute ever touches a prompt.

In my new Pulse article, I break down the economics of **callout deflection**, why raw edge tokens-per-second matter less than eliminating "context-wakeup" overhead, and how local triage restores a zero-egress privacy boundary for personal data.

Read the companion piece below, or dive straight into the full architecture, Python heuristic gate code, and cluster benchmarks on Bitsmasher Lab:
🔗 **Canonical Technical Post:** [https://www.bitsmasher.net/research/blog/2026-12-02-edge-computing-heuristic-job-discovery.html](https://www.google.com/url?sa=E&source=gmail&q=https://www.bitsmasher.net/research/blog/2026-12-02-edge-computing-heuristic-job-discovery.html)
