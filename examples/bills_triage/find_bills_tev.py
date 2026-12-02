#!/usr/bin/env python3
"""
Find and extract bill/invoice emails using Tev decision models (tev1:0.8b) on the NVIDIA Jetson edge cluster.
Integrates with gog CLI for Gmail access.

Usage:
    python3 find_bills_tev.py [--query QUERY] [--max N] [--threshold FLOAT] [--json] [-o OUTPUT]
"""

import sys
import json
import subprocess
import argparse
import requests
from pathlib import Path

# Active Jetson nodes running tev1:0.8b
JETSON_NODES = [
    "http://10.10.12.90:11434",
    "http://10.10.12.91:11434",
    "http://10.10.12.92:11434",
    "http://10.10.12.93:11434",
]

MODEL_NAME = "tev1:0.8b"

# Round-robin index for load distribution
class _NodeIndex:
    def __init__(self):
        self._idx = 0
    def next(self):
        idx = self._idx
        self._idx = (self._idx + 1) % len(JETSON_NODES)
        return idx
_node_rr = _NodeIndex()

def run_cmd(cmd_list):
    """Run a command and return stdout text or None on error."""
    try:
        res = subprocess.run(cmd_list, capture_output=True, text=True, check=True)
        return res.stdout
    except subprocess.CalledProcessError as e:
        print(f"[WARN] Command failed: {' '.join(cmd_list)}: {e.stderr.strip()}", file=sys.stderr, flush=True)
        return None

def query_tev_decision(state_text, questions, timeout=25):
    """Send a /v1/systemone request to Tev on the Jetson cluster with round-robin load distribution."""
    payload = {
        "model": MODEL_NAME,
        "state": state_text,
        "questions": questions
    }
    headers = {"Content-Type": "application/json"}

    # Try every node; fall back gracefully on failures.
    n = len(JETSON_NODES)
    for i in range(n):
        idx = (_node_rr.next()) % n
        node = JETSON_NODES[idx]
        url = f"{node}/v1/systemone"
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if resp.status_code == 200:
                data = resp.json()
                return data.get("answers", {})
        except requests.RequestException:
            continue

    return None

def get_candidate_messages(query, max_count=15):
    """Search messages using gog CLI."""
    out = run_cmd(["gog", "gmail", "search", query, "--max", str(max_count), "--json"])
    if not out:
        return []

    try:
        data = json.loads(out)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("threads") or data.get("messages") or []
        return []
    except json.JSONDecodeError:
        return []

def get_message_detail(message_id):
    """Fetch email headers, snippet, and body using gog CLI."""
    out = run_cmd(["gog", "gmail", "get", message_id, "--json"])
    if not out:
        return None
    try:
        data = json.loads(out)
        headers = data.get("headers", {})
        msg_meta = data.get("message", {})
        snippet = msg_meta.get("snippet", "")
        if not snippet:
            # Fall back to clean body sample
            body = data.get("body", "")
            snippet = " ".join(body.split())[:250]
        else:
            snippet = snippet[:250]

        return {
            "id": message_id,
            "subject": (headers.get("subject", "") or "")[:120],
            "from": (headers.get("from", "") or "")[:80],
            "date": headers.get("date", ""),
            "snippet": snippet
        }
    except json.JSONDecodeError:
        return None

def main():
    parser = argparse.ArgumentParser(description="Triage Gmail for bills with Tev1 decision models on NVIDIA Jetson.")
    parser.add_argument("--query", default="subject:bill OR subject:invoice OR subject:statement OR subject:payment OR newer_than:14d", help="Gmail search query")
    parser.add_argument("--max", type=int, default=10, help="Max emails to evaluate (default: 10)")
    parser.add_argument("--threshold", type=float, default=0.80, help="Probability threshold for bill classification (default: 0.80)")
    parser.add_argument("--json", action="store_true", help="Output full JSON instead of Markdown")
    parser.add_argument("-o", "--output", help="Save results to a file")

    args = parser.parse_args()

    print(f"[*] Querying Gmail: '{args.query}' (max: {args.max})...", file=sys.stderr, flush=True)
    candidates = get_candidate_messages(args.query, max_count=args.max)
    print(f"[*] Retrieved {len(candidates)} emails. Evaluating with Tev1 on Jetson cluster...", file=sys.stderr, flush=True)

    detected_bills = []

    for idx, item in enumerate(candidates, 1):
        msg_id = item.get("id") or item.get("threadId")
        if not msg_id:
            continue

        detail = get_message_detail(msg_id)
        if not detail:
            continue

        subject = detail["subject"] or item.get("subject", "")
        sender = detail["from"] or item.get("from", "")
        date = detail["date"] or item.get("date", "")
        snippet = detail["snippet"]

        state = f"From: {sender}\nSubject: {subject}\nDate: {date}\nSnippet: {snippet}"

        # Fast Stage 1: Binary bill decision check
        q_stage1 = {
            "is_bill": {
                "type": "noul",
                "instructions": "Is this email probably a bill, invoice, payment request, or statement of account due?"
            }
        }

        print(f"[{idx}/{len(candidates)}] Tev scoring: '{subject[:40]}'... ", end="", file=sys.stderr, flush=True)
        answers = query_tev_decision(state, q_stage1, timeout=25)

        if not answers:
            print("TIMEOUT/ERROR", file=sys.stderr, flush=True)
            continue

        bill_score = answers.get("is_bill", {}).get("noul", 0.0)
        print(f"prob={bill_score:.1%}", file=sys.stderr, flush=True)

        if bill_score >= args.threshold:
            print(f"  -> MATCH (>= {args.threshold:.0%})! Categorizing...", file=sys.stderr, flush=True)
            # Stage 2: Category choice only for matching bills
            q_stage2 = {
                "category": {
                    "type": "choice",
                    "instructions": "What category of expense or bill is this?",
                    "criteria": {
                        "insurance": "Auto, home, health, life, or property insurance",
                        "utilities": "Electricity, gas, water, internet, or trash",
                        "credit_card": "Credit card statements, balances, or minimum payments",
                        "telecom": "Mobile phone, cellular, or data carrier",
                        "subscription": "Software, SaaS, cloud, streaming, or recurring digital memberships",
                        "healthcare": "Hospital, doctor, dental, or medical billing",
                        "other": "General invoice, vendor bill, or other expense"
                    }
                }
            }
            cat_answers = query_tev_decision(state, q_stage2, timeout=25)
            category_data = (cat_answers or {}).get("category", {})
            category = category_data.get("choice", "general")
            confidence = category_data.get("confidence", 0.0)

            detected_bills.append({
                "id": msg_id,
                "date": date,
                "from": sender,
                "subject": subject,
                "bill_probability": round(bill_score, 4),
                "category": category,
                "category_confidence": round(confidence, 4),
                "snippet": snippet
            })

    if args.json:
        result_output = json.dumps({"count": len(detected_bills), "bills": detected_bills}, indent=2)
    else:
        lines = [
            f"# Bills & Invoices Detected by Jetson Tev (>= {args.threshold*100:.0f}% Probability)",
            "",
            f"**Total Bills Identified:** {len(detected_bills)} / {len(candidates)} scanned",
            "",
            "| Date | Sender / Vendor | Subject | Bill Prob | Category | Conf |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |"
        ]
        for b in detected_bills:
            date_display = b['date'][:16] if b['date'] else "-"
            lines.append(f"| {date_display} | `{b['from'][:30]}` | {b['subject'][:45]} | **{b['bill_probability']*100:.1f}%** | {b['category']} | {b['category_confidence']*100:.1f}% |")

        if detected_bills:
            lines.append("\n## Bill Details & Snippets")
            for b in detected_bills:
                lines.append(f"\n### {b['subject']}")
                lines.append(f"- **ID**: `{b['id']}`")
                lines.append(f"- **From**: `{b['from']}`")
                lines.append(f"- **Category**: `{b['category']}` ({b['category_confidence']*100:.1f}% confidence)")
                lines.append(f"- **Bill Probability**: `{b['bill_probability']*100:.2f}%`")
                lines.append(f"- **Summary Snippet**: {b['snippet']}")

        result_output = "\n".join(lines)

    if args.output:
        out_path = Path(args.output).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(result_output)
        print(f"Results written to: {out_path}", file=sys.stderr, flush=True)
    else:
        print(result_output)

if __name__ == "__main__":
    main()
