# SPDX-FileCopyrightText: 2026 Franklin E. Diaz <franklin@bitsmasher.net>
#
# SPDX-License-Identifier: MIT

ACLOCAL_AMFLAGS = -I aclocal/latex-m4

PAPER         = jetson-tev-cluster-whitepaper
TEX_SRC       = $(PAPER).tex
BIB_SRC       = mybib.bib
DATA_CSV      = results/task_completion_times.csv
PDF_OUT       = $(PAPER).pdf
LOG_OUT       = $(PAPER).log
PREVIEW_DIR   = build/preview

# Zero --shell-escape multi-pass compilation (per n0ctilucent/latex-tips)
LATEXMK_FLAGS = -pdf -file-line-error -interaction=nonstopmode -synctex=1

EXTRA_DIST = \
	$(TEX_SRC) \
	$(BIB_SRC) \
	$(DATA_CSV) \
	results/README.md \
	jetson-tev-cluster-whitepaper.md \
	EXPERIMENTS-AND-USE-CASES.md \
	llms.txt \
	CITATION.cff \
	examples \
	README.md \
	bootstrap.sh \
	aclocal/latex-m4

.PHONY: paper check-log preview watch sanitize-check clean-aux mrproper help

all-local: $(PDF_OUT)

pdf-local: $(PDF_OUT)

paper: $(PDF_OUT)

$(PDF_OUT): $(TEX_SRC) $(BIB_SRC) $(DATA_CSV)
	$(LATEXMK) $(LATEXMK_FLAGS) $(TEX_SRC)

html-local:
	@if [ -z "$(PANDOC)" ]; then \
		echo "Error: pandoc was not found during ./configure." >&2; \
		exit 1; \
	fi
	@mkdir -p build
	$(PANDOC) --standalone --mathjax --bibliography=$(BIB_SRC) $(PAPER).md -o build/$(PAPER).html
	@echo "Generated semantic HTML5 in build/$(PAPER).html"

sanitize-check:
	@echo "Checking $(TEX_SRC) for stray TODO/FIXME/XXX draft comments..."
	@if grep -niE '%.*\b(TODO|FIXME|XXX|HACK)\b' $(TEX_SRC); then \
		echo "Found stray draft comments above; review before public/arXiv release."; \
		exit 1; \
	else \
		echo "Clean source: no stray TODO/FIXME/XXX comments in $(TEX_SRC)."; \
	fi

check-log: $(PDF_OUT)
	@echo "Checking $(LOG_OUT) for warnings, overfull/underfull boxes, and errors..."
	@if [ -f "$(LOG_OUT)" ]; then \
		grep -E "Warning|Overfull|Underfull|Error" "$(LOG_OUT)" || echo "Clean log: no warnings or box overflows."; \
	else \
		echo "No $(LOG_OUT) found; run 'make paper' first."; \
	fi

preview: $(PDF_OUT)
	@if [ -z "$(PDFTOPPM)" ]; then \
		echo "Error: pdftoppm was not found during ./configure." >&2; \
		exit 1; \
	fi
	@mkdir -p $(PREVIEW_DIR)
	rm -f $(PREVIEW_DIR)/page-*.png
	$(PDFTOPPM) -png -r 150 $(PDF_OUT) $(PREVIEW_DIR)/page
	@echo "Rendered preview PNGs in $(PREVIEW_DIR)/"

watch:
	$(LATEXMK) -pvc $(LATEXMK_FLAGS) $(TEX_SRC)

clean-aux:
	$(LATEXMK) -c $(TEX_SRC)
	rm -f $(PAPER).bbl $(PAPER).blg $(PAPER).fdb_latexmk $(PAPER).fls $(PAPER).synctex.gz

clean-local: clean-aux
	rm -rf $(PREVIEW_DIR)

mrproper: clean-local
	$(LATEXMK) -C $(TEX_SRC)
	rm -rf build

maintainer-clean-local:
	rm -rf autom4te.cache aclocal.m4 config configure Makefile.in

help:
	@echo "Available targets:"
	@echo "  make / make paper    - Compile $(PDF_OUT) via latexmk (pdflatex + bibtex)"
	@echo "  make check-log       - Scan $(LOG_OUT) for warnings, overfull boxes, and errors"
	@echo "  make preview         - Render $(PDF_OUT) pages to 150 DPI PNGs in $(PREVIEW_DIR)/"
	@echo "  make html            - Export semantic HTML5 via pandoc (if installed)"
	@echo "  make sanitize-check  - Check $(TEX_SRC) for stray TODO/FIXME draft comments"
	@echo "  make watch           - Continuous compilation on save (latexmk -pvc)"
	@echo "  make clean-aux       - Remove LaTeX auxiliary files while keeping $(PDF_OUT)"
	@echo "  make clean           - Remove auxiliary files and preview images (keeps $(PDF_OUT))"
	@echo "  make mrproper        - Remove all build artifacts including $(PDF_OUT)"
