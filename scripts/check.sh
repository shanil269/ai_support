#!/bin/sh
# Local fallback for CI: runs every check the workflow runs. Never calls a paid model.
set -eu
cd "$(dirname "$0")/.."
echo "== content"; python3 -m unittest discover -s tests -p 'test_*.py'
echo "== api"
(cd apps/api && uv sync --frozen -q && uv run ruff check . && uv run ruff format --check . \
  && uv run mypy && uv run pytest -q && uv run pip-audit --strict --progress-spinner off)
echo "== index"; (cd apps/api && uv run python ../../scripts/build_index.py --check)
echo "== contracts"; scripts/check-contracts.sh
echo "== web"
(cd apps/web && npm ci --no-fund --no-audit && npm audit --audit-level=low && npm run lint \
  && npm run typecheck && npm test && npm run build && npm run check:bundle \
  && npm run build:e2e && npx playwright test)
echo "== secrets"; gitleaks git --redact --no-banner; gitleaks dir --redact --no-banner apps/web/dist
echo "== infra"; uvx --from cfn-lint==1.63.0 cfn-lint infra/*.yaml
echo "All checks passed."
