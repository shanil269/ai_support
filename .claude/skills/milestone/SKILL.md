---
name: milestone
description: Run or resume one AI Support Assistant milestone from the local plan folder - read the master plan and the milestone file, execute its steps in order, run its verification for real, then update the status table, evidence, and project memory. Use this whenever the user says start, continue, resume, or finish a milestone, names a phase like "repository", "cost worksheet", "requirements", "content", "spike", "sample UI", "backend", "access", "caps", "retrieval", "live AI", "quality", "release", "portfolio", or "operations", or asks what the next milestone or plan status is.
argument-hint: [milestone number 00-10]
---

# Milestone workflow

The plan is the source of truth for this app. It lives in `plan/`, which is ignored
by Git on purpose: it exists on the owner's machine but never in a clone. Never copy
plan text into committed files; summarize in `docs/` only when the plan says so.

## 1. Load context

Read, in this order:

- `../memory/instructions.md`, `../memory/decisions.md`, `../memory/progress.md`
  (shared rules for every project)
- `../memory/ai_support/instructions.md`, `decisions.md`, `progress.md`
  (this project's rules, decisions, and status)
- `plan/master-plan.md` - the execution-order table, sections 10 (cost) and 11
  (security), and the open questions
- `plan/NN-*.md` for the requested milestone

If no number was given, pick the first row in the master plan table whose status is
not complete, and say which one you chose.

## 2. Check readiness

Each milestone file lists prerequisites and a handoff from the previous one. Confirm
the previous milestone's completion gate is met before starting. If it is not, report
the gap and ask whether to proceed anyway; skipping a gate silently makes later
milestones unreliable.

Money and AWS rules:

- Any call to Bedrock, whether a client turn, an evaluation run, a smoke test, or
  an embedding build, needs the cost reservation from master plan section 10 first,
  inside the approved USD 1/month model budget. Without it, do the non-paid steps and
  stop.
- Do not deploy anything to AWS until `../memory/ai_support/decisions.md` records
  the owner's account details and their approval of the cost. Use only the owner's
  personal account, and check the account ID and region before any change.
- Security rules (section 11) beat speed, cost, and features.

## 3. Execute the steps in order

Work in small typed branches, one independent change per branch, using the
`work-branch` skill. Follow the milestone's ordered steps. When a step is unclear
or conflicts with the master plan, the master plan wins; note the conflict.
Use the `content` skill for fictional shop content, samples, and evaluation cases.

## 4. Verify for real

Run every check the milestone lists and paste the actual output. Never report a check
as passed without executing it. If a check cannot be run here (for example it needs
an AWS login, a browser sign-in, or a deployed stack), say so and mark it as not
verified.

## 5. Record the outcome

Update, in this order:

1. The milestone file: status, evidence (commands run, results, commit hashes), and
   open issues.
2. `plan/master-plan.md`: the status cell in the execution-order table and one dated
   line in the progress log.
3. `../memory/ai_support/progress.md`: current status, open issues, next steps.
4. `../memory/ai_support/decisions.md`: any decision made during the work, with its
   reason. Mark superseded decisions instead of deleting them.

Mark a milestone complete only when every completion-gate item has evidence.
A partly done milestone stays "In progress" with the remaining items listed.

## 6. Report

Reply in short simple English: what was done, what was verified with real output,
what is still open, and the recommended next step with its reason.
