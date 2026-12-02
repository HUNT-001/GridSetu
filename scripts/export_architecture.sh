#!/usr/bin/env bash
# Export the data, energy and money diagram in docs/ARCHITECTURE.md to PNG and PDF.
#
#   bash scripts/export_architecture.sh
#
# Needs Node (npx fetches @mermaid-js/mermaid-cli). Uses an installed Chrome if one is found,
# so Puppeteer does not download its own; set CHROME_PATH to choose one.
set -euo pipefail
cd "$(dirname "$0")/.."

SRC=docs/ARCHITECTURE.md
OUT=docs/images/architecture_flows
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

# the first ```mermaid block in the document
awk '/^```mermaid/{f=1; next} /^```/{if (f) exit} f' "$SRC" > "$TMP/architecture.mmd"
[ -s "$TMP/architecture.mmd" ] || { echo "no mermaid block in $SRC" >&2; exit 1; }

if [ -z "${CHROME_PATH:-}" ]; then
  for c in "/c/Program Files/Google/Chrome/Application/chrome.exe" \
           "/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" \
           /usr/bin/google-chrome /usr/bin/chromium /usr/bin/chromium-browser \
           "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
    [ -x "$c" ] && { CHROME_PATH="$c"; break; }
  done
fi
PUP=()
if [ -n "${CHROME_PATH:-}" ]; then
  exe="$CHROME_PATH"
  command -v cygpath > /dev/null && exe=$(cygpath -m "$CHROME_PATH")
  printf '{"executablePath": "%s"}\n' "$exe" > "$TMP/puppeteer.json"
  PUP=(-p "$TMP/puppeteer.json")
fi

cat > "$TMP/config.json" <<'EOF'
{"theme": "default", "flowchart": {"curve": "basis", "nodeSpacing": 40, "rankSpacing": 70, "htmlLabels": true},
 "themeVariables": {"fontFamily": "Inter, Segoe UI, Arial, sans-serif", "fontSize": "15px"}}
EOF

MMDC=(npx -y @mermaid-js/mermaid-cli@11)
"${MMDC[@]}" "${PUP[@]}" -c "$TMP/config.json" -i "$TMP/architecture.mmd" -o "$OUT.png" -b white -w 2200 -s 2
"${MMDC[@]}" "${PUP[@]}" -c "$TMP/config.json" -i "$TMP/architecture.mmd" -o "$OUT.pdf" -b white --pdfFit
echo "wrote $OUT.png and $OUT.pdf"
