#!/bin/sh
# Regenerates the API schema and the web types, then fails if either differs from
# the committed files (contract drift).
set -eu
cd "$(dirname "$0")/.."
(cd apps/api && uv run --frozen python scripts/export_openapi.py >/dev/null)
(cd apps/web && npm run --silent gen:api >/dev/null 2>&1)
git diff --exit-code -- contracts/openapi.json apps/web/src/api/schema.d.ts
echo "Contracts match the committed files."
