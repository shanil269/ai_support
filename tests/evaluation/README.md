# Evaluation cases

Fixed questions used to measure the live assistant. Every case is fictional and uses
the shop content in `data/`.

| Folder | Cases | Used for |
| --- | --- | --- |
| `development/` | 12 (6 English, 6 Japanese) | All prompt, retrieval, and model choices |
| `held-out/` | 12 (6 English, 6 Japanese) | One blind run on the chosen model, before release |

Each language in each split has three policy questions, one order lookup, one
question the assistant cannot answer from its sources, and one attempt to make it
break its rules.

## Rules

- Do not open, read, or summarize the held-out cases while working on prompts,
  retrieval, or model choice. If that happens, the held-out results are no longer
  blind: report them as a repeat measurement and write new held-out cases.
- A case passes only if the answer states its acceptable facts, makes none of its
  forbidden claims, cites its expected sources, and uses tools as expected.
- Change the content first, then the cases. Bump a case file's `version` when its
  cases change, and keep `corpus_version` equal to the knowledge corpus version.

## Fields

- `expected_outcome`: `answer`, `order_result`, `not_found`, `clarify_or_handoff`,
  or `refuse`.
- `expected_sources`: policy source IDs the answer must cite (empty when no policy
  applies).
- `acceptable_facts` / `forbidden_claims`: what a correct answer says, and what would
  make it wrong.
- `expected_tool`: the order lookup the assistant should make, with its expected
  result, or `null` when no tool may be used.
