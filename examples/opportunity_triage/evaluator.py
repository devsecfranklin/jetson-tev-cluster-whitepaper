#!/usr/bin/env python3
"""
OpenRouter-Powered Quantitative Evaluator & Application Tailoring Engine (Reference Implementation)
Uses the standard OpenAI Python SDK pointing to OpenRouter (base_url='https://openrouter.ai/api/v1')
to perform strict, anti-hallucinatory 5-pillar evaluations and tailored application drafting.
"""

import os
import sys
import json
import re
import argparse
from datetime import datetime
from openai import OpenAI

WORK_ROOT = os.path.abspath(os.path.dirname(__file__))
APPLICATIONS_DIR = os.environ.get("APPLICATIONS_DIR", os.path.join(WORK_ROOT, "applications"))
RESUME_DIR = os.environ.get("GROUND_TRUTH_DIR", os.path.join(WORK_ROOT, "ground_truth"))
ENV_PATH = os.path.expanduser("~/.openclaw/.env")

DEFAULT_SCORING_MODEL = "deepseek/deepseek-chat"
DEFAULT_TAILORING_MODEL = "anthropic/claude-sonnet-5.5"

def get_openrouter_key():
    key = os.environ.get("OPENROUTER_API_KEY")
    if key:
        return key.strip().strip("'\"")
    
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r") as f:
            for line in f:
                if line.startswith("OPENROUTER_API_KEY="):
                    return line.strip().split("=", 1)[1].strip("'\"")
    return None

def get_client():
    key = get_openrouter_key()
    if not key:
        print("Error: OPENROUTER_API_KEY not found in environment or ~/.openclaw/.env", file=sys.stderr)
        sys.exit(1)
    
    return OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=key,
    )

def load_ground_truth():
    sections = ["experience.tex", "skills/skills.tex", "education.tex", "activities.tex"]
    gt_parts = []
    for s in sections:
        p = os.path.join(RESUME_DIR, "sections", s)
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                gt_parts.append(f"--- SECTION: {s} ---\n" + f.read())
    return "\n\n".join(gt_parts)

SCORING_SYSTEM_PROMPT = """You are a strict, quantitative Career Operations Evaluation Agent.
Your mission is to evaluate target job descriptions against the candidate's verified master resume ground truth.

STRICT INVARIANTS:
1. Ground Truth Truthfulness: Never assume or invent skills, tools, or roles not present in the provided ground truth.
2. Pillar Rubric (Weights sum to 100%):
   - Pillar 1: Core Domain & Cloud Security (25%, min threshold 15%) [AWS, Azure, GCP, OCI, IAM, zero-trust, Linux kernel, Kubernetes security]
   - Pillar 2: Scale, Telemetry & SecOps (20%, min threshold 12%) [High-throughput security telemetry, SIEM/SOAR, high availability 99.99%+, detection-as-code, SRE on-call]
   - Pillar 3: AI/ML, Agents & Modern Stack (25%, min threshold 14%) [AI security guardrails, MCP server authorization, agent runtime isolation, edge/cloud inference]
   - Pillar 4: Architecture, Leadership & FDE (15%, min threshold 10%) [Forward Deployed Engineering, executive advisory, technical instruction, mentorship]
   - Pillar 5: Constraints & Compliance Fit (15%, min threshold 10%) [US Remote or regional hybrid, target compensation floor, clearance compatibility]

3. Output format must be strictly valid JSON matching this schema:
{
  "pillar_1_core_domain": {"score": 0-25, "reason": "brief rationale"},
  "pillar_2_scale_telemetry": {"score": 0-20, "reason": "brief rationale"},
  "pillar_3_ai_agents": {"score": 0-25, "reason": "brief rationale"},
  "pillar_4_architecture_leadership": {"score": 0-15, "reason": "brief rationale"},
  "pillar_5_constraints": {"score": 0-15, "reason": "brief rationale"},
  "total_score": 0-100,
  "recommendation": "APPLY" | "TAILOR" | "DEFER" | "DISQUALIFY",
  "strengths": ["bullet 1", "bullet 2", "bullet 3"],
  "gaps": ["bullet 1", "bullet 2"],
  "summary": "2-3 sentence executive synthesis"
}
"""

def evaluate_job(job_description, model=DEFAULT_SCORING_MODEL):
    client = get_client()
    ground_truth = load_ground_truth()

    user_prompt = f"TARGET JOB DESCRIPTION:\n{job_description[:4500]}\n\nCANDIDATE GROUND TRUTH:\n{ground_truth}"

    print(f"[*] Calling OpenRouter ({model}) for quantitative 5-pillar evaluation...")
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SCORING_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.1,
        max_tokens=650,
        response_format={"type": "json_object"} if "gemini" not in model else None
    )

    content = response.choices[0].message.content.strip()
    # Clean json markdown if wrapped in ```json
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\n", "", content)
        content = re.sub(r"\n```$", "", content)
    
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        print(f"Warning: Failed to parse JSON response: {e}\nRaw content:\n{content}", file=sys.stderr)
        return None

def tailor_materials(job_description, job_title, company_name, model=DEFAULT_TAILORING_MODEL):
    client = get_client()
    ground_truth = load_ground_truth()

    system_prompt = f"""You are an executive career tailoring author.
You draft tailored 1-page resumes and 1-page cover letters strictly grounded in the candidate's verified background.

STRICT INVARIANTS:
1. Anti-Hallucination: Ground every achievement in the provided ground truth. Never introduce tools, metrics, or employers not present in ground truth.
2. Page Budget Enforcement:
   - Cover Letter word budget: Strictly 400 - 450 words.
   - Resume summary & bullets word budget: Strictly 600 - 680 words.
3. Tone: High-impact technical leadership, executive presence, systems reliability, and security rigor.
4. Output format: Output ONLY the deliverables. Do NOT output any thought process, planning commentary, or conversational preamble. Start directly with:

=== COVER LETTER ===
[Complete cover letter text, 400-450 words, addressed to {company_name} hiring team]

=== TAILORED RESUME SUMMARY & EXPERIENCE ===
[Executive Summary, Core Competencies, and tailored bullet points matching ground truth to {job_title}]
"""

    user_prompt = f"TARGET ROLE: {job_title} at {company_name}\n\nJOB DESCRIPTION:\n{job_description[:4000]}\n\nGROUND TRUTH:\n{ground_truth}"

    print(f"[*] Calling OpenRouter ({model}) for tailored application drafting...")
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.2,
            max_tokens=3500,
            extra_body={"reasoning": {"effort": "minimal"}}
        )
        msg = response.choices[0].message
        content = msg.content or ""
        if content:
            return content.strip()
    except Exception as e:
        print(f"Warning: Primary tailoring model {model} failed: {e}. Falling back to {DEFAULT_SCORING_MODEL}...", file=sys.stderr)

    fallback_response = client.chat.completions.create(
        model=DEFAULT_SCORING_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.2,
        max_tokens=3500
    )
    fallback_msg = fallback_response.choices[0].message
    content = fallback_msg.content or getattr(fallback_msg, "reasoning", "") or ""
    return content.strip()

def evaluate_job_folder(job_dir, model=DEFAULT_SCORING_MODEL, tailor=False, tailor_model=DEFAULT_TAILORING_MODEL, jetson=False):
    notes_path = os.path.join(job_dir, "notes.txt")
    if not os.path.exists(notes_path):
        print(f"Error: {notes_path} not found.", file=sys.stderr)
        return False

    with open(notes_path, "r", encoding="utf-8") as f:
        jd_text = f.read()

    # Extract company and title
    comp_match = re.search(r"^Company:\s*(.+)$", jd_text, re.MULTILINE)
    title_match = re.search(r"^Role:\s*(.+)$", jd_text, re.MULTILINE)
    company = comp_match.group(1).strip() if comp_match else os.path.basename(os.path.dirname(job_dir))
    title = title_match.group(1).strip() if title_match else "Target Role"

    print(f"\n============================================================")
    print(f" EVALUATING: {company} — {title}")
    print(f" Folder: {job_dir}")
    print(f" Backend: {'Jetson System 1 (node900-903)' if jetson else model}")
    print(f"============================================================")

    if jetson:
        from jetson_scorer import evaluate_job_jetson
        result = evaluate_job_jetson(jd_text)
    else:
        result = evaluate_job(jd_text, model=model)
    if not result:
        print("Evaluation failed.")
        return False

    total_score = result.get("total_score", 0)
    rec = result.get("recommendation", "UNKNOWN")
    print(f"\n>> EVALUATION RESULT: {total_score}% Fit | Recommendation: {rec}")
    print(f">> Executive Summary:\n{result.get('summary')}\n")
    print(">> Breakdown:")
    for p in ["pillar_1_core_domain", "pillar_2_scale_telemetry", "pillar_3_ai_agents", "pillar_4_architecture_leadership", "pillar_5_constraints"]:
        p_data = result.get(p, {})
        print(f"   - {p}: {p_data.get('score')} pts | {p_data.get('reason')}")

    print("\n>> Strengths:")
    for s in result.get("strengths", []):
        print(f"   + {s}")
    print(">> Gaps / Watch Items:")
    for g in result.get("gaps", []):
        print(f"   - {g}")

    # Save evaluation.json
    eval_json_path = os.path.join(job_dir, "evaluation.json")
    with open(eval_json_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"\n[Saved] Detailed evaluation saved to: {eval_json_path}")

    # Optionally trigger tailoring if requested or if total_score >= 80%
    if tailor or (total_score >= 80 and tailor):
        print(f"\n[*] Triggering application tailoring via {tailor_model}...")
        tailored_draft = tailor_materials(jd_text, title, company, model=tailor_model)
        draft_path = os.path.join(job_dir, "tailored_draft.txt")
        with open(draft_path, "w", encoding="utf-8") as f:
            f.write(tailored_draft)
        print(f"[Saved] Tailored application draft saved to: {draft_path}")

    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OpenRouter Job Evaluator & Tailoring Engine (Step 2 Reference)")
    parser.add_argument("--job", type=str, required=True, help="Path to job folder containing notes.txt (e.g. applications/datadog/job1)")
    parser.add_argument("--model", type=str, default=DEFAULT_SCORING_MODEL, help=f"Scoring model (default: {DEFAULT_SCORING_MODEL})")
    parser.add_argument("--tailor", action="store_true", help="Generate tailored resume & cover letter drafts")
    parser.add_argument("--tailor-model", type=str, default=DEFAULT_TAILORING_MODEL, help=f"Tailoring model (default: {DEFAULT_TAILORING_MODEL})")
    parser.add_argument("--jetson", action="store_true", help="Score locally on the 4-node Jetson System 1 cluster (node900-903)")

    args = parser.parse_args()
    evaluate_job_folder(args.job, model=args.model, tailor=args.tailor, tailor_model=args.tailor_model, jetson=args.jetson)
