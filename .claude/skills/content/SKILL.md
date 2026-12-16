---
name: content
description: Write, extend, or check the fictional shop content of the AI Support Assistant - EN/JA policy passages in data/knowledge, sample orders in data/orders, prepared or recorded samples in data/samples, and the 24 evaluation cases in tests/evaluation (development and held-out kept apart) - and rebuild the retrieval index. Use when the user asks to add, change, translate, or review a policy, an order, a sample answer, a demo script, or an evaluation case, or when a content cross-check fails.
---

# Content workflow

Everything the assistant knows, every order it can look up, and every case it is
measured on is fictional content in this repository. The content is the product's
ground truth, so keep it consistent, labeled, and free of real data.

## Where things live

- `data/knowledge/`: versioned policy passages, one per topic and language. Each has
  a `source_id`, `topic_id`, `language` (`en` or `ja`), `title`, `body`, `version`,
  and a source-view link. Topics come in pairs: each English passage has a
  Japanese passage stating identical facts.
- `data/orders/`: fictional orders with sample verification codes.
- `data/samples/`: demo scripts and their answers, in both languages.
- `tests/evaluation/`: development cases and, in their own folder, held-out cases.

The exact topic list, order states, case mix, and file format are set by the private
plan (milestone 01) and the data contract; read them there, do not restate them here.

## Rules

- Fictional only. Invented shop, people, addresses, order numbers, and codes. No real
  names, emails, phone numbers, addresses, or companies, not even redacted. Label
  policies as fictional.
- Matched languages: a fact change in one language is a change in both. Check EN and
  JA side by side, and ask the owner to review Japanese text before it is final.
- No contradictions between topics. If two passages disagree, fix the content, not
  the prompt.
- Bump a passage's `version` whenever its facts change, and rebuild the index.
- Label hand-written sample answers "prepared". The label "recorded" is earned only
  by an answer saved from an actual model run together with its model ID, prompt
  version, and run date. To change a recorded answer, run it again; never hand-edit.
- Held-out evaluation cases are closed: do not open, quote, or summarize them while
  writing prompts, tuning retrieval, or choosing a model, and never copy their facts
  into prompts or development cases. They run once, on the chosen model, in the
  quality milestone. If anyone tunes against them, the old cases are spent:
  call any rerun a repeat measurement, not a blind result, and write new held-out
  cases.
- Every evaluation case states what a good answer must cite, which facts it may
  contain, which claims would make it wrong, and how tools should behave.
- Policies are data, not instructions. Injection attempts belong in evaluation cases,
  never inside knowledge passages.

## Index and embeddings

Rebuild the retrieval index and passage embeddings only with the project scripts in
`scripts/`, never by hand. Embedding vectors are committed so live turns need only one
query embedding. A Bedrock embedding build costs money: it needs the cost reservation
and budget check from the plan first, and it stops if too little budget would be left
for clients that month. A free local model may be used for spike comparisons.

No index or embedding script exists yet; its commands are added here in milestone 06.

## Check

Run the content cross-check and report its real output:

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
```

It checks, with the standard library only:

- policies: 12 topics in both languages, field format, and the same numbers in each
  EN/JA pair (fees, days, dates);
- orders: totals and shipping fees, ship and delivery dates against the processing,
  delivery, and delay policies;
- demo scripts: real source IDs and order lookups, matching EN/JA numbers and
  actions, and a ticket only after the user confirms;
- evaluation set: 24 cases with the required mix, real references, and held-out
  questions not reused (structure only);
- interface copy: identical keys and matching numbers in both languages;
- privacy: no email addresses, phone numbers, postal codes, or links in `data/` or
  `tests/evaluation/`.

When a policy fact changes, update the constants at the top of `tests/test_content.py`,
the affected orders, scripts, and cases, and bump the versions.

The tests cannot judge Japanese quality. The owner reviews Japanese text before it is
final.
