# Agent instructions

## Context

- The private plan is in `plan/` (ignored by Git). Project memory is outside this
  repository in `../memory/` (shared rules) and `../memory/ai_support/` (this
  project). Read them before working; never commit or copy them into the repository.
- Work milestone by milestone with the `milestone` skill. Make every change with the
  `work-branch` skill, and review commits with the `milestone-reviewer` agent before
  handing over the push command. Never push; the owner does.
- Content, sample orders, prepared samples, and evaluation cases follow the `content`
  skill: fictional data only, and held-out evaluation cases stay unread while tuning.

## Security (top priority)

Security beats speed, cost, and features.

- No secrets anywhere in the repository, its history, build output, logs, or
  screenshots: no AWS access keys (local work uses short-lived SSO credentials),
  no signing keys, no invite codes or client labels. Secrets live only in SSM
  Parameter Store and are read at runtime.
- Keep AWS account IDs, ARNs, and resource names out of committed files where
  possible.
- Only `.env.example` is committed, with names and no values.
- The pre-commit hook runs gitleaks and blocks private paths. Never bypass hooks with
  `--no-verify`. If a secret is ever committed, rotate it first, then clean history.
- Every paid model call needs the cost reservation and budget check first. CI never
  calls a paid model.

## Git hooks

Hooks live in `.githooks/`. After cloning, run `scripts/install-hooks.sh` once. The
hooks need gitleaks (`brew install gitleaks`).

## Impeccable design skill

The Impeccable skill is installed in `.claude/skills/impeccable/` (vendored; update
with `npx impeccable update`, never edit by hand). Its engine binary is not committed;
the launcher downloads a checksum-verified copy.

- This project's design context (`PRODUCT.md`, `DESIGN.md`) does not exist yet; it is
  written for this app during the frontend spike or sample UI. Do not copy another
  project's design files.
- Once `DESIGN.md` exists, do not let Impeccable rewrite it (`/impeccable document`,
  `/impeccable extract`) unless the owner asks for it in that moment.
- Do not use `/impeccable live` unless the owner asks. `.claude/settings.json` sets
  `IMPECCABLE_LIVE_COPY_AGENT=chat`, so live mode never launches an agent with
  permission checks turned off. Keep that setting.
- Its hooks are configured in the local, untracked `.claude/settings.local.json`.
- Findings from the design hook or `npx impeccable detect` are advice. Fix real
  issues.

## Browser checks (playwright-cli)

The `playwright-cli` skill in `.claude/skills/playwright-cli/` is for UI, keyboard,
and accessibility checks in a real browser. Playwright is not installed yet; it is
added with the app scaffold.

- Once installed, run it as `npx playwright cli <command>`, headless by default. Do
  not add the Playwright MCP as well; it overlaps.
- Limit the browser to the local dev server origins in a Playwright CLI config, and
  keep the profile in memory. If a page needs another origin, add only that origin
  and say so.
- Output goes to `.playwright-cli/`, which is gitignored. Close the browser when done.
- Never open pages, consoles, or screenshots that show tokens, invite codes, or AWS
  account details.
- The skill copy is vendored. After a Playwright upgrade, refresh it with
  `npx playwright cli install --skills`.
- Do not run `npx playwright install` (browser downloads) or page `eval` /
  `run-code` unless the owner asks or the task needs it.
