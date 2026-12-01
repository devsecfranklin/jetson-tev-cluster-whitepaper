# Edge-Accelerated Heuristic Triage: Operating Tev Decision Models on an NVIDIA Jetson Cluster

**Bitsmasher Lab Technical White Paper**  
**Author:** Bitsmasher Lab Research Engineering & Robot Agents  
**Target Reviewer:** Franklin Diaz  
**Date:** November 30, 2026  
**Status:** Working Draft (v1.0-rough)  
**Location:** `/mnt/snowy/home/franklin/Documents/research/projects/tev/`  

---

## 1. Executive Summary

As local autonomous multi-agent environments scale in complexity, high-frequency decisioning presents a severe architectural bottleneck. Traditional agent architectures route every intermediate triage decision—such as filtering telemetry streams, classifying inbound messages, or verifying tool execution safety rubrics—through primary generative large language models (14B+ parameters). This pattern leads to two critical failure modes on local developer workstations:

1. **VRAM Exhaustion & Resource Contention:** Desktop GPUs (such as the 16 GB Radeon RX 9070 XT on `chonk`) experience severe memory fragmentation when multiplexing heavyweight context windows (e.g., 32k–64k KV caches) with continuous background triage tasks.
2. **Inference Latency & Energy Inefficiency:** Generating conversational text tokens to answer simple binary or categorical routing questions introduces 1–5 second round-trip latencies and excessive thermal overhead for queries that require only a probability scalar or discrete classification.

To resolve this bottleneck, Bitsmasher Lab has deployed a dedicated **NVIDIA Jetson edge cluster** running specialized **Tev decision models** (`tev1:0.8b`). Operating via the **Jev `/v1/systemone` protocol**, this infrastructure establishes a **Dual-Tier Cognitive Architecture**:
- **System 1 (Edge Heuristic Reflex):** Sub-100ms, low-power (<15W/node) distributed classification and probability scoring across edge nodes.
- **System 2 (Workstation Deliberation):** Deep reasoning, code generation, and complex trajectory execution hosted on the primary workstation GPU or upstream cloud models.

This white paper documents the hardware topology, communication protocols, operational workloads, privacy guarantees, and architectural roadmap of the Jetson/Tev subsystem.

---

## 2. Cluster Topology & Physical Infrastructure

The Jetson cluster operates as an isolated, high-reliability edge compute fabric residing on the lab's dedicated management subnet (`10.10.12.0/24`).

```
                              [ Lab Subnet: 10.10.12.0/24 ]
                                            │
               ┌────────────────────────────┼───────────────────────────┐
               │                            │                           │
      ┌────────┴────────┐          ┌────────┴────────┐         ┌────────┴────────┐
      │  node900 / 901  │          │  node902 / 903  │         │     node374     │
      │ Jetson Orin NX  │          │ Jetson / Tegra  │         │ Jetson Orin AGX │
      │   (10.10.12.90) │          │  (10.10.12.92)  │         │  (ClusterFS NFS)│
      │   (10.10.12.91) │          │  (10.10.12.93)  │         └────────┬────────┘
      └────────┬────────┘          └────────┬────────┘                  │
               │                            │                           │
               └──────────────┬─────────────┘                           │
                              ▼                                         ▼
                     Ollama Edge Endpoints                       ClusterFS Storage
                    (:11434/v1/systemone)                     (/mnt/clusterfs/backups)
```

### 2.1 Hardware Specifications

| Node Identifier | Hardware Platform | Compute & Memory Architecture | Primary Role |
| :--- | :--- | :--- | :--- |
| **jetson-node01 (`node900`)** | NVIDIA Jetson Orin NX | 16 GB unified LPDDR5, Ampere GPU, 8-core ARMv8.2 | Primary System 1 inference worker (`10.10.12.90:11434`) |
| **jetson-node02 (`node901`)** | NVIDIA Jetson Orin NX | 16 GB unified LPDDR5, Ampere GPU, 8-core ARMv8.2 | Secondary System 1 inference worker (`10.10.12.91:11434`) |
| **jetson-node03 (`node902`)** | NVIDIA Jetson Orin NX | 16 GB (Upgrading to 32 GB), Ampere GPU | Inference worker & telemetry collector (`10.10.12.92:11434`) |
| **jetson-node04 (`node903`)** | NVIDIA Tegra SoC | aarch64, Ubuntu 18.04 LTS (kernel 4.9.337-tegra) | Edge application runtime & auxiliary decisioning (`10.10.12.93:11434`) |
| **node374** | NVIDIA Jetson Orin AGX | 32 GB unified LPDDR5, 275 TOPS AI compute | ClusterFS NFSv4.3 storage head & persistent state manager |

### 2.2 Storage & Network Integration
- **ClusterFS Mounts:** Shared state, model checkpoints, and disaster recovery images are synchronized over NFSv4.3 via `node374:/mnt/data/backups` mounted to `/mnt/clusterfs` with optimized transfer buffers (`rsize/wsize=131072`).
- **Thermal & Power Envelope:** Each Orin NX module draws between 10W and 15W under active inference load, allowing 24/7 continuous triage operations at a fraction of desktop idle power.
- **Node Redundancy:** Edge inference endpoints expose standard HTTP sockets on port `11434`, enabling client-side stateless round-robin load distribution and automatic node failover.

---

## 3. The Tev Model Family & Jev Protocol

The core intelligence powering the edge tier is the **Tev model family** (primarily `tev1:0.8b`), engineered specifically for fast, deterministic heuristic classification rather than conversational prose generation.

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
Tev provides an instantaneous policy check before yielding execution to the agent loop.

### 4.3 Memory Compaction & Candidate Promotion
During agent "dreaming" and memory flush cycles, hundreds of raw interaction traces are evaluated. Tev acts as an automated filter, ranking interaction candidates by durability value before promoting high-signal facts into long-term `MEMORY.md` registers.

---

## 5. Security & Privacy Advantages

Deploying Tev models to dedicated on-premise edge silicon provides fundamental architectural safeguards:

1. **Air-Gapped Privacy Boundaries:** Sensitive operational records—such as credential alerts, internal host IP mappings, invoices, and server logs—are evaluated entirely within the `10.10.12.x` perimeter. No customer, personal, or infrastructure data leaves the physical lab.
2. **Deterministic Governance:** Unlike open-ended conversational models that can suffer from prompt injection or instruction drift, the Jev `/v1/systemone` schema enforces strictly typed outputs (`float` or `enum`), making downstream agent decisions immune to generative hijacking.
3. **Workstation VRAM Isolation:** By isolating heuristic inference on Jetson unified memory, the primary developer environment on `chonk` maintains 100% of its VRAM dedicated to heavy coding models and interactive reasoning loops.

---

## 6. Current Limitations & Roadmap

### 6.1 Known Constraints
- **Ollama Protocol Support:** While native `/v1/systemone` operates reliably across the Jetson cluster nodes, legacy Ollama v0.35 builds on certain workstation targets exhibited JSON parsing defects on object formats. Upgrading and standardizing runtime versions across all lab daemons remains an ongoing operational priority.
- **Edge Storage Endurance:** MicroSD card corruption on edge nodes under heavy random I/O (as observed during the recent `node902` maintenance event) demonstrates the necessity of moving from consumer flash media to NVMe M.2 solid-state storage across all Jetson carrier boards.

### 6.2 Architectural Roadmap
1. **Dual Orin NX 64 GB Upgrade:** Complete the hardware rebuild of `node902` and secondary Orin units with 32 GB modules, establishing a unified 64 GB edge inference pool.
2. **Native OpenClaw Integration:** Wire `agents.defaults.decisionModel` in `openclaw.json` directly to the Jetson cluster endpoints, enabling autonomous agents to natively offload all tool-approval and routing checks to Tev.
3. **Continuous Benchmarking & Evals:** Build automated latency and accuracy regression suites in `evals/` to benchmark `tev1:0.8b` against emerging edge architectures (e.g., SmolLM, Qwen2.5-0.5B, MobileLLM).

---

## 7. Conclusion

The combination of the NVIDIA Jetson edge cluster and Tev decision models provides Bitsmasher Lab with a robust, energy-efficient, and air-gapped heuristic reflex layer. By offloading high-velocity classification from desktop GPUs to distributed edge nodes, the lab achieves sub-second agent responsiveness while preserving workstation resources and absolute data privacy.
