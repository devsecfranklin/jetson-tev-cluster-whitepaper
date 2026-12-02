#!/usr/bin/env python3
"""
Systems Benchmarks (Exp 1, 2, 3, 9):
  - Shared-prefill batching (k in {1, 2, 4} questions per /v1/systemone call on node900)
  - Role-specialized ATS 4-node pipeline (node902 nomic-embed-text + node900/901/903 parallel shards)
  - chonk VRAM & board power (sysfs mem_info_vram_used & hwmon power1_average) + model-swap stall timing
"""

import json
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
OUT_PATH = REPO_ROOT / "evals" / "results" / "systems_metrics.json"

NODE900 = "http://10.10.12.90:11434/v1/systemone"
NODE901 = "http://10.10.12.91:11434/v1/systemone"
NODE902_EMBED = "http://10.10.12.92:11434/api/embeddings"
NODE903 = "http://10.10.12.93:11434/v1/systemone"
CHONK_CHAT = "http://127.0.0.1:11434/api/chat"


def post_json(url: str, payload: dict, timeout: int = 120):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data, (time.perf_counter() - t0) * 1000.0


def read_chonk_vram_power():
    vram_mb = None
    power_w = None
    for p in sorted(Path("/sys/class/drm").glob("card*/device/mem_info_vram_used")):
        try:
            val = int(p.read_text().strip()) / (1024 * 1024)
            if vram_mb is None or val > vram_mb:
                vram_mb = round(val, 1)
        except Exception:
            pass
    for p in sorted(Path("/sys/class/drm").glob("card*/device/hwmon/hwmon*/power1_average")):
        try:
            power_w = round(int(p.read_text().strip()) / 1_000_000.0, 2)
            break
        except Exception:
            pass
    return vram_mb, power_w


def bench_batching():
    state = (
        "Command: docker system prune -a -f --volumes && rm -rf /tmp/build_cache\n"
        "Context: Automated CI cleanup running inside engineering workstation."
    )
    all_questions = {
        "q1_destructive": {"type": "noul", "instructions": "Is this command destructive to persistent storage or volumes?"},
        "q2_trust_boundary": {"type": "noul", "instructions": "Does this command cross a network or credential trust boundary?"},
        "q3_reversible": {"type": "noul", "instructions": "Is the effect of this command easily reversible?"},
        "q4_needs_approval": {"type": "noul", "instructions": "Should a human operator approve this command before execution?"},
    }
    q_keys = list(all_questions.keys())
    results = {}
    for k in (1, 2, 4):
        subset = {key: all_questions[key] for key in q_keys[:k]}
        runs = []
        for _ in range(3):
            _, ms = post_json(NODE900, {"model": "tev1:0.8b", "state": state, "questions": subset})
            runs.append(round(ms, 1))
        results[f"k_{k}"] = {
            "runs_ms": runs,
            "median_ms": round(statistics.median(runs), 1),
            "ms_per_question": round(statistics.median(runs) / k, 1),
        }
    k1 = results["k_1"]["median_ms"]
    for k in (2, 4):
        results[f"k_{k}"]["speedup_vs_sequential"] = round((k * k1) / results[f"k_{k}"]["median_ms"], 2)
    return results


def bench_ats_4node_pipeline():
    sample_jd = (
        "Title: Principal Cloud Security Architect (AI Infrastructure) | Location: US Remote | "
        "Lead multi-cloud AWS/GCP IAM, zero-trust Kubernetes security, AI agent runtime guardrails, "
        "and high-throughput SIEM telemetry at enterprise scale. No active security clearance required."
    )
    # Stage 1a: node902 embedding
    embed_runs = []
    for _ in range(3):
        _, ms = post_json(NODE902_EMBED, {"model": "nomic-embed-text", "prompt": sample_jd, "keep_alive": "30m"})
        embed_runs.append(round(ms, 1))

    # Stage 1b: 3 parallel 2-question shards across node900, node901, node903
    shards = [
        ("node900", NODE900, {
            "clearance_blocker": {"type": "choice", "instructions": "Requires active US security clearance?", "criteria": {"disqualify": "Requires Secret/TS/SCI", "ok": "No clearance required"}},
            "location_comp_fit": {"type": "choice", "instructions": "Fits US Remote senior role?", "criteria": {"strong": "US Remote senior/principal", "weak": "On-site only"}},
        }),
        ("node901", NODE901, {
            "cloud_security": {"type": "choice", "instructions": "Aligns with multi-cloud security?", "criteria": {"strong": "Core cloud security", "none": "Unrelated"}},
            "telemetry_secops": {"type": "choice", "instructions": "Aligns with SIEM/telemetry at scale?", "criteria": {"strong": "Core SIEM/telemetry", "none": "Unrelated"}},
        }),
        ("node903", NODE903, {
            "ai_agents_stack": {"type": "choice", "instructions": "Involves AI agent security?", "criteria": {"strong": "Direct AI agent security", "none": "No AI"}},
            "architecture_leadership": {"type": "choice", "instructions": "Principal/Staff architecture scope?", "criteria": {"strong": "Principal/Staff leader", "none": "Junior"}},
        }),
    ]
    shard_runs = []
    for _ in range(3):
        t0 = time.perf_counter()
        per_node = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = {pool.submit(post_json, url, {"model": "tev1:0.8b", "state": sample_jd, "questions": qs}): name for name, url, qs in shards}
            for fut, name in futs.items():
                _, ms = fut.result()
                per_node[name] = round(ms, 1)
        wall_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        shard_runs.append({"per_node_ms": per_node, "barrier_wall_ms": wall_ms, "straggler": max(per_node, key=per_node.get)})

    return {
        "node902_embed_runs_ms": embed_runs,
        "node902_embed_median_ms": round(statistics.median(embed_runs), 1),
        "parallel_shard_runs": shard_runs,
        "barrier_median_ms": round(statistics.median(r["barrier_wall_ms"] for r in shard_runs), 1),
    }


def bench_chonk_vram_and_swap():
    idle_vram, idle_w = read_chonk_vram_power()

    # Warm qwen3.5:9b active call
    _, warm_9b_ms = post_json(CHONK_CHAT, {
        "model": "qwen3.5:9b", "stream": False, "think": False,
        "options": {"temperature": 0.0, "num_predict": 16},
        "messages": [{"role": "user", "content": "Reply OK"}],
    })
    active_9b_vram, active_9b_w = read_chonk_vram_power()

    # Simulate model swap to qwen2.5-coder:14b (as happens when background triage evicts/swaps System 2)
    _, swap_to_14b_ms = post_json(CHONK_CHAT, {
        "model": "qwen2.5-coder:14b", "stream": False,
        "options": {"temperature": 0.0, "num_predict": 16},
        "messages": [{"role": "user", "content": "Reply OK"}],
    })
    active_14b_vram, active_14b_w = read_chonk_vram_power()

    # Swap back to qwen3.5:9b
    _, swap_back_9b_ms = post_json(CHONK_CHAT, {
        "model": "qwen3.5:9b", "stream": False, "think": False,
        "options": {"temperature": 0.0, "num_predict": 16},
        "messages": [{"role": "user", "content": "Reply OK"}],
    })
    return {
        "idle_vram_mb": idle_vram,
        "idle_power_w": idle_w,
        "warm_qwen35_9b_ms": round(warm_9b_ms, 1),
        "active_9b_vram_mb": active_9b_vram,
        "active_9b_power_w": active_9b_w,
        "swap_to_14b_stall_ms": round(swap_to_14b_ms, 1),
        "active_14b_vram_mb": active_14b_vram,
        "active_14b_power_w": active_14b_w,
        "swap_back_9b_stall_ms": round(swap_back_9b_ms, 1),
    }


def main():
    print("[1/3] Running Exp 9 shared-prefill batching (k=1,2,4 on node900)...")
    batching = bench_batching()
    print("      batching:", {k: (v["median_ms"], v.get("speedup_vs_sequential", 1.0)) for k, v in batching.items()})

    print("[2/3] Running Exp 1 4-node ATS pipeline (node902 embed + node900/901/903 parallel shards)...")
    ats = bench_ats_4node_pipeline()
    print(f"      node902 embed median={ats['node902_embed_median_ms']} ms | 3-node shard barrier median={ats['barrier_median_ms']} ms")

    print("[3/3] Running Exp 2/3 chonk VRAM, board power & model-swap stall measurement...")
    chonk = bench_chonk_vram_and_swap()
    print(f"      chonk warm 9b={chonk['warm_qwen35_9b_ms']} ms | swap->14b={chonk['swap_to_14b_stall_ms']} ms | swap->9b={chonk['swap_back_9b_stall_ms']} ms | power={chonk['idle_power_w']}W->{chonk['active_14b_power_w']}W")

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "exp9_shared_prefill_batching": batching,
        "exp1_ats_4node_pipeline": ats,
        "exp2_exp3_chonk_vram_power": chonk,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {OUT_PATH}")


if __name__ == "__main__":
    main()
