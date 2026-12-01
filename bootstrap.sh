#!/usr/bin/env bash
#
# SPDX-FileCopyrightText: 2026 Franklin E. Diaz <franklin@bitsmasher.net>
#
# SPDX-License-Identifier: MIT

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

for tool in autoconf automake aclocal autoreconf; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "Error: required autotools binary '$tool' not found in PATH." >&2
    exit 1
  fi
done

mkdir -p config aclocal/latex-m4

echo "Bootstrapping autotools (autoreconf -fi -I aclocal/latex-m4)..."
autoreconf -fi -I aclocal/latex-m4

echo "Running ./configure..."
./configure "$@"

echo "Done. Run 'make' (or 'make help') to build jetson-tev-cluster-whitepaper.pdf."
