#!/usr/bin/env python3
"""
sync_tracker.py — Sync applications.yaml (write-master) to applications-tracker.xlsx

Maintains statutory work-search audit compliance by propagating structured application
state, submission dates, role details, and notes into the Excel tracker while preserving
cell formatting, fonts, and existing notes.
"""

import os
import sys
import re
import shutil
import argparse
from datetime import datetime, date
from pathlib import Path
import yaml
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

DEFAULT_YAML = Path(__file__).resolve().parent / "applications.yaml"
DEFAULT_XLSX = Path(__file__).resolve().parent / "applications-tracker.xlsx"
BACKUP_DIR = Path(__file__).resolve().parent / ".backups"
AUDIT_CLAIM_ID = os.environ.get("AUDIT_CLAIM_ID", "DEMO-CLAIM")

# Normalization mapping for company keys
COMPANY_ALIASES = {
    "advent": "adventhealth",
    "adventhealth": "adventhealth",
    "cu denver": "cu denver",
    "cu_denver": "cu denver",
    "aeg": "aeg",
    "klaviyo": "klaviyo",
    "deloitte": "deloitte",
    "crowdstrike": "crowdstrike",
    "cribl": "cribl",
    "guidehouse": "guidehouse",
    "insight global": "insight global",
    "insight": "insight global",
    "caliola": "caliola",
    "teksystems": "teksystems",
    "cognizant": "cognizant",
    "microsoft": "microsoft",
    "google": "google cloud",
    "google cloud": "google cloud",
    "lockheed": "lockheed martin",
    "lockheed martin": "lockheed martin",
    "bofa": "bank of america",
    "bank of america": "bank of america",
    "rtx": "rtx (raytheon)",
    "rtx (raytheon)": "rtx (raytheon)",
    "raytheon": "rtx (raytheon)",
    "mercury": "mercury insurance",
    "mercury insurance": "mercury insurance",
    "nelnet": "nelnet",
    "salesforce": "salesforce",
    "snowflake": "snowflake",
    "compa": "compa",
    "slalom": "slalom",
    "ey": "ey",
    "ernst & young": "ey",
    "ernst and young": "ey",
    "openai": "openai",
    "agilent": "agilent technologies",
    "agilent technologies": "agilent technologies",
    "vantor": "vantor",
    "vantor inc": "vantor",
}

def normalize_key(name: str) -> str:
    cleaned = str(name).strip().lower()
    return COMPANY_ALIASES.get(cleaned, cleaned)

def normalize_path(path_str) -> str:
    if not path_str:
        return ""
    p = str(path_str).strip().replace("\\", "/").rstrip("/")
    if p.startswith("/mnt/snowy"):
        p = p[len("/mnt/snowy"):]
    return p

def get_job_track(path_str):
    if not path_str:
        return None
    m = re.search(r'/(job\d+)(?:/|$)', str(path_str).strip().replace("\\", "/"))
    return m.group(1) if m else None

def parse_date(val):
    if not val:
        return None
    if isinstance(val, (datetime, date)):
        return val
    try:
        return datetime.strptime(str(val).strip(), "%Y-%m-%d")
    except ValueError:
        return None

def clean_salary_notes(text: str) -> str:
    if not text:
        return ""
    patterns = [
        r"Salary\s+\$[0-9,k\.]+\s*[-–]\s*\$[0-9,k\.]+(?:\s*\+\s*42\.86%\s*bonus\s*\+\s*equity)?(?:\s*\+\s*bonus\s*\+\s*equity)?(?:\s*\([^)]*\))?(?:\s*/\s*up to\s*\$[0-9,k\.]+)?\.\s*",
        r"\$[0-9,k\.]+\s*[-–]\s*\$[0-9,k\.]+(?:\s*\+\s*quarterly\s*bonuses\s*&\s*RSUs)?\.\s*",
        r"Senior\s+Principal\s+range\s+\$[0-9,k\.]+\s*[-–]\s*\$[0-9,k\.]+\.\s*",
        r"\$[0-9]+(?:\.[0-9]+)?k\s*[-–]\s*\$[0-9]+(?:\.[0-9]+)?k\s*base\.\s*",
        r"Salary\s+\$[0-9,k\.]+\s*[-–]\s*\$[0-9,k\.]+\.\s*",
        r"Target\s+base\s+\$[0-9,k\.]+\s*[-–]\s*\$[0-9,k\.]+(?:\s*\([^)]*\))?(?:\s*/\s*\$[0-9,k\.]+\s*max)?(?:\s*\+\s*bonus\s*&\s*match)?\.\s*",
        r"High-comp\s*\(\$[0-9,k\.]+\s*[-–]\s*\$[0-9,k\.]+\)\s*",
    ]
    res = text
    for p in patterns:
        res = re.sub(p, "", res, flags=re.IGNORECASE)
    res = re.sub(r" +", " ", res)
    return res.strip()

def check_cdle_compliance(apps):
    print("=" * 60)
    print(f"STATUTORY WORK-SEARCH COMPLIANCE AUDIT (Claim {AUDIT_CLAIM_ID})")
    print("=" * 60)
    sent_apps = [a for a in apps if a.get("applied_date")]
    sent_apps.sort(key=lambda x: str(x.get("applied_date", "")))
    print(f"Total submitted applications to verify: {len(sent_apps)}")
    
    issues = 0
    for app in sent_apps:
        company = app.get("company", "UNKNOWN")
        role = app.get("role", "")
        applied_date = app.get("applied_date", "")
        status = app.get("status", "").upper()
        url = app.get("url", "")
        source = app.get("sourced_from", "")
        
        missing = []
        if not role:
            missing.append("Missing Role Title")
        if not applied_date:
            missing.append("Missing Application Date")
        if not url and not source:
            missing.append("Missing Listing URL or Contact Method")
            
        if missing:
            issues += 1
            print(f"[FAIL] {company}: {', '.join(missing)}")
        else:
            print(f"[PASS] {company} | {role} | Applied: {applied_date} | Status: {status} | Source: {source or url[:30]}")
            
    print("-" * 60)
    if issues == 0:
        print("ALL SUBMITTED APPLICATIONS FULLY CDLE AUDIT COMPLIANT!")
    else:
        print(f"WARNING: {issues} application(s) have incomplete CDLE audit fields.")
    print("=" * 60)

    # In-Flight Staleness Monitor (> 14 days in 'sent' without update)
    today = datetime.now().date()
    stale_apps = []
    for app in apps:
        if app.get("status", "").lower() == "sent" and app.get("applied_date"):
            try:
                ad = datetime.strptime(str(app["applied_date"]), "%Y-%m-%d").date()
                days_elapsed = (today - ad).days
                if days_elapsed > 14:
                    stale_apps.append((app.get("company", "Unknown"), app.get("role", ""), days_elapsed, ad))
            except Exception:
                pass
    if stale_apps:
        print("\nIN-FLIGHT STALENESS MONITOR (> 14 Days Awaiting Response):")
        for comp, role, days, ad in stale_apps:
            print(f"  [STALE: {days}d] {comp} — {role} (Applied: {ad})")
        print("=" * 60)

def sync(yaml_path=DEFAULT_YAML, xlsx_path=DEFAULT_XLSX, dry_run=False):
    if not yaml_path.exists():
        print(f"Error: YAML manifest not found at {yaml_path}")
        sys.exit(1)
    if not xlsx_path.exists():
        print(f"Error: Excel workbook not found at {xlsx_path}")
        sys.exit(1)

    with open(yaml_path, "r", encoding="utf-8") as f:
        yaml_content = yaml.safe_load(f)
    apps = yaml_content.get("applications", [])

    wb = openpyxl.load_workbook(xlsx_path)
    ws = wb["Job Applications"] if "Job Applications" in wb.sheetnames else wb.active

    # Ensure Fit Score column exists at Column 8 (before Notes/Salary)
    col8_hdr = str(ws.cell(row=1, column=8).value or "").strip().lower()
    if col8_hdr == "notes":
        ws.insert_cols(8)
        ws.cell(row=1, column=8, value="Fit Score")
        # Copy header style from Column 7
        ref_hdr = ws.cell(row=1, column=7)
        hdr = ws.cell(row=1, column=8)
        from copy import copy
        if ref_hdr.has_style:
            hdr.font = copy(ref_hdr.font)
            hdr.fill = copy(ref_hdr.fill)
            hdr.border = copy(ref_hdr.border)
        hdr.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions['H'].width = 16

    # Ensure Salary Range column exists at Column 9 (before Notes)
    col9_hdr = str(ws.cell(row=1, column=9).value or "").strip().lower()
    if col9_hdr == "notes":
        ws.insert_cols(9)
        ws.cell(row=1, column=9, value="Salary Range")
        ref_hdr = ws.cell(row=1, column=8)
        hdr = ws.cell(row=1, column=9)
        from copy import copy
        if ref_hdr.has_style:
            hdr.font = copy(ref_hdr.font)
            hdr.fill = copy(ref_hdr.fill)
            hdr.border = copy(ref_hdr.border)
        hdr.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions['I'].width = 22

    # Determine styling for new rows matching workbook standard
    font_name = "Segoe UI"
    default_font = Font(name=font_name, size=9.5, bold=False, color="1E293B")
    default_font_bold = Font(name=font_name, size=9.5, bold=True, color="0F172A")
    date_font = Font(name=font_name, size=9.5, bold=False, color="334155")
    match_font = Font(name=font_name, size=9.5, bold=True, color="0F172A")
    salary_font = Font(name=font_name, size=9.5, bold=False, color="1E293B")
    default_align = Alignment(horizontal="left", vertical="top", wrap_text=True)
    date_align = Alignment(horizontal="center", vertical="top", wrap_text=True)
    match_align = Alignment(horizontal="center", vertical="top", wrap_text=True)
    salary_align = Alignment(horizontal="center", vertical="top", wrap_text=True)
    cell_border = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0")
    )
    fill_even = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
    fill_odd = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    # Ensure modern header naming and correct spacing
    if not dry_run:
        if ws.cell(row=1, column=7).value != "Company and Role Information":
            ws.cell(row=1, column=7, value="Company and Role Information")
        if ws.cell(row=1, column=8).value != "Fit Score":
            ws.cell(row=1, column=8, value="Fit Score")
        if ws.cell(row=1, column=9).value != "Salary Range":
            ws.cell(row=1, column=9, value="Salary Range")
        if ws.cell(row=1, column=10).value != "Notes":
            ws.cell(row=1, column=10, value="Notes")

    # Build list of existing rows: (row_number, norm_company, job_track, raw_path)
    existing_rows = []
    last_row = 1
    for r in range(2, ws.max_row + 1):
        cell_val = ws.cell(row=r, column=1).value
        path_val = ws.cell(row=r, column=2).value
        if cell_val is not None and str(cell_val).strip():
            existing_rows.append((r, normalize_key(cell_val), get_job_track(path_val), path_val))
            last_row = r

    updates = []
    appends = []

    for app in apps:
        company = app.get("company", "").strip() if isinstance(app, dict) else ""
        if not company:
            print(f"Warning: Skipping malformed record in applications.yaml (missing company name)")
            continue
        norm = normalize_key(company)
        local_path = app.get("local_path", "")
        track = get_job_track(local_path)
        date_found = parse_date(app.get("created_at"))
        date_applied = parse_date(app.get("applied_date"))
        listing_url = app.get("url", "")
        cover_letter = app.get("cover_letter_file", "")
        role = app.get("role", "")
        fit_score = str(app.get("fit_score") or app.get("match_percentage", "")).strip()
        salary_range = str(app.get("salary_range") or app.get("salary", "")).strip()
        notes = app.get("notes", "")
        status = app.get("status", "draft")

        role_info = f"{role}"
        if app.get("sourced_from"):
            role_info += f" | Source: {app.get('sourced_from')}"

        target_row = None
        for r_cand, cand_norm, cand_track, cand_path in existing_rows:
            if cand_norm == norm:
                # 1. If tracks match, perfect match
                if track and cand_track and track == cand_track:
                    target_row = r_cand
                    break
                # 2. If candidate row has role info in column 7, match on role title
                cand_role = str(ws.cell(row=r_cand, column=7).value or "").strip().lower()
                if role and cand_role and (role.lower() in cand_role or cand_role.startswith(role.lower()[:20])):
                    target_row = r_cand
                    break
                # 3. If neither has a track and company appears only once
                same_company_count = sum(1 for _, c_norm, _, _ in existing_rows if c_norm == norm)
                if not track and not cand_track and same_company_count == 1:
                    target_row = r_cand
                    break

        if target_row is not None:
            r = target_row
            updates.append((r, company, role, status))
            if not dry_run:
                # Update cells while cleaning up legacy /mnt/snowy or outdated paths
                curr_path = str(ws.cell(row=r, column=2).value or "").strip()
                if local_path and (not curr_path or curr_path.startswith("/mnt/snowy") or (track and get_job_track(curr_path) != track)):
                    ws.cell(row=r, column=2, value=local_path)
                elif curr_path.startswith("/mnt/snowy"):
                    ws.cell(row=r, column=2, value=normalize_path(curr_path))

                if date_found and not ws.cell(row=r, column=3).value:
                    ws.cell(row=r, column=3, value=date_found)
                    ws.cell(row=r, column=3).number_format = 'yyyy-mm-dd'
                if date_applied:
                    ws.cell(row=r, column=4, value=date_applied)
                    ws.cell(row=r, column=4).number_format = 'yyyy-mm-dd'
                if listing_url and not ws.cell(row=r, column=5).value:
                    ws.cell(row=r, column=5, value=listing_url)

                curr_cover = str(ws.cell(row=r, column=6).value or "").strip()
                if cover_letter and (not curr_cover or curr_cover.startswith("/mnt/snowy") or curr_cover.startswith("~") or ("-v2" in cover_letter and "-v2" not in curr_cover)):
                    ws.cell(row=r, column=6, value=cover_letter)
                elif curr_cover.startswith("/mnt/snowy"):
                    ws.cell(row=r, column=6, value=normalize_path(curr_cover))

                if role_info and not ws.cell(row=r, column=7).value:
                    ws.cell(row=r, column=7, value=role_info)

                # Fit Score (Column 8)
                if fit_score:
                    ws.cell(row=r, column=8, value=fit_score)
                    ws.cell(row=r, column=8).alignment = match_align
                    ws.cell(row=r, column=8).font = match_font
                    ws.cell(row=r, column=8).fill = fill_even if (r % 2 == 0) else fill_odd
                    ws.cell(row=r, column=8).border = cell_border

                # Salary Range (Column 9)
                if salary_range:
                    ws.cell(row=r, column=9, value=salary_range)
                    ws.cell(row=r, column=9).alignment = salary_align
                    ws.cell(row=r, column=9).font = salary_font
                    ws.cell(row=r, column=9).fill = fill_even if (r % 2 == 0) else fill_odd
                    ws.cell(row=r, column=9).border = cell_border

                # Check notes (Column 10)
                curr_notes = ws.cell(row=r, column=10).value or ""
                curr_notes = clean_salary_notes(curr_notes)
                clean_in_notes = clean_salary_notes(notes)
                if clean_in_notes and clean_in_notes not in curr_notes:
                    if curr_notes:
                        new_notes = f"{curr_notes}\n[Status: {status.upper()}] {clean_in_notes}"
                    else:
                        new_notes = f"[Status: {status.upper()}] {clean_in_notes}"
                    ws.cell(row=r, column=10, value=new_notes)
                else:
                    ws.cell(row=r, column=10, value=curr_notes)
        else:
            last_row += 1
            appends.append((last_row, company, role, status))
            existing_rows.append((last_row, norm, track, local_path))
            if not dry_run:
                ws.cell(row=last_row, column=1, value=company)
                ws.cell(row=last_row, column=2, value=local_path)
                ws.cell(row=last_row, column=3, value=date_found)
                if date_found:
                    ws.cell(row=last_row, column=3).number_format = 'yyyy-mm-dd'
                ws.cell(row=last_row, column=4, value=date_applied)
                if date_applied:
                    ws.cell(row=last_row, column=4).number_format = 'yyyy-mm-dd'
                ws.cell(row=last_row, column=5, value=listing_url)
                ws.cell(row=last_row, column=6, value=cover_letter)
                ws.cell(row=last_row, column=7, value=role_info)
                ws.cell(row=last_row, column=8, value=fit_score)
                ws.cell(row=last_row, column=9, value=salary_range)
                full_notes = f"[Status: {status.upper()}] {notes}" if notes else f"[Status: {status.upper()}]"
                ws.cell(row=last_row, column=10, value=full_notes)

                # Apply consistent formatting to all cells in new row
                row_fill = fill_even if (last_row % 2 == 0) else fill_odd
                for c in range(1, 11):
                    cell = ws.cell(row=last_row, column=c)
                    cell.fill = row_fill
                    cell.border = cell_border
                    if c == 1:
                        cell.font = default_font_bold
                        cell.alignment = default_align
                    elif c in (3, 4):
                        cell.font = date_font
                        cell.alignment = date_align
                    elif c == 8:
                        cell.font = match_font
                        cell.alignment = match_align
                    elif c == 9:
                        cell.font = salary_font
                        cell.alignment = salary_align
                    else:
                        cell.font = default_font
                        cell.alignment = default_align
                ws.auto_filter.ref = f"A1:J{last_row}"

    print(f"Sync Results:")
    print(f"- Existing rows reconciled / updated: {len(updates)}")
    for r, comp, role, st in updates:
        print(f"  [Row {r:2d}] {comp} ({st})")
    print(f"- New rows appended: {len(appends)}")
    for r, comp, role, st in appends:
        print(f"  [Row {r:2d}] {comp} ({st})")

    if not dry_run:
        # Standardize column geometry and row heights for clean, executive viewing
        job_widths = {
            'A': 22.0,   # Company Name
            'B': 32.0,   # Local Path
            'C': 13.0,   # Date Found
            'D': 13.0,   # Date Applied
            'E': 36.0,   # Link to listing
            'F': 32.0,   # Cover Letter
            'G': 38.0,   # Company and Role Information
            'H': 14.0,   # Fit Score
            'I': 20.0,   # Salary Range
            'J': 75.0,   # Notes
        }
        for col_letter, width in job_widths.items():
            ws.column_dimensions[col_letter].width = width

        # Row 1 Header height and freeze panes
        ws.row_dimensions[1].height = 28.0
        ws.freeze_panes = "A2"
        if ws.views.sheetView:
            ws.views.sheetView[0].showGridLines = True

        import math
        def estimate_lines(text, width):
            if not text:
                return 1
            text = str(text).strip()
            total_lines = 0
            for para in text.split('\n'):
                if not para:
                    total_lines += 1
                    continue
                chars_per_line = max(10, int(width * 0.95))
                para_lines = max(1, math.ceil(len(para) / chars_per_line))
                total_lines += para_lines
            return total_lines

        # Calculate proportional row heights for Job Applications
        for r in range(2, ws.max_row + 1):
            max_lines = 1
            for col_idx, (col_letter, width) in enumerate(job_widths.items(), start=1):
                lines = estimate_lines(ws.cell(row=r, column=col_idx).value, width)
                if lines > max_lines:
                    max_lines = lines
            ws.row_dimensions[r].height = max(24.0, min(130.0, max_lines * 14.5 + 8.0))

        # Standardize Career Fairs sheet if present
        if "Career Fairs" in wb.sheetnames:
            cws = wb["Career Fairs"]
            cws.row_dimensions[1].height = 28.0
            cws.freeze_panes = "A2"
            if cws.views.sheetView:
                cws.views.sheetView[0].showGridLines = True
            cf_widths = {
                'A': 28.0,  # Event Name
                'B': 13.0,  # Date
                'C': 18.0,  # Time
                'D': 38.0,  # Venue / Location
                'E': 16.0,  # Status
                'F': 38.0,  # Contacts & Employers Met
                'G': 55.0,  # Target Roles & Follow-Up Notes
                'H': 28.0   # CDLE Work-Search Credit
            }
            for col_letter, width in cf_widths.items():
                cws.column_dimensions[col_letter].width = width
            for r in range(2, cws.max_row + 1):
                max_lines = 1
                for col_idx, (col_letter, width) in enumerate(cf_widths.items(), start=1):
                    lines = estimate_lines(cws.cell(row=r, column=col_idx).value, width)
                    if lines > max_lines:
                        max_lines = lines
                cws.row_dimensions[r].height = max(26.0, min(110.0, max_lines * 14.5 + 8.0))

        # Create backup
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_file = BACKUP_DIR / f"applications-tracker-{ts}.xlsx"
        shutil.copy2(xlsx_path, backup_file)
        print(f"- Backup created at: {backup_file}")

        # Atomic write: save to .tmp first, then atomic rename
        tmp_file = xlsx_path.with_suffix(".xlsx.tmp")
        wb.save(tmp_file)
        os.replace(tmp_file, xlsx_path)
        print(f"- Workbook successfully saved (atomic write) to: {xlsx_path}")
    else:
        print("\n[DRY RUN] No files were modified.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync applications.yaml to applications-tracker.xlsx")
    parser.add_argument("--yaml", type=Path, default=DEFAULT_YAML, help="Path to applications.yaml")
    parser.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX, help="Path to applications-tracker.xlsx")
    parser.add_argument("--dry-run", action="store_true", help="Preview sync actions without writing")
    parser.add_argument("--check-cdle", action="store_true", help="Audit submitted applications for CDLE compliance")
    args = parser.parse_args()

    with open(args.yaml, "r", encoding="utf-8") as f:
        ycontent = yaml.safe_load(f)
    apps = ycontent.get("applications", [])

    if args.check_cdle:
        check_cdle_compliance(apps)
    else:
        check_cdle_compliance(apps)
        print()
        sync(args.yaml, args.xlsx, dry_run=args.dry_run)
