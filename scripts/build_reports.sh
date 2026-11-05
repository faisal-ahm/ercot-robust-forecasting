#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ "$#" -gt 0 ]; then
  case "$1" in
    20[0-9][0-9]-[01][0-9]) files=("$ROOT/reports/monthly/$1"_progress_report.tex) ;;
    *) echo "Usage: $0 [YYYY-MM]" >&2; exit 2 ;;
  esac
else
  files=("$ROOT"/reports/monthly/*_progress_report.tex)
fi
for tex in "${files[@]}"; do
  [ -f "$tex" ] || { echo "Report source missing: $tex" >&2; exit 1; }
  (
    cd "$(dirname "$tex")"
    base="$(basename "$tex")"
    if command -v latexmk >/dev/null 2>&1; then
      latexmk -pdf -interaction=nonstopmode -halt-on-error "$base"
    else
      pdflatex -interaction=nonstopmode -halt-on-error "$base"
      pdflatex -interaction=nonstopmode -halt-on-error "$base"
    fi
    stem="${base%.tex}"
    rm -f "$stem.aux" "$stem.log" "$stem.out" "$stem.toc" "$stem.fls" "$stem.fdb_latexmk"
  )
done
