#!/bin/sh
# Points this clone at the repository hooks. Changes only this repository's config.
set -eu
cd "$(git rev-parse --show-toplevel)"
git config --local core.hooksPath .githooks
chmod +x .githooks/*
command -v gitleaks >/dev/null 2>&1 || echo "Install gitleaks before committing: brew install gitleaks" >&2
echo "Hooks installed from .githooks/"
