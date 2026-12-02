#!/usr/bin/env python3
"""
Stage 4 — Deterministic HTML-to-PDF Compilation & Hard Page-Count Assertion.

Compiles print-engineered HTML5/CSS documents (resumes, cover letters) via headless
Chromium (`--headless=new --no-pdf-header-footer --print-to-pdf`) and enforces a
hard post-compilation page-count gate using `pypdf` so multi-page overflows fail fast.

Usage:
    python3 build_verified_pdf.py input.html output.pdf [--expected-pages 1]
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import pypdf


def find_chrome_binary() -> str:
    for candidate in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(candidate)
        if found:
            return found
    raise FileNotFoundError(
        "No headless Chromium binary found in PATH (tried: google-chrome, chromium, chromium-browser)."
    )


def compile_and_verify(html_path: Path, pdf_path: Path, expected_pages: int = 1) -> int:
    if not html_path.is_file():
        raise FileNotFoundError(f"Input HTML not found: {html_path}")

    chrome = find_chrome_binary()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path.resolve()}",
        str(html_path.resolve()),
    ]
    subprocess.run(cmd, check=True)

    reader = pypdf.PdfReader(str(pdf_path))
    actual_pages = len(reader.pages)
    print(f"[INFO] Compiled {pdf_path.name}: {actual_pages} page(s)")

    if actual_pages != expected_pages:
        raise AssertionError(
            f"Page-budget gate FAILED for {pdf_path.name}: expected {expected_pages} page(s), got {actual_pages}."
        )

    print(f"[PASS] Verified {pdf_path.name} is strictly {expected_pages} page(s).")
    return actual_pages


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic HTML5/CSS -> headless Chromium PDF builder with pypdf page-count assertion."
    )
    parser.add_argument("html_input", type=Path, help="Path to print-styled HTML5 document")
    parser.add_argument("pdf_output", type=Path, help="Destination PDF path")
    parser.add_argument(
        "--expected-pages",
        type=int,
        default=1,
        help="Strict required page count (default: 1)",
    )
    args = parser.parse_args()

    try:
        compile_and_verify(args.html_input, args.pdf_output, args.expected_pages)
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
