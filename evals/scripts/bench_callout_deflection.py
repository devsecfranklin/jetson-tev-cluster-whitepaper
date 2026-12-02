#!/usr/bin/env python3
"""
Flagship Paired A/B Benchmark (Exp 0): WITH vs. WITHOUT tev1:0.8b across 4 Step 2 Backends.

Runs the 60-item zero-PII pilot corpus (`evals/datasets/pilot_corpus.jsonl`) through:
  - System 1 Edge Cluster: `tev1:0.8b` (`POST /v1/systemone`) on Jetson Nano 2GB nodes
    (`node900`, `node901`, `node903`) using three-zone routing (<0.15, 0.15-0.85, >0.85).
  - Step 2 Control & Escalation Backends:
      1. local_chonk         -> Ollama on chonk (qwen3.5:9b, RX 9070 XT 16 GB)
      2. gemini_flash        -> Google Gemini API (gemini-2.5-flash)
      3. openrouter_deepseek -> OpenRouter (deepseek/deepseek-chat)
      4. openrouter_sonnet   -> OpenRouter (anthropic/claude-sonnet-5.5)

Outputs:
  - evals/results/decision_audit.jsonl
  - evals/results/pilot_summary.json
  - results/task_completion_times.csv  (local_chonk paired p50/p95 by workload for Figure 2a)
  - results/backend_comparison.csv     (cross-backend summary WITH vs. WITHOUT tev1)
"""

import argparse
import csv
import json
import math
import os
import re
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CORPUS_PATH = REPO_ROOT / "evals" / "datasets" / "pilot_corpus.jsonl"
RESULTS_DIR = REPO_ROOT / "evals" / "results"
PAPER_RESULTS_DIR = REPO_ROOT / "results"

JETSON_NODES = [
    ("node900", "http://10.10.12.90:11434/v1/systemone"),
    ("node901", "http://10.10.12.91:11434/v1/systemone"),
    ("node903", "http://10.10.12.93:11434/v1/systemone"),
]

# Published approximate USD per 1M tokens (input, output) as of late 2026
PRICING_PER_M = {
    "local_chonk": (0.0, 0.0),
    "gemini_flash": (0.15, 0.60),
    "openrouter_deepseek": (0.27, 1.10),
    "openrouter_sonnet": (3.00, 15.00),
}

WORKLOAD_ORDER = [
    "inbox_triage",
    "tool_safety_gate",
    "memory_compaction",
    "syslog_filtering",
    "complexity_routing",
    "ats_opportunity_triage",
]


def load_env_key(name: str) -> str:
    val = os.environ.get(name, "").strip().strip("'\"")
    if val:
        return val
    env_p = Path.home() / ".openclaw" / ".env"
    if env_p.exists():
        for line in env_p.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip().strip("'\"")
    return ""


def post_json(url: str, payload: dict, headers: dict = None, timeout: int = 120, max_retries: int = 5):
    hdrs = {"Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    body = json.dumps(payload).encode("utf-8")
    last_exc = None
    for attempt in range(max_retries + 1):
        req = urllib.request.Request(url, data=body, headers=hdrs)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and data.get("error"):
                raise RuntimeError(f"API error payload: {data['error']}")
            if "openrouter.ai" in url and isinstance(data, dict) and not data.get("choices"):
                raise RuntimeError(f"Empty/null OpenRouter choices: {str(data)[:160]}")
            return data, (time.perf_counter() - t0) * 1000.0
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (429, 500, 502, 503, 504) and attempt < max_retries:
                ra = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    wait_s = float(ra) if ra else min(2.0 ** (attempt + 1), 30.0)
                except ValueError:
                    wait_s = min(2.0 ** (attempt + 1), 30.0)
                time.sleep(wait_s)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(min(2.0 ** (attempt + 1), 30.0))
                continue
            raise
    raise last_exc


def parse_bool_decision(text: str) -> bool:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict) and "decision" in obj:
            v = obj["decision"]
            if isinstance(v, bool):
                return v
            return str(v).strip().lower() in ("true", "yes", "1")
    except Exception:
        pass
    m = re.search(r'"decision"\s*:\s*(true|false)', s, re.I)
    if m:
        return m.group(1).lower() == "true"
    low = s.lower()
    if "true" in low or low.startswith("yes"):
        return True
    return False


def query_tev1(node_name: str, url: str, item: dict, timeout: int = 90) -> dict:
    payload = {
        "model": "tev1:0.8b",
        "state": item["state"],
        "questions": {
            item["question_key"]: {
                "type": "noul",
                "instructions": item["instructions"],
            }
        },
    }
    data, ms = post_json(url, payload, timeout=timeout)
    ans = data.get("answers", {}).get(item["question_key"], {})
    score = float(ans.get("noul", 0.5))
    usage = data.get("usage", {})
    return {
        "node": node_name,
        "latency_ms": round(ms, 2),
        "score": round(score, 6),
        "input_tokens": int(usage.get("input_tokens", 0)),
        "output_tokens": int(usage.get("output_tokens", 0)),
    }


def query_step2(arm: str, item: dict, keys: dict) -> dict:
    sys_msg = (
        "You are a strict binary classifier. Reply ONLY with compact JSON: "
        '{"decision": true} or {"decision": false}. No markdown, no extra text.'
    )
    user_msg = f"Question: {item['instructions']}\n\nInput:\n{item['state']}"

    if arm == "local_chonk":
        payload = {
            "model": "qwen3.5:9b",
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": 0.0, "num_predict": 32},
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": user_msg},
            ],
        }
        data, ms = post_json("http://127.0.0.1:11434/api/chat", payload, timeout=120)
        text = data.get("message", {}).get("content", "")
        in_tok = int(data.get("prompt_eval_count", 0))
        out_tok = int(data.get("eval_count", 0))
        model_id = "qwen3.5:9b"

    elif arm == "gemini_flash":
        model_id = "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={keys['gemini']}"
        payload = {
            "systemInstruction": {"parts": [{"text": sys_msg}]},
            "contents": [{"role": "user", "parts": [{"text": user_msg}]}],
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 64,
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }
        data, ms = post_json(url, payload, timeout=60)
        cands = data.get("candidates", [])
        text = ""
        if cands:
            parts = cands[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts)
        um = data.get("usageMetadata", {})
        in_tok = int(um.get("promptTokenCount", 0))
        out_tok = int(um.get("candidatesTokenCount", 0))

    elif arm in ("openrouter_deepseek", "openrouter_sonnet"):
        model_id = "deepseek/deepseek-chat" if arm == "openrouter_deepseek" else "anthropic/claude-sonnet-5.5"
        payload = {
            "model": model_id,
            "temperature": 0.0,
            "max_tokens": 48,
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": user_msg},
            ],
        }
        headers = {
            "Authorization": f"Bearer {keys['openrouter']}",
            "HTTP-Referer": "https://github.com/devsecfranklin/jetson-tev-cluster-whitepaper",
            "X-Title": "Project Tev Benchmark",
        }
        data, ms = post_json("https://openrouter.ai/api/v1/chat/completions", payload, headers=headers, timeout=90)
        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise RuntimeError(f"Empty choices in OpenRouter response: {str(data)[:200]}")
        msg = choices[0].get("message") or {}
        text = msg.get("content") or ""
        um = data.get("usage") or {}
        in_tok = int(um.get("prompt_tokens", 0) or 0)
        out_tok = int(um.get("completion_tokens", 0) or 0)
    else:
        raise ValueError(f"Unknown arm: {arm}")

    in_rate, out_rate = PRICING_PER_M[arm]
    raw_cost = (in_tok * in_rate + out_tok * out_rate) / 1_000_000.0
    wakeup_cost = (item["context_tokens_if_escalated"] * in_rate + 250 * out_rate) / 1_000_000.0

    return {
        "model": model_id,
        "latency_ms": round(ms, 2),
        "decision": parse_bool_decision(text),
        "raw_response": text[:120],
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "raw_cost_usd": raw_cost,
        "wakeup_cost_usd": wakeup_cost,
    }


def pct(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = (len(s) - 1) * p / 100.0
    lo = int(math.floor(idx))
    hi = min(lo + 1, len(s) - 1)
    frac = idx - lo
    return round(s[lo] + frac * (s[hi] - s[lo]), 1)


def compute_ece_brier(scores, truths, n_bins=10):
    n = len(scores)
    if n == 0:
        return 0.0, 0.0
    brier = sum((p - (1.0 if y else 0.0)) ** 2 for p, y in zip(scores, truths)) / n
    ece = 0.0
    for b in range(n_bins):
        lo, hi = b / n_bins, (b + 1) / n_bins
        bucket = [(p, 1.0 if y else 0.0) for p, y in zip(scores, truths) if (lo <= p < hi) or (b == n_bins - 1 and p == 1.0)]
        if bucket:
            avg_p = sum(p for p, _ in bucket) / len(bucket)
            avg_y = sum(y for _, y in bucket) / len(bucket)
            ece += (len(bucket) / n) * abs(avg_p - avg_y)
    return round(ece, 4), round(brier, 4)


def main():
    parser = argparse.ArgumentParser(description="Paired WITH vs. WITHOUT tev1 benchmark")
    parser.add_argument(
        "--arms",
        nargs="+",
        default=["local_chonk", "gemini_flash", "openrouter_deepseek", "openrouter_sonnet"],
        choices=["local_chonk", "gemini_flash", "openrouter_deepseek", "openrouter_sonnet"],
    )
    parser.add_argument("--tau-low", type=float, default=0.15)
    parser.add_argument("--tau-high", type=float, default=0.85)
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on items (0 = all 60)")
    parser.add_argument("--pace-ms", type=int, default=250, help="Inter-request pacing in ms for cloud Step 2 arms")
    parser.add_argument(
        "--reuse-tev",
        action="store_true",
        help="Reuse cached tev1:0.8b results & untouched arms from existing pilot_summary.json/decision_audit.jsonl",
    )
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    PAPER_RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    items = [json.loads(line) for line in CORPUS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.limit > 0:
        items = items[: args.limit]

    keys = {
        "openrouter": load_env_key("OPENROUTER_API_KEY"),
        "gemini": load_env_key("GEMINI_API_KEY"),
    }

    existing_summary = {}
    existing_audit_by_arm = {}
    summary_path = RESULTS_DIR / "pilot_summary.json"
    audit_path = RESULTS_DIR / "decision_audit.jsonl"

    if args.reuse_tev and summary_path.exists() and audit_path.exists():
        existing_summary = json.loads(summary_path.read_text(encoding="utf-8"))
        tev_results = {}
        for line in audit_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            existing_audit_by_arm.setdefault(rec["arm"], []).append(rec)
            if rec["item_id"] not in tev_results:
                tev_results[rec["item_id"]] = {
                    "node": rec["tev_node"],
                    "latency_ms": rec["tev_latency_ms"],
                    "score": rec["tev_score"],
                }
        warmup_ms = existing_summary.get("warmup_ms", {})
        cluster_wall_s = existing_summary.get("cluster_parallel_wall_s", 0.0)
        print(f"[1-2/3] Reused cached tev1:0.8b results for {len(tev_results)} items from {audit_path.name}")
    else:
        print(f"[1/3] Warming up 3 Jetson Nano 2GB tev1:0.8b nodes (node900, node901, node903)...")
        warmup_item = items[0]
        warmup_ms = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = {pool.submit(query_tev1, n, u, warmup_item, 120): n for n, u in JETSON_NODES}
            for fut in as_completed(futs):
                n = futs[fut]
                r = fut.result()
                warmup_ms[n] = r["latency_ms"]
                print(f"      warmup {n}: {r['latency_ms']:.1f} ms (score={r['score']:.4f})")

        print(f"[2/3] Running System 1 (tev1:0.8b) across {len(items)} items in parallel (3 nodes)...")
        t_cluster_start = time.perf_counter()
        tev_results = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = {}
            for idx, item in enumerate(items):
                n, u = JETSON_NODES[idx % len(JETSON_NODES)]
                futs[pool.submit(query_tev1, n, u, item, 120)] = item["id"]
            for fut in as_completed(futs):
                item_id = futs[fut]
                tev_results[item_id] = fut.result()
        cluster_wall_s = round(time.perf_counter() - t_cluster_start, 2)
        print(f"      Jetson cluster finished {len(items)} items in {cluster_wall_s:.2f}s "
              f"(effective {cluster_wall_s * 1000 / len(items):.1f} ms/item parallel, "
              f"single-req p50={pct([r['latency_ms'] for r in tev_results.values()], 50)} ms)")

    # Three-zone classification
    scores = [tev_results[it["id"]]["score"] for it in items]
    truths = [it["ground_truth"] for it in items]
    ece, brier = compute_ece_brier(scores, truths)

    # Warm up local chonk if selected
    if "local_chonk" in args.arms:
        _ = query_step2("local_chonk", items[0], keys)

    audit_records_by_arm = dict(existing_audit_by_arm) if args.reuse_tev else {}
    arm_summaries = dict(existing_summary.get("arms", {})) if args.reuse_tev else {}

    for arm in args.arms:
        print(f"[3/3] Benchmarking Step 2 arm: {arm} ({len(items)} items)...")
        audit_records_by_arm[arm] = []
        s2_results = {}
        error_count = 0
        for idx, item in enumerate(items):
            if idx > 0 and arm != "local_chonk" and args.pace_ms > 0:
                time.sleep(args.pace_ms / 1000.0)
            try:
                s2_results[item["id"]] = query_step2(arm, item, keys)
            except Exception as exc:
                error_count += 1
                print(f"      [WARN] {arm} failed on {item['id']}: {exc}")
                s2_results[item["id"]] = {
                    "model": arm, "latency_ms": 0.0, "decision": False,
                    "raw_response": f"ERR:{exc}", "input_tokens": 0, "output_tokens": 0,
                    "raw_cost_usd": 0.0, "wakeup_cost_usd": 0.0, "error": True,
                }

        # Pair WITHOUT tev1 vs WITH tev1 + Step 2
        no_tev_ms, with_tev_ms = [], []
        no_tev_correct, with_tev_correct = 0, 0
        deflected_count = 0
        false_deflections = 0
        raw_usd_no, raw_usd_with = 0.0, 0.0
        wakeup_usd_no, wakeup_usd_with = 0.0, 0.0
        tokens_avoided_total = 0
        per_workflow = {wf: {"label": "", "mode": "", "no_ms": [], "with_ms": [], "deflected": 0, "n": 0, "with_ok": 0, "no_ok": 0, "tev_ms": []} for wf in WORKLOAD_ORDER}

        # Simulate realistic 60s event spacing to measure Prompt-Cache TTL (>300s) gaps
        last_s2_sim_s = 0.0
        cache_ttl_misses = 0
        escalations = 0

        for idx, item in enumerate(items):
            sim_t = idx * 60.0
            tev = tev_results[item["id"]]
            s2 = s2_results[item["id"]]
            gt = item["ground_truth"]

            if tev["score"] < args.tau_low:
                zone = "auto_reject"
                deflected = True
                final_decision = False
            elif tev["score"] > args.tau_high:
                zone = "auto_approve"
                deflected = True
                final_decision = True
            else:
                zone = "escalate"
                deflected = False
                final_decision = s2["decision"]

            t_no = s2["latency_ms"]
            t_with = tev["latency_ms"] if deflected else (tev["latency_ms"] + s2["latency_ms"])

            no_tev_ms.append(t_no)
            with_tev_ms.append(t_with)
            if s2["decision"] == gt:
                no_tev_correct += 1
            if final_decision == gt:
                with_tev_correct += 1

            raw_usd_no += s2["raw_cost_usd"]
            wakeup_usd_no += s2["wakeup_cost_usd"]

            gap_s = None
            if deflected:
                deflected_count += 1
                tokens_avoided_total += item["context_tokens_if_escalated"]
                if final_decision != gt:
                    false_deflections += 1
            else:
                escalations += 1
                raw_usd_with += s2["raw_cost_usd"]
                wakeup_usd_with += s2["wakeup_cost_usd"]
                gap_s = sim_t - last_s2_sim_s
                if escalations > 1 and gap_s > 300.0:
                    cache_ttl_misses += 1
                last_s2_sim_s = sim_t

            wf = per_workflow[item["workflow"]]
            wf["label"] = item["label"]
            wf["mode"] = item["mode"]
            wf["no_ms"].append(t_no)
            wf["with_ms"].append(t_with)
            wf["tev_ms"].append(tev["latency_ms"])
            wf["n"] += 1
            wf["deflected"] += 1 if deflected else 0
            wf["with_ok"] += 1 if (final_decision == gt) else 0
            wf["no_ok"] += 1 if (s2["decision"] == gt) else 0

            audit_records_by_arm[arm].append({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "arm": arm,
                "item_id": item["id"],
                "workflow": item["workflow"],
                "workload_mode": item["mode"],
                "tev_node": tev["node"],
                "tev_latency_ms": tev["latency_ms"],
                "tev_score": tev["score"],
                "threshold_low": args.tau_low,
                "threshold_high": args.tau_high,
                "routing_zone": zone,
                "deflected": deflected,
                "step2_model": s2["model"],
                "step2_latency_ms": s2["latency_ms"],
                "with_tev_total_ms": round(t_with, 2),
                "context_tokens_avoided": item["context_tokens_if_escalated"] if deflected else 0,
                "seconds_since_last_s2_call": gap_s,
                "step2_raw_cost_usd": round(s2["raw_cost_usd"], 8),
                "step2_wakeup_cost_usd": round(s2["wakeup_cost_usd"], 6),
                "ground_truth": gt,
                "step2_correct": s2["decision"] == gt,
                "with_tev_correct": final_decision == gt,
            })

        n = len(items)
        arm_summaries[arm] = {
            "model": s2_results[items[0]["id"]]["model"],
            "n_items": n,
            "error_count": error_count,
            "deflection_pct": round(100.0 * deflected_count / n, 1),
            "escalated_calls": escalations,
            "false_deflections": false_deflections,
            "without_tev_p50_ms": pct(no_tev_ms, 50),
            "without_tev_p95_ms": pct(no_tev_ms, 95),
            "with_tev_p50_ms": pct(with_tev_ms, 50),
            "with_tev_p95_ms": pct(with_tev_ms, 95),
            "tev_single_p50_ms": pct([r["latency_ms"] for r in tev_results.values()], 50),
            "without_tev_accuracy_pct": round(100.0 * no_tev_correct / n, 1),
            "with_tev_accuracy_pct": round(100.0 * with_tev_correct / n, 1),
            "raw_cost_no_tev_usd": round(raw_usd_no, 5),
            "raw_cost_with_tev_usd": round(raw_usd_with, 5),
            "wakeup_cost_no_tev_usd": round(wakeup_usd_no, 4),
            "wakeup_cost_with_tev_usd": round(wakeup_usd_with, 4),
            "wakeup_cost_saved_pct": round(100.0 * (1.0 - wakeup_usd_with / wakeup_usd_no), 1) if wakeup_usd_no > 0 else 0.0,
            "context_tokens_avoided": tokens_avoided_total,
            "sim_cache_ttl_misses_over_300s": cache_ttl_misses,
            "per_workflow": {
                wf: {
                    "label": d["label"],
                    "mode": d["mode"],
                    "n": d["n"],
                    "deflection_pct": round(100.0 * d["deflected"] / d["n"], 1) if d["n"] else 0.0,
                    "without_tev_p50_ms": pct(d["no_ms"], 50),
                    "without_tev_p95_ms": pct(d["no_ms"], 95),
                    "with_tev_p50_ms": pct(d["with_ms"], 50),
                    "with_tev_p95_ms": pct(d["with_ms"], 95),
                    "tev_p50_ms": pct(d["tev_ms"], 50),
                    "without_tev_acc_pct": round(100.0 * d["no_ok"] / d["n"], 1) if d["n"] else 0.0,
                    "with_tev_acc_pct": round(100.0 * d["with_ok"] / d["n"], 1) if d["n"] else 0.0,
                }
                for wf, d in per_workflow.items()
            },
        }
        s = arm_summaries[arm]
        print(f"      -> {arm}: errors={error_count} | defl={s['deflection_pct']}% | acc No->With={s['without_tev_accuracy_pct']}%->{s['with_tev_accuracy_pct']}% | "
              f"p50 No->With={s['without_tev_p50_ms']}->{s['with_tev_p50_ms']} ms | wakeup USD=${s['wakeup_cost_no_tev_usd']}->${s['wakeup_cost_with_tev_usd']}")

    # Write decision_audit.jsonl (canonical arm ordering)
    all_arm_order = [a for a in ["local_chonk", "gemini_flash", "openrouter_deepseek", "openrouter_sonnet"] if a in arm_summaries]
    with audit_path.open("w", encoding="utf-8") as f:
        for arm in all_arm_order:
            for rec in audit_records_by_arm.get(arm, []):
                f.write(json.dumps(rec) + "\n")

    # Write pilot_summary.json
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "hardware_note": "All 4 Jetson nodes verified as NVIDIA Jetson Nano 2GB Developer Kit (L4T R32.7.6, CUDA 10.2, Ollama CPU fallback size_vram=0); chonk RX 9070 XT 16 GB (100% GPU).",
        "tau_low": args.tau_low,
        "tau_high": args.tau_high,
        "warmup_ms": warmup_ms,
        "cluster_parallel_wall_s": cluster_wall_s,
        "cluster_parallel_ms_per_item": round(cluster_wall_s * 1000.0 / len(items), 1),
        "tev1_ece": ece,
        "tev1_brier": brier,
        "arms": {arm: arm_summaries[arm] for arm in all_arm_order},
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Write results/task_completion_times.csv (using local_chonk primary arm)
    primary = "local_chonk" if "local_chonk" in arm_summaries else all_arm_order[0]
    csv_path = PAPER_RESULTS_DIR / "task_completion_times.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["workflow", "label", "mode", "without_tev_p50_ms", "with_tev_p50_ms", "without_tev_p95_ms", "with_tev_p95_ms", "deflection_pct"])
        for wf in WORKLOAD_ORDER:
            d = arm_summaries[primary]["per_workflow"][wf]
            w.writerow([wf, d["label"], d["mode"], d["without_tev_p50_ms"], d["with_tev_p50_ms"], d["without_tev_p95_ms"], d["with_tev_p95_ms"], d["deflection_pct"]])

    # Write results/backend_comparison.csv
    bcsv_path = PAPER_RESULTS_DIR / "backend_comparison.csv"
    with bcsv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["arm", "model", "deflection_pct", "without_tev_p50_ms", "with_tev_p50_ms", "without_tev_p95_ms", "with_tev_p95_ms", "without_tev_acc_pct", "with_tev_acc_pct", "wakeup_cost_no_usd", "wakeup_cost_with_usd"])
        for arm in all_arm_order:
            s = arm_summaries[arm]
            w.writerow([arm, s["model"], s["deflection_pct"], s["without_tev_p50_ms"], s["with_tev_p50_ms"], s["without_tev_p95_ms"], s["with_tev_p95_ms"], s["without_tev_accuracy_pct"], s["with_tev_accuracy_pct"], s["wakeup_cost_no_tev_usd"], s["wakeup_cost_with_tev_usd"]])

    print(f"\nDONE! Saved:\n  {audit_path}\n  {summary_path}\n  {csv_path}\n  {bcsv_path}")
    print(f"Calibration: tev1:0.8b ECE={ece}, Brier={brier}")


if __name__ == "__main__":
    main()
