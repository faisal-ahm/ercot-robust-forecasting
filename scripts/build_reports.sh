#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

for tex in "$ROOT"/reports/monthly/*.tex; do
  [ -e "$tex" ] || continue
  dir="$(dirname "$tex")"
  base="$(basename "$tex")"
  (
    cd "$dir"
    if command -v latexmk >/dev/null 2>&1; then
      latexmk -pdf -interaction=nonstopmode -halt-on-error "$base"
    else
      pdflatex -interaction=nonstopmode -halt-on-error "$base"
      pdflatex -interaction=nonstopmode -halt-on-error "$base"
    fi
    rm -f ./*.aux ./*.log ./*.out ./*.toc ./*.fls ./*.fdb_latexmk
  )
done
