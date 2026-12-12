#!/bin/sh
# From any checkout with Tectonic installed and the standard TeX bundle available.
set -eu
cd "$(dirname "$0")/.."
mkdir -p .work output/pdf
out=$(mktemp -d .work/manuscript.XXXXXX)
cp paper/main.tex "$out/main.tex"
(cd "$out" && tectonic --keep-logs main.tex)
if grep -E 'Overfull|undefined references|Citation .* undefined' "$out/main.log"; then
    exit 1
fi
cp "$out/main.pdf" output/pdf/paper.pdf
