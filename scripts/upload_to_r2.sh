#!/usr/bin/env bash
# Upload normalized COA LGU CSVs, SQLite database, and audit JSON manifests to Cloudflare R2.
#
# Usage:
#   export CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=...
#   R2_BUCKET="audits" ./scripts/upload_to_r2.sh [--include-archive]
#
# Requires: npx wrangler (with CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID in env)

set -euo pipefail

R2_BUCKET="${R2_BUCKET:-audits}"
R2_PREFIX="${R2_PREFIX:-}"
INCLUDE_ARCHIVE=false
if [[ "${1:-}" == "--include-archive" ]]; then
  INCLUDE_ARCHIVE=true
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

prefix_path() {
  if [[ -n "${R2_PREFIX}" ]]; then
    echo "${R2_PREFIX%/}/$1"
  else
    echo "$1"
  fi
}

echo "Preparing R2 bucket: ${R2_BUCKET}"
npx --yes wrangler r2 bucket create "${R2_BUCKET}" >/dev/null 2>&1 || true

echo "1/3 Uploading normalized CSV exports..."
for f in "${ROOT_DIR}"/data/*.csv; do
  [[ -e "$f" ]] || continue
  base="$(basename "$f")"
  key="$(prefix_path "csv/${base}")"
  echo "  -> r2://${R2_BUCKET}/${key}"
  npx --yes wrangler r2 object put "${R2_BUCKET}/${key}" \
    --file "$f" \
    --content-type "text/csv; charset=utf-8" \
    --remote
done

echo "2/3 Uploading SQLite data warehouse..."
if [[ -f "${ROOT_DIR}/data/lgu_financials.sqlite" ]]; then
  key="$(prefix_path "sqlite/lgu_financials.sqlite")"
  echo "  -> r2://${R2_BUCKET}/${key}"
  npx --yes wrangler r2 object put "${R2_BUCKET}/${key}" \
    --file "${ROOT_DIR}/data/lgu_financials.sqlite" \
    --content-type "application/vnd.sqlite3" \
    --remote
fi

echo "3/3 Uploading audit & verification JSON manifests..."
for f in "${ROOT_DIR}"/data/*.json; do
  [[ -e "$f" ]] || continue
  base="$(basename "$f")"
  key="$(prefix_path "manifests/${base}")"
  echo "  -> r2://${R2_BUCKET}/${key}"
  npx --yes wrangler r2 object put "${R2_BUCKET}/${key}" \
    --file "$f" \
    --content-type "application/json; charset=utf-8" \
    --remote
done

if [[ "${INCLUDE_ARCHIVE}" == "true" && -f "${ROOT_DIR}/COA_LGU_AFR_2002-2025.zip" ]]; then
  key="$(prefix_path "archive/COA_LGU_AFR_2002-2025.zip")"
  echo "4/4 Uploading source PDF archive (317 MB) -> r2://${R2_BUCKET}/${key}"
  npx --yes wrangler r2 object put "${R2_BUCKET}/${key}" \
    --file "${ROOT_DIR}/COA_LGU_AFR_2002-2025.zip" \
    --content-type "application/zip" \
    --remote
fi

echo "Done! All selected assets uploaded to r2://${R2_BUCKET}/${R2_PREFIX:+${R2_PREFIX%/}/}"
