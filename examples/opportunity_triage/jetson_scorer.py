#!/usr/bin/env python3
"""2-stage Jetson System 1 job scorer: node902 (nomic-embed-text) + parallel node900/901/903 (tev1:0.8b)."""

import json
import math
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EMBED_URL = os.environ.get("JETSON_EMBED_URL", "http://10.10.12.92:11434/api/embeddings")
SYSTEMONE_BATCHES = [
    (os.environ.get("JETSON_NODE900_URL", "http://10.10.12.90:11434/v1/systemone"), ["clearance_blocker", "location_comp_fit"]),
    (os.environ.get("JETSON_NODE901_URL", "http://10.10.12.91:11434/v1/systemone"), ["cloud_security", "telemetry_secops"]),
    (os.environ.get("JETSON_NODE903_URL", "http://10.10.12.93:11434/v1/systemone"), ["ai_agents_stack", "architecture_leadership"]),
]

DEFAULT_PROFILE_PATH = Path(__file__).resolve().parent / "candidate_profile.example.txt"


def _load_candidate_profile():
    profile_path = Path(os.environ.get("CANDIDATE_PROFILE_FILE", str(DEFAULT_PROFILE_PATH)))
    if profile_path.exists():
        return profile_path.read_text(encoding="utf-8").strip()
    return (
        "Senior Cloud Security & AI Systems Architect: 15+ years enterprise multi-cloud security "
        "(AWS, GCP, Azure, IAM, KMS, zero-trust, Kubernetes), high-throughput telemetry and SIEM/SOAR, "
        "AI/ML agentic security guardrails and runtime sandboxing. US Remote or regional hybrid; "
        "no active government security clearance."
    )


CANDIDATE_PROFILE = _load_candidate_profile()

PILLAR_CONFIG = [
    ("cloud_security", "pillar_1_core_domain", 25.0),
    ("telemetry_secops", "pillar_2_scale_telemetry", 20.0),
    ("ai_agents_stack", "pillar_3_ai_agents", 25.0),
    ("architecture_leadership", "pillar_4_architecture_leadership", 15.0),
    ("location_comp_fit", "pillar_5_constraints", 15.0),
]
LEVEL_VALUES = {"strong": 1.0, "moderate": 0.6, "weak": 0.2, "none": 0.0}

TEV1_QUESTIONS = {
    "clearance_blocker": {
        "type": "choice",
        "instructions": "Does this role require an active US government security clearance (Secret, Top Secret, TS/SCI)?",
        "criteria": {
            "disqualify": "Explicitly requires active Secret, Top Secret, or TS/SCI clearance",
            "ok": "Does not require an active government security clearance",
        },
    },
    "cloud_security": {
        "type": "choice",
        "instructions": "How strongly does this role align with enterprise multi-cloud security (AWS/GCP/Azure, IAM, zero-trust, KMS, infrastructure security)?",
        "criteria": {
            "strong": "Core focus on cloud or infrastructure security architecture",
            "moderate": "Significant cloud or security engineering overlap",
            "weak": "Minor mention of cloud or security",
            "none": "Unrelated to cloud or infrastructure security",
        },
    },
    "telemetry_secops": {
        "type": "choice",
        "instructions": "How strongly does this role align with high-scale telemetry, SIEM/SOAR, incident response, detection engineering, or SecOps?",
        "criteria": {
            "strong": "Core focus on detection, incident response, telemetry, or SecOps at scale",
            "moderate": "Includes operational security, monitoring, or response components",
            "weak": "Tangential mention of logging or operations",
            "none": "Unrelated to SecOps, telemetry, or incident response",
        },
    },
    "ai_agents_stack": {
        "type": "choice",
        "instructions": "How strongly does this role involve AI/ML systems, LLM/agent security, guardrails, or modern AI infrastructure?",
        "criteria": {
            "strong": "Directly focused on AI/LLM infrastructure, AI security, or agentic systems",
            "moderate": "Works alongside AI/ML workloads or AI-enabled security tooling",
            "weak": "Mentions AI only peripherally",
            "none": "No AI/ML component",
        },
    },
    "architecture_leadership": {
        "type": "choice",
        "instructions": "How well does this role fit a Principal/Staff/Architect/Manager level leader with C-suite advisory and engineering delivery experience?",
        "criteria": {
            "strong": "Principal, Staff, Architect, or Manager role requiring technical leadership",
            "moderate": "Senior IC role with cross-team architecture scope",
            "weak": "Mid-level IC role",
            "none": "Entry-level or junior role",
        },
    },
    "location_comp_fit": {
        "type": "choice",
        "instructions": "Does the location (US Remote or regional hybrid) and seniority fit the candidate's target constraints?",
        "criteria": {
            "strong": "Explicitly US Remote or target regional hub with senior/principal compensation",
            "moderate": "Hybrid/multi-hub US with possible remote flexibility",
            "weak": "Strict on-site outside target region",
            "none": "Non-US on-site only",
        },
    },
}

_PROFILE_EMB_CACHE = None


def _post_json(url, payload, timeout=120):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data, (time.perf_counter() - t0) * 1000.0


def _cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _get_profile_embedding():
    global _PROFILE_EMB_CACHE
    if _PROFILE_EMB_CACHE is None:
        resp, _ = _post_json(EMBED_URL, {"model": "nomic-embed-text", "prompt": CANDIDATE_PROFILE, "keep_alive": "30m"})
        _PROFILE_EMB_CACHE = resp["embedding"]
    return _PROFILE_EMB_CACHE


def evaluate_job_jetson(job_description):
    """Score a job description using node902 embeddings + parallel node900/901/903 tev1:0.8b."""
    t_start = time.perf_counter()
    prof_emb = _get_profile_embedding()
    emb_resp, emb_ms = _post_json(
        EMBED_URL,
        {"model": "nomic-embed-text", "prompt": job_description[:1200], "keep_alive": "30m"},
    )
    sim = _cosine(prof_emb, emb_resp["embedding"])

    state_text = job_description[:750]
    answers = {}
    node_latencies = {}

    def _run_batch(item):
        url, keys = item
        sub_q = {k: TEV1_QUESTIONS[k] for k in keys}
        resp, ms = _post_json(
            url,
            {"model": "tev1:0.8b", "state": state_text, "questions": sub_q, "keep_alive": "30m"},
            timeout=240,
        )
        return url, resp.get("answers", {}), ms

    with ThreadPoolExecutor(max_workers=3) as pool:
        for url, sub_ans, ms in pool.map(_run_batch, SYSTEMONE_BATCHES):
            answers.update(sub_ans)
            node_latencies[url.split("//")[1].split(":")[0]] = round(ms, 1)

    result = {}
    total_score = 0.0
    strengths = []
    gaps = []

    for q_key, out_key, max_pts in PILLAR_CONFIG:
        ans = answers.get(q_key, {})
        probs = ans.get("probabilities", {})
        ratio = sum(LEVEL_VALUES[k] * probs.get(k, 0.0) for k in LEVEL_VALUES)
        pts = round(ratio * max_pts, 1)
        total_score += pts
        choice = ans.get("choice", "unknown")
        conf = round(ans.get("confidence", 0.0), 3)
        result[out_key] = {
            "score": pts,
            "reason": f"tev1:0.8b choice={choice} (conf={conf}, ratio={ratio:.2f})",
        }
        if ratio >= 0.75:
            strengths.append(f"{out_key}: strong alignment ({pts}/{int(max_pts)})")
        elif ratio < 0.5:
            gaps.append(f"{out_key}: lower alignment ({pts}/{int(max_pts)}, choice={choice})")

    clearance_choice = answers.get("clearance_blocker", {}).get("choice", "ok")
    total_rounded = round(total_score)

    if clearance_choice == "disqualify":
        rec = "DISQUALIFY"
        gaps.insert(0, "Mandatory active DoD/government security clearance detected")
    elif total_rounded >= 80:
        rec = "APPLY"
    elif total_rounded >= 65:
        rec = "TAILOR"
    else:
        rec = "DEFER"

    wall_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
    result["total_score"] = total_rounded
    result["recommendation"] = rec
    result["strengths"] = strengths or ["Moderate baseline alignment across pillars"]
    result["gaps"] = gaps or ["No major gaps detected"]
    result["summary"] = (
        f"Jetson System 1 evaluation scored {total_rounded}% ({rec}) in {wall_ms/1000:.1f}s "
        f"(node902 cosine={sim:.4f}, clearance={clearance_choice})."
    )
    result["jetson_telemetry"] = {
        "embed_similarity": round(sim, 4),
        "embed_ms": round(emb_ms, 1),
        "tev1_node_ms": node_latencies,
        "wall_ms": wall_ms,
        "output_tokens": 0,
    }
    return result
