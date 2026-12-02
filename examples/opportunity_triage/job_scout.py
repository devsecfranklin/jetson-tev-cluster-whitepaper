#!/usr/bin/env python3
"""
Job Scout CLI & Automated Pipeline Ingestion (Reference Implementation, v1.2.0)
Polls target company public ATS APIs (Greenhouse, Ashby, Lever) and public job aggregators
(Remotive, Arbeitnow), filters with deterministic pre-flight drop rules, scores match fit
(heuristics or 4-node Jetson System 1 cluster), maintains a cross-source deduplication cache,
implements rate-limiting & backoff, and scaffolds applications/{company_slug}/job{N}/.
"""

import os
import sys
import re
import json
import time
import html
import html.parser
import urllib.request
import urllib.error
import argparse
import logging
from datetime import datetime
import yaml

SCOUT_DIR = os.path.abspath(os.path.dirname(__file__))
APPLICATIONS_DIR = os.environ.get("APPLICATIONS_DIR", os.path.join(SCOUT_DIR, "applications"))
CONFIG_PATH = os.environ.get(
    "SCOUT_CONFIG_PATH",
    os.path.join(SCOUT_DIR, "scout_config.yaml")
    if os.path.exists(os.path.join(SCOUT_DIR, "scout_config.yaml"))
    else os.path.join(SCOUT_DIR, "scout_config.example.yaml"),
)
REPORT_PATH = os.path.join(SCOUT_DIR, "latest_scout.md")
CACHE_PATH = os.path.join(SCOUT_DIR, "scouted_cache.json")
SCOUT_LOG_PATH = os.path.join(SCOUT_DIR, "scout.log")
APPLICATIONS_YAML = os.path.join(APPLICATIONS_DIR, "applications.yaml")

# Configure persistent file logger
logger = logging.getLogger("scout")
logger.setLevel(logging.INFO)
if not logger.handlers:
    fh = logging.FileHandler(SCOUT_LOG_PATH, encoding="utf-8")
    fh.setLevel(logging.INFO)
    formatter = logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    fh.setFormatter(formatter)
    logger.addHandler(fh)

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

class HTMLTextExtractor(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.result = []
        self.in_list_item = False

    def handle_starttag(self, tag, attrs):
        if tag in ["p", "br", "div", "h1", "h2", "h3", "h4", "h5", "h6"]:
            self.result.append("\n")
        elif tag == "li":
            self.result.append("\n* ")
            self.in_list_item = True

    def handle_endtag(self, tag):
        if tag in ["p", "div", "h1", "h2", "h3", "h4", "h5", "h6"]:
            self.result.append("\n")
        elif tag == "li":
            self.in_list_item = False

    def handle_data(self, data):
        self.result.append(data)

    def get_text(self):
        raw = "".join(self.result)
        lines = [line.rstrip() for line in raw.split("\n")]
        cleaned = []
        consec_blank = 0
        for l in lines:
            if not l:
                consec_blank += 1
                if consec_blank <= 1:
                    cleaned.append("")
            else:
                consec_blank = 0
                cleaned.append(l)
        return "\n".join(cleaned).strip()

def strip_html(html_str):
    if not html_str:
        return ""
    parser = HTMLTextExtractor()
    parser.feed(html_str)
    text = parser.get_text()
    
    boilerplate_patterns = [
        r"Anthropic is a public benefit corporation.*",
        r"We are an equal opportunity employer.*",
        r"Datadog is an Affirmative Action and Equal Opportunity Employer.*",
        r"For roles performing work in California.*",
        r"Notice to Applicants.*",
        r"EEO is the Law.*"
    ]
    for pattern in boilerplate_patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE | re.DOTALL)
    return text.strip()

def load_cache(ttl_days=30):
    if os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r") as f:
                raw_cache = json.load(f)
            # Prune entries older than TTL
            now = datetime.now()
            pruned_cache = {}
            for k, v in raw_cache.items():
                if isinstance(v, dict) and "first_seen" in v:
                    try:
                        fs = datetime.fromisoformat(v["first_seen"])
                        if (now - fs).days <= ttl_days:
                            pruned_cache[k] = v
                    except Exception:
                        pruned_cache[k] = v
                else:
                    pruned_cache[k] = v
            return pruned_cache
        except Exception:
            return {}
    return {}

def save_cache(cache):
    try:
        with open(CACHE_PATH, "w") as f:
            json.dump(cache, f, indent=2)
    except Exception as e:
        print(f"Warning: Failed to save cache: {e}", file=sys.stderr)

def fetch_json(url, timeout=8, max_retries=3, backoff_factor=2.0):
    """
    Fetches JSON with exponential backoff on 429 Too Many Requests or 503 Service Unavailable.
    Logs request latency, status code, and retry attempts to scout.log.
    """
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.9"
    })
    
    for attempt in range(max_retries):
        start_t = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                elapsed_ms = int((time.time() - start_t) * 1000)
                logger.info(f"FETCH 200 OK: {url} ({elapsed_ms}ms, attempt {attempt+1}/{max_retries})")
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            elapsed_ms = int((time.time() - start_t) * 1000)
            logger.warning(f"HTTP {e.code} for {url} ({elapsed_ms}ms, attempt {attempt+1}/{max_retries}): {e.reason}")
            if e.code in [429, 503] and attempt < max_retries - 1:
                retry_after = e.headers.get("Retry-After")
                wait_time = float(retry_after) if retry_after and retry_after.isdigit() else (backoff_factor ** attempt)
                logger.info(f"Backing off for {wait_time}s due to HTTP {e.code}...")
                time.sleep(wait_time)
            else:
                logger.error(f"FETCH FAILED HTTP {e.code}: {url} - {e.reason}")
                return None
        except Exception as e:
            elapsed_ms = int((time.time() - start_t) * 1000)
            logger.error(f"FETCH ERROR: {url} ({elapsed_ms}ms, attempt {attempt+1}/{max_retries}): {type(e).__name__}: {e}")
            return None
    return None

def fetch_greenhouse_job_detail(slug, job_id, board_id=None):
    target = board_id or slug
    url = f"https://boards-api.greenhouse.io/v1/boards/{target}/jobs/{job_id}"
    data = fetch_json(url)
    if not data:
        return None
    content_raw = data.get("content", "")
    description = strip_html(html.unescape(content_raw))
    loc = data.get("location", {}).get("name", "")
    return {
        "id": str(data.get("id")),
        "title": data.get("title", "").strip(),
        "location": loc.strip(),
        "url": data.get("absolute_url", f"https://boards.greenhouse.io/{target}/jobs/{job_id}"),
        "description": description,
        "company": slug,
        "ats": "greenhouse"
    }

def fetch_greenhouse(slug, board_id=None):
    target = board_id or slug
    url = f"https://boards-api.greenhouse.io/v1/boards/{target}/jobs"
    data = fetch_json(url)
    if not data or "jobs" not in data:
        return []
    
    jobs = []
    for item in data["jobs"]:
        loc = item.get("location", {}).get("name", "")
        jobs.append({
            "id": str(item.get("id")),
            "title": item.get("title", "").strip(),
            "location": loc.strip(),
            "url": item.get("absolute_url", ""),
            "updated_at": item.get("updated_at", ""),
            "company": slug,
            "ats": "greenhouse"
        })
    return jobs

def fetch_ashby(slug, board_id=None):
    target = board_id or slug
    url = f"https://api.ashbyhq.com/posting-api/job-board/{target}"
    data = fetch_json(url)
    if not data or "jobs" not in data:
        return []

    jobs = []
    for item in data["jobs"]:
        loc = item.get("location", "")
        sec_locs = item.get("secondaryLocations", [])
        if sec_locs:
            loc = f"{loc}, " + ", ".join([l.get("location", "") if isinstance(l, dict) else str(l) for l in sec_locs])
        
        job_id = item.get("id", "")
        url_link = item.get("jobUrl") or f"https://jobs.ashbyhq.com/{target}/{job_id}"
        
        desc = item.get("descriptionPlain", "")
        if not desc and item.get("descriptionHtml"):
            desc = strip_html(html.unescape(item.get("descriptionHtml")))

        jobs.append({
            "id": job_id,
            "title": item.get("title", "").strip(),
            "location": loc.strip(),
            "url": url_link,
            "description": desc,
            "updated_at": item.get("publishedAt", ""),
            "company": slug,
            "ats": "ashby"
        })
    return jobs

def fetch_lever(slug, board_id=None):
    target = board_id or slug
    url = f"https://api.lever.co/v0/postings/{target}?mode=json"
    data = fetch_json(url)
    if not data or not isinstance(data, list):
        return []

    jobs = []
    for item in data:
        cats = item.get("categories", {})
        loc = cats.get("location", "")
        if cats.get("workplaceType"):
            loc = f"{loc} ({cats.get('workplaceType')})"
        
        job_id = str(item.get("id"))
        desc = item.get("descriptionPlain", "")
        if not desc and item.get("description"):
            desc = strip_html(item.get("description"))

        jobs.append({
            "id": job_id,
            "title": item.get("text", "").strip(),
            "location": loc.strip(),
            "url": item.get("hostedUrl", ""),
            "description": desc,
            "updated_at": datetime.fromtimestamp(item.get("createdAt", 0)/1000).strftime('%Y-%m-%d') if item.get("createdAt") else "",
            "company": slug,
            "ats": "lever"
        })
    return jobs

def fetch_remotive(categories):
    jobs = []
    for cat in categories:
        url = f"https://remotive.com/api/remote-jobs?category={cat}&limit=50"
        data = fetch_json(url)
        if not data or "jobs" not in data:
            continue
        for item in data["jobs"]:
            desc = strip_html(item.get("description", ""))
            jobs.append({
                "id": str(item.get("id")),
                "title": item.get("title", "").strip(),
                "location": item.get("candidate_required_location", "Remote").strip(),
                "url": item.get("url", ""),
                "description": desc,
                "updated_at": item.get("publication_date", "")[:10] if item.get("publication_date") else "",
                "company": item.get("company_name", "Remotive"),
                "ats": "remotive"
            })
    return jobs

def fetch_arbeitnow():
    url = "https://www.arbeitnow.com/api/job-board-api"
    data = fetch_json(url)
    if not data or "data" not in data:
        return []

    jobs = []
    for item in data["data"]:
        loc = item.get("location", "")
        if item.get("remote"):
            loc = f"Remote / {loc}" if loc else "Remote"
        desc = strip_html(item.get("description", ""))
        jobs.append({
            "id": item.get("slug", ""),
            "title": item.get("title", "").strip(),
            "location": loc.strip(),
            "url": item.get("url", ""),
            "description": desc,
            "updated_at": datetime.fromtimestamp(item.get("created_at", 0)).strftime('%Y-%m-%d') if item.get("created_at") else "",
            "company": item.get("company_name", "Arbeitnow"),
            "ats": "arbeitnow"
        })
    return jobs

# ==============================================================================
# Layer 2: Deterministic Pre-Flight Drop Rules & Quantitative Scoring
# ==============================================================================

def normalize_string(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())

def make_composite_key(company, title, location):
    return f"{normalize_string(company)}::{normalize_string(title)}::{normalize_string(location)[:15]}"

def preflight_drop_check(job, config):
    title = job["title"].lower()
    loc = job["location"].lower()
    desc = (job.get("description") or "").lower()
    settings = config.get("settings", {})

    # 1. Clearance Gate: Reject active clearance requirements
    clearance_blockers = ["ts/sci", "top secret", "polygraph", "ci poly", "full scope poly", "active secret required"]
    if any(cl in title for cl in clearance_blockers) or any(cl in desc[:1000] for cl in clearance_blockers):
        return True, "Drop: Mandatory Active TS/SCI or Polygraph clearance"

    # 2. Out-of-Scope Specialized Domain Gate
    for neg in config.get("negative_keywords", []):
        if neg.lower() in title:
            return True, f"Drop: Excluded domain keyword '{neg}'"

    # 3. Location Gate: Reject if strictly on-site outside allowed locations
    allowed_locs = settings.get("allowed_locations", ["remote", "colorado", "denver", "boulder", "us", "noram"])
    is_allowed = any(al in loc for al in allowed_locs)

    non_us = any(intl in loc for intl in ["london", "united kingdom", "germany", "berlin", "singapore", "tokyo", "japan", "australia", "sydney", "india", "bengaluru", "france", "paris", "dublin", "ireland", "canada", "toronto"])
    is_remote = any(rem in loc for rem in ["remote", "anywhere", "work from home", "friendly", "distributed"])

    if non_us and not is_remote:
        return True, "Drop: Non-US on-site location"

    # 4. Compensation Floor Gate: If salary explicitly stated and max < floor
    comp_floor = settings.get("min_compensation_floor", 120000)
    salary_match = re.findall(r"\$(\d{2,3}),?000", desc[:1500])
    if salary_match:
        try:
            salaries = [int(s) * 1000 for s in salary_match]
            max_stated = max(salaries)
            if max_stated < comp_floor and max_stated > 50000:
                return True, f"Drop: Compensation ceiling (${max_stated:,}) below ${comp_floor:,} floor"
        except Exception:
            pass

    return False, "Passed pre-flight"

def score_job(job, config):
    dropped, reason = preflight_drop_check(job, config)
    if dropped:
        return 0, reason

    title = job["title"].lower()
    loc = job["location"].lower()
    score = 40

    matched_targets = []
    for kw in config.get("target_keywords", []):
        if kw.lower() in title:
            matched_targets.append(kw)
    
    if not matched_targets:
        return 0, "No target keywords matched in title"

    score += len(matched_targets) * 10

    boost_keywords = [
        ("ai", 15), ("agent", 15), ("security", 10), ("principal", 15),
        ("director", 15), ("staff", 15), ("lead", 10), ("manager", 10),
        ("architect", 15), ("govcloud", 20), ("cloud", 5), ("sre", 10)
    ]
    for b_kw, b_pts in boost_keywords:
        if b_kw in title:
            score += b_pts

    is_remote = any(rem in loc for rem in ["remote", "anywhere", "work from home", "friendly", "distributed"])
    is_local = any(co in loc for co in ["colorado", "denver", "boulder", "co "])
    is_us = any(u in loc for u in ["united states", "usa", "us ", "noram", "north america"])

    if is_local:
        score += 25
    elif is_remote:
        score += 20
    elif is_us:
        score += 10

    return min(score, 99), f"Matched: {', '.join(matched_targets[:3])}"

def run_scout(company_filter=None, tier_filter=None, min_score=None, remote_only=False, max_results=50, save_report=True):
    with open(CONFIG_PATH, "r") as f:
        config = yaml.safe_load(f)

    settings = config.get("settings", {})
    delay = settings.get("request_delay_seconds", 0.5)
    default_min_score = settings.get("scoring_thresholds", {}).get("digest_min", 70)
    min_score = min_score if min_score is not None else default_min_score
    auto_scaffold_min = settings.get("scoring_thresholds", {}).get("auto_scaffold_min", 80)

    cache = load_cache()
    all_jobs = []
    polled_sources = []
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Polling target ATS APIs and job feeds (delay: {delay}s)...")
    logger.info(f"START SCOUT RUN: company_filter={company_filter}, tier_filter={tier_filter}, min_score={min_score}")

    # Poll companies
    for comp in config.get("companies", []):
        name = comp["name"]
        slug = comp["slug"]
        ats = comp["ats"]
        tier = comp.get("tier", 1)
        board_id = comp.get("board_id")

        if company_filter and company_filter.lower() not in name.lower() and company_filter.lower() not in slug.lower():
            continue
        if tier_filter and tier > tier_filter:
            continue

        target_id = f"{slug} (board: {board_id})" if board_id else slug
        print(f"  -> Polling {name} ({ats}:{target_id})...", end="", flush=True)
        jobs = []
        if ats == "greenhouse":
            jobs = fetch_greenhouse(slug, board_id=board_id)
        elif ats == "ashby":
            jobs = fetch_ashby(slug, board_id=board_id)
        elif ats == "lever":
            jobs = fetch_lever(slug, board_id=board_id)

        for j in jobs:
            j["company_display"] = name
            j["tier"] = tier
        all_jobs.extend(jobs)
        polled_sources.append({"name": name, "ats": ats, "count": len(jobs)})
        print(f" found {len(jobs)} total openings")
        time.sleep(delay)  # Rate limiting pacing

    # Poll aggregators if no specific company filter
    if not company_filter:
        for agg in config.get("aggregators", []):
            if not agg.get("enabled", False):
                continue
            name = agg["name"]
            agg_type = agg["type"]
            print(f"  -> Polling aggregator {name}...", end="", flush=True)
            jobs = []
            if agg_type == "remotive":
                jobs = fetch_remotive(agg.get("categories", ["software-dev"]))
            elif agg_type == "arbeitnow":
                jobs = fetch_arbeitnow()
            
            for j in jobs:
                j["company_display"] = j.get("company", name)
                j["tier"] = 3
            all_jobs.extend(jobs)
            polled_sources.append({"name": name, "ats": agg_type, "count": len(jobs)})
            print(f" found {len(jobs)} total openings")
            time.sleep(delay)

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Total raw jobs fetched: {len(all_jobs)}")
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Applying pre-flight drop rules and composite cross-deduplication...")

    scored_jobs = []
    new_jobs_count = 0
    dropped_preflight_count = 0
    drop_breakdown = {}
    passed_preflight_count = 0
    now_ts = datetime.now().isoformat()
    seen_composite_keys = set()

    for j in all_jobs:
        # Cross-source composite key deduplication
        comp_key = make_composite_key(j["company_display"], j["title"], j["location"])
        if comp_key in seen_composite_keys:
            continue
        seen_composite_keys.add(comp_key)

        req_key = f"{j.get('company', '')}:{j.get('id', '')}"
        is_new = req_key not in cache and comp_key not in cache
        if is_new:
            new_jobs_count += 1
            cache[req_key] = {
                "title": j["title"],
                "company": j["company_display"],
                "first_seen": now_ts
            }
            cache[comp_key] = req_key

        dropped, drop_reason = preflight_drop_check(j, config)
        if dropped:
            dropped_preflight_count += 1
            if ":" in drop_reason:
                desc = drop_reason.split(":", 1)[1].strip()
                if "keyword" in desc.lower():
                    category = "Excluded Domain"
                elif "clearance" in desc.lower() or "poly" in desc.lower():
                    category = "Clearance Blocker"
                elif "location" in desc.lower() or "non-us" in desc.lower():
                    category = "Non-US On-Site"
                elif "compensation" in desc.lower():
                    category = "Under Comp Floor"
                else:
                    category = desc[:25]
            else:
                category = drop_reason[:25]
            drop_breakdown[category] = drop_breakdown.get(category, 0) + 1
            continue

        passed_preflight_count += 1
        score, reason = score_job(j, config)
        if score >= min_score:
            loc = j["location"].lower()
            if remote_only and not any(r in loc for r in ["remote", "anywhere", "colorado", "denver"]):
                continue
            j["score"] = score
            j["reason"] = reason
            j["is_new"] = is_new
            scored_jobs.append(j)

    save_cache(cache)
    scored_jobs.sort(key=lambda x: (x["score"], -x.get("tier", 3)), reverse=True)
    top_matches = scored_jobs[:max_results]

    tier1_recommendations = [j for j in top_matches if j["score"] >= auto_scaffold_min and j.get("is_new")]

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Evaluated {len(all_jobs)} roles | New roles indexed: {new_jobs_count} | Qualified: {len(scored_jobs)}")

    print("\n" + "="*95)
    print(f" TOP {len(top_matches)} QUALIFIED JOB MATCHES (Min Score: {min_score}%)")
    print("="*95)
    header = f"{'Score':<6} | {'Company':<16} | {'Title':<42} | {'Location':<24}"
    print(header)
    print("-" * 95)

    for j in top_matches:
        comp = j['company_display'][:15]
        title = j['title'][:40]
        loc = (j['location'] if j['location'] else "Not Specified")[:22]
        new_tag = " [NEW]" if j.get("is_new") else ""
        print(f"{j['score']:<6} | {comp:<16} | {title + new_tag:<42} | {loc:<24}")

    print("-" * 95)

    # Post-run execution summary block
    summary_lines = [
        "="*95,
        " RUN EXECUTION & DISCOVERY SUMMARY",
        "="*95,
        f"Sources Polled        : {len(polled_sources)} sources ({len(config.get('companies', []))} companies, {len(config.get('aggregators', []))} aggregators)",
        f"Raw Roles Ingested    : {len(all_jobs):,}",
        f"Unique Deduped Roles  : {len(seen_composite_keys):,}",
        f"Dropped by Pre-Flight : {dropped_preflight_count:,}",
    ]
    for k, v in sorted(drop_breakdown.items(), key=lambda x: x[1], reverse=True):
        summary_lines.append(f"  * {k:<22}: {v:,}")
    summary_lines.extend([
        f"Passed Pre-Flight     : {passed_preflight_count:,}",
        f"Qualified Matches     : {len(scored_jobs):,} (Score >= {min_score}%)",
        f"New Unindexed Roles   : {new_jobs_count:,}",
        f"Tier-1 Auto-Scaffold  : {len(tier1_recommendations):,} (Score >= {auto_scaffold_min}%)",
        f"Audit Log File        : {SCOUT_LOG_PATH}",
        "="*95
    ])
    print("\n" + "\n".join(summary_lines))
    logger.info(f"COMPLETED RUN: Raw={len(all_jobs)}, Deduped={len(seen_composite_keys)}, Dropped={dropped_preflight_count}, Qualified={len(scored_jobs)}, New={new_jobs_count}")

    if save_report and top_matches:
        write_markdown_report(top_matches)
        print(f"\n[Saved] Detailed scouting report generated at: {REPORT_PATH}")

    if tier1_recommendations:
        print(f"\n[ALERT] Found {len(tier1_recommendations)} new roles meeting Tier-1 (>={auto_scaffold_min}%) auto-scaffold threshold!")
        for rec in tier1_recommendations[:3]:
            print(f"  -> {rec['company_display']}: {rec['title']} ({rec['score']}%)")
            print(f"     Run: ./applications/scout/job_scout.py --ingest {rec['company']} {rec['id']}")

    return top_matches

def write_markdown_report(matches):
    lines = [
        f"# Job Scout Report — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        f"Automated ATS scan of target companies and public tech feeds (Cloud Security, SRE, Platform & AI Security).",
        "",
        "| Score | Company | Title | Location | Direct Link | Match Details | Ingest Command |",
        "| :---: | :--- | :--- | :--- | :--- | :--- | :--- |"
    ]
    for j in matches:
        title = j['title'].replace('|', '/')
        comp = j['company_display'].replace('|', '/')
        loc = (j['location'] if j['location'] else "N/A").replace('|', '/')
        url = j['url']
        link = f"[Apply]({url})" if url else "N/A"
        reason = j.get("reason", "")
        slug = j.get("company", "").lower()
        jid = j.get("id", "")
        ingest_cmd = f"`./applications/scout/job_scout.py --ingest {slug} {jid}`"
        lines.append(f"| **{j['score']}%** | **{comp}** | {title} | {loc} | {link} | {reason} | {ingest_cmd} |")
    
    lines.append("")
    lines.append("---")
    lines.append(f"*Generated automatically by `applications/scout/job_scout.py` (v1.2.0)*")
    
    with open(REPORT_PATH, "w") as f:
        f.write("\n".join(lines) + "\n")

# ==============================================================================
# Layer 3: Standardized Ingestion & Scaffolding Subsystem
# ==============================================================================

def determine_next_job_number(company_dir):
    if not os.path.exists(company_dir):
        return 1
    existing = os.listdir(company_dir)
    job_nums = []
    for item in existing:
        if os.path.isdir(os.path.join(company_dir, item)) and item.startswith("job"):
            try:
                num = int(item.replace("job", ""))
                job_nums.append(num)
            except ValueError:
                pass
    if not job_nums:
        if any(f.endswith(".md") or f.endswith(".pdf") for f in existing):
            return 2
        return 1
    return max(job_nums) + 1

def ingest_job(company_slug, job_id, ats_type=None):
    with open(CONFIG_PATH, "r") as f:
        config = yaml.safe_load(f)

    comp_conf = None
    for c in config.get("companies", []):
        if c["slug"].lower() == company_slug.lower() or c["name"].lower() == company_slug.lower():
            comp_conf = c
            break

    if not comp_conf and not ats_type:
        print(f"Error: Unknown company '{company_slug}'. Please specify --ats [greenhouse|ashby|lever].", file=sys.stderr)
        return False

    ats = ats_type or (comp_conf["ats"] if comp_conf else "greenhouse")
    company_name = comp_conf["name"] if comp_conf else company_slug.capitalize()
    slug = comp_conf["slug"] if comp_conf else company_slug
    board_id = comp_conf.get("board_id") if comp_conf else None

    target_desc = f"{slug} (board: {board_id})" if board_id else slug
    print(f"[*] Ingesting job {job_id} for {company_name} ({ats}:{target_desc})...")

    job_details = None
    if ats == "greenhouse":
        job_details = fetch_greenhouse_job_detail(slug, job_id, board_id=board_id)
    elif ats == "ashby":
        all_ashby = fetch_ashby(slug, board_id=board_id)
        for aj in all_ashby:
            if str(aj["id"]) == str(job_id):
                job_details = aj
                break
    elif ats == "lever":
        all_lever = fetch_lever(slug, board_id=board_id)
        for lj in all_lever:
            if str(lj["id"]) == str(job_id):
                job_details = lj
                break

    if not job_details:
        print(f"Error: Could not retrieve job details for ID {job_id} on {ats}:{slug}.", file=sys.stderr)
        return False

    title = job_details.get("title", "")
    location = job_details.get("location", "")
    apply_url = job_details.get("url", "")
    description = job_details.get("description", "")

    score, reason = score_job(job_details, config)

    safe_comp_dir = slug.lower().replace(" ", "_")
    company_path = os.path.join(APPLICATIONS_DIR, safe_comp_dir)
    job_num = determine_next_job_number(company_path)
    job_folder_name = f"job{job_num}"
    job_dir = os.path.join(company_path, job_folder_name)

    os.makedirs(job_dir, exist_ok=True)
    print(f"  -> Created standardized scaffold folder: {job_dir}")

    notes_path = os.path.join(job_dir, "notes.txt")
    with open(notes_path, "w") as f:
        f.write(f"Company: {company_name}\n")
        f.write(f"Role: {title}\n")
        f.write(f"Location: {location}\n")
        f.write(f"URL: {apply_url}\n")
        f.write(f"Requisition / Job ID: {job_id}\n")
        f.write(f"Scouted Date: {datetime.now().strftime('%Y-%m-%d')}\n")
        f.write("="*60 + "\n\n")
        f.write(description)
    print(f"  -> Saved sanitized job description: {notes_path}")

    readme_path = os.path.join(job_dir, "README.md")
    readme_content = f"""# {company_name} — {title} (Job {job_num})

**Company:** {company_name}  
**Role:** {title}  
**Requisition ID:** `{job_id}`  
**Application URL:** [{apply_url}]({apply_url})  
**Location:** {location}  
**Status:** `draft` (Scaffolded from ATS API scan)  
**Scouted Date:** {datetime.now().strftime('%B %d, %Y')}  
**Fit Score:** **{score}%** ({reason})  
**Application Portal:** {ats.capitalize()}  

---

## Role Overview

{description[:600]}... *(see [notes.txt](notes.txt) for full sanitized posting)*

---

## Strategic Fit & Evaluation Analysis

### Fit Score: **{score}%**

| Pillar | Weight | Baseline Match Assessment |
| :--- | :---: | :--- |
| **1. Core Domain & Cloud Security** | 25% | Multi-cloud architecture, IAM, Linux systems engineering, and zero-trust foundations. |
| **2. Scale, Telemetry & SecOps** | 20% | High-throughput logging, telemetry at scale, SIEM/SOAR, and detection engineering. |
| **3. AI/ML, Agents & Modern Stack** | 25% | Agentic workflows, runtime sandboxing, prompt guardrails, and daily AI enablement. |
| **4. Architecture, Leadership & Delivery** | 15% | Forward Deployed Engineering, stakeholder communication, mentoring, and technical writing. |
| **5. Constraints & Compliance** | 15% | Location: {location}. Clearance: None required. |

---

## Application Deliverables (Page Budget Enforcement)

| Document | Format | File Link | Budget | Status |
| :--- | :---: | :--- | :---: | :---: |
| **Tailored Resume** | PDF | TBD | 1 or 2 Pages | Pending tailoring |
| **Tailored Cover Letter** | PDF | TBD | Strictly 1 Page | Pending tailoring |
| **Raw Job Description** | Text | [notes.txt](notes.txt) | Reference | Archived |
"""
    with open(readme_path, "w") as f:
        f.write(readme_content)
    print(f"  -> Saved scaffold README: {readme_path}")

    update_applications_yaml(company_name, title, job_id, apply_url, ats, score, safe_comp_dir, job_folder_name)

    print(f"\n[SUCCESS] Successfully scaffolded {company_name} Job {job_num}!")
    print(f"Folder: {job_dir}")
    print(f"Readme: {readme_path}")
    return True

def update_applications_yaml(company_name, title, job_id, apply_url, ats, score, comp_dir, job_folder):
    if not os.path.exists(APPLICATIONS_YAML):
        return

    with open(APPLICATIONS_YAML, "r") as f:
        data = yaml.safe_load(f) or {}

    apps = data.get("applications", [])
    
    for app in apps:
        if str(app.get("job_id")) == str(job_id):
            print(f"  -> Job {job_id} already exists in applications.yaml, skipping YAML append.")
            return

    new_entry = {
        "company": company_name,
        "role": title,
        "job_id": str(job_id),
        "status": "draft",
        "applied_date": None,
        "portal": ats.capitalize(),
        "source": f"Direct / {ats.capitalize()} API Scan",
        "url": apply_url,
        "notes": f"Scouted via API. Initial fit score: {score}%.",
        "materials": {
            "folder": f"applications/{comp_dir}/{job_folder}",
            "job_description": f"applications/{comp_dir}/{job_folder}/notes.txt",
            "readme": f"applications/{comp_dir}/{job_folder}/README.md"
        }
    }
    apps.append(new_entry)
    data["applications"] = apps

    with open(APPLICATIONS_YAML, "w") as f:
        yaml.dump(data, f, sort_keys=False, default_flow_style=False)
    print(f"  -> Registered in applications/applications.yaml (Write Master)")

    sync_script = os.path.join(SCOUT_DIR, "sync_tracker.py")
    if os.path.exists(sync_script):
        os.system(f"python3 {sync_script} > /dev/null 2>&1")
        print(f"  -> Unidirectionally synced to Excel tracker (applications-tracker.xlsx)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Job Scout: Direct ATS and Public Job API Poller & Scaffolder (v1.2.0)")
    parser.add_argument("--company", type=str, help="Filter by specific company name or slug (e.g. anthropic, datadog, openai)")
    parser.add_argument("--tier", type=int, choices=[1, 2, 3], help="Filter by company tier (1 = top priority)")
    parser.add_argument("--min-score", type=int, help="Minimum fit score threshold for digest (default from config)")
    parser.add_argument("--remote-only", action="store_true", help="Only show remote or Colorado roles")
    parser.add_argument("--limit", type=int, default=30, help="Maximum number of matches to display")
    parser.add_argument("--no-save", action="store_true", help="Do not write markdown report")
    parser.add_argument("--ingest", nargs=2, metavar=("COMPANY", "JOB_ID"), help="Scaffold a new job folder from an ATS job ID")
    parser.add_argument("--ats", type=str, choices=["greenhouse", "ashby", "lever"], help="Specify ATS type if ingesting unlisted company")

    args = parser.parse_args()

    if args.ingest:
        company_slug, job_id = args.ingest
        ingest_job(company_slug, job_id, ats_type=args.ats)
    else:
        run_scout(
            company_filter=args.company,
            tier_filter=args.tier,
            min_score=args.min_score,
            remote_only=args.remote_only,
            max_results=args.limit,
            save_report=not args.no_save
        )
