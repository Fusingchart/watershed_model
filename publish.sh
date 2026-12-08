#!/usr/bin/env bash
# Build the report site and deploy it to Cloudflare Pages.
#   ./publish.sh        live: pull the Survey123 layers (feed.py), build as of today, deploy
#   ./publish.sh demo   demonstration: build from the April 13, 2026 exports in data/raw, deploy
# Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID; live mode also needs the feed.py settings
# (BACTERIA_LAYER_URL, CHEMISTRY_LAYER_URL, and ARCGIS_TOKEN or ARCGIS_USERNAME/ARCGIS_PASSWORD).
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-.venv/bin/python}
PROJECT=${CF_PAGES_PROJECT:-snoking-water-quality}

if [[ "${1:-live}" == demo ]]; then
  "$PY" build_site.py --as-of 2026-04-13 --demo --output site
else
  today=$(date -u +%F)
  "$PY" feed.py --out-dir data/raw
  "$PY" build_site.py --bacteria data/raw/bacteria_latest.csv --chemistry data/raw/chemistry_latest.csv \
    --snapshot-date "$today" --as-of "$today" --output site
fi
# functions/ (the password gate) is picked up from this directory.
npx -y wrangler@4 pages deploy site --project-name "$PROJECT" --branch main --commit-dirty=true
