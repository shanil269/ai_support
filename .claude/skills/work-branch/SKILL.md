---
name: work-branch
description: Make a change in the ai_support repository the way its policy expects - typed work branch from fresh main, repository-local identity, hook and secret checks, English Conventional Commit subject with a Milestone trailer, review by the milestone-reviewer agent, no push. Use this whenever the user asks to commit, branch, "make a PR", fix or add something in this repo, or asks why a hook failed, even if they do not mention branches or commits.
argument-hint: [type/short-name] [what to change]
---

# Work branch workflow

This repository enforces its rules with local hooks in `.githooks/` (pre-commit:
branch guard, private-path block, gitleaks; commit-msg: subject format, Milestone
trailer, no AI attribution). Following them from the start avoids rejected commits.

## Before touching files

1. Confirm the repository-local identity: `git config --local user.name` and
   `git config --local user.email` must both be set, and the email must be a GitHub
   `users.noreply.github.com` address. If not, stop and tell the user; the identity is
   local on purpose so office settings never leak into this repository. Never change
   global Git settings.
2. Confirm the hooks are active: `git config --local core.hooksPath` prints
   `.githooks`. If not, run `scripts/install-hooks.sh`. gitleaks must be installed.
3. Start from fresh `main`. The pre-commit hook rejects commits on `main`.

```sh
git switch main
git pull --ff-only   # only once a remote exists
git switch -c <type>/<short-name>
```

Branch names are `type/lowercase-words-with-hyphens`. Allowed types:
feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert.
Example: `feat/damaged-item-scenario`, `fix/session-expiry`.

## Make the change

Keep one independent change per branch so squash merges stay readable.
Never stage `plan/`, `.env*` files (except `.env.example`), keys, AWS config,
`samconfig.toml`, `.claude/settings.local.json`, invite codes, or real customer data;
the hook blocks the paths, but the rest is on you. Only fictional data belongs in Git.

## Check before committing

Run what applies, and report real output, not a summary of what should happen:

```sh
git diff --check
gitleaks git --redact --no-banner                    # full history
python3 -m unittest discover -s tests -p 'test_*.py' # content cross-check
```

As the app grows, also run the checks that exist: frontend lint, typecheck, tests,
and build; Python lint, typecheck, and unit tests; contract and offline E2E tests;
infrastructure validation. Never run a check that calls a paid model unless the
milestone allows it and the cost reservation is in place.

## Commit

Stage specific files, not `git add .`. Write commit messages in English. The subject
format is `type(scope): description`, scope optional, 72 characters max, imperative
mood. Put the reason in the body. Never add `Co-Authored-By` or other AI attribution
lines. Never bypass hooks with `--no-verify`; if a hook fails, fix the cause.

End the body with a `Milestone:` trailer so the review knows what to compare against:
`Milestone: 03` for plan milestone 03, or `Milestone: none - <instruction>` for work
the user asked for directly. The commit-msg hook rejects a missing trailer.

```sh
git add <files>
git commit -m "feat(web): add the language toggle" -m "Why: ..." -m "Milestone: 03"
```

## Review before hand-over

Launch the `milestone-reviewer` agent with the base and head hashes. Fix any FAIL
findings with a new commit and review again. Record the returned JSON verdict in the
milestone file's evidence section. Record only verdicts the agent actually returned;
amending a commit means reviewing again.

## Hand over, do not push

Pushing and opening the PR are the user's actions. Print the push command and stop:

```sh
git push -u origin <type>/<short-name>
```

Then tell the user to open the PR in Brave while signed in to their personal GitHub
account. The `gh` CLI is logged in to the office account, so never use `gh` here and
never run `gh auth switch`. The PR title becomes the squash commit message, so it
must follow the subject format.

## After the work

Add one line to `../memory/ai_support/progress.md` with the commit hash, branch, and
the next step. End the reply with the recommended next step and why, in short simple
English.
