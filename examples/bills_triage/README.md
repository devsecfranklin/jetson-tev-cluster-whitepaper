# Bills & Invoice Triage (`find_bills_tev.py` — White Paper Section 4.1)

Demonstrates **two-stage homogeneous round-robin triage** over inbox messages using `tev1:0.8b` via the Jev `POST /v1/systemone` endpoint across `node900`–`node903` (`10.10.12.90`–`93:11434`):

1. **Stage 1 (`noul`):** Evaluates `is_bill` continuous probability `[0.0, 1.0]` to discard newsletters, notifications, and receipts locally.
2. **Stage 2 (`choice`):** Only messages crossing the threshold (`--threshold`, default `0.70`) invoke a structured taxonomy pass (`utilities`, `cloud_saas`, `telecom`, `insurance`, `housing`, `other`) — keeping all financial email content strictly inside the LAN perimeter with zero cloud LLM API calls.

## Prerequisites

- At least one Ollama node serving `tev1:0.8b` with `/v1/systemone` enabled (configure `JETSON_NODES` inside [`find_bills_tev.py`](find_bills_tev.py)).
- [`gog`](https://github.com/steipete/gogcli) CLI authenticated to your mailbox (or adapt `get_candidate_messages()` / `get_message_detail()` to read local `.eml`/IMAP fixtures).

## Usage

```bash
python3 find_bills_tev.py --query "newer_than:30d" --max 25 --threshold 0.70 --json
```
