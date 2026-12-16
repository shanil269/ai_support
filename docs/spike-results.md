# Architecture spike results

Measured on 2026-12-16 on a local machine. The spike code is in `spikes/`; see
`spikes/README.md` to reproduce each result.

## Decision

- **Frontend: React with Vite.** Next.js static export failed the strict CSP.
- **API: FastAPI on Lambda with Mangum.** It runs in the SAM emulator and the
  docs endpoints can be turned off.
- **Retrieval: weighted hybrid** (lexical weight 0.3, semantic 1.0), with the weight
  tuned in the retrieval milestone on the development set only.
- **Hosted AWS check: pending.** Costs and account facts are not yet recorded, so
  nothing was deployed.

## Frontend under the strict CSP

Both apps were served with the production headers, including
`script-src 'self'; style-src 'self'; connect-src 'self' <api origin>`, and checked
in Chromium with Playwright.

| Check | Next.js 15.5 static export | Vite 6.4 + React 19 |
| --- | --- | --- |
| CSP violations (4 routes, load + refresh + navigation) | 68 | 0 |
| Inline `<script>` tags in `index.html` | 6 | 0 |
| Direct load and refresh, every route | 200 | 200 (SPA fallback) |
| Interactive counter works | No: page goes blank after hydration fails | Yes |
| Image loads | Yes | Yes |
| With experimental SRI | Same failures | n/a |

Of the 6 inline tags, 4 per page were reported as blocked script elements; the rest
of the 68 were blocked inline style attributes. Next.js puts its hydration data in
inline scripts, which `script-src 'self'`
blocks. Allowing them would need `'unsafe-inline'` or per-request nonces, and a
static export cannot add nonces. The plan required zero violations, so Vite wins.

Vite needs a single-page-app fallback: CloudFront serves `index.html` for unknown
paths (`infra/web.yaml`).

## FastAPI on Lambda

SAM CLI 1.175.0 local invoke, python3.13 on arm64, 512 MB.

| Request | Production | Development |
| --- | --- | --- |
| `GET /health` | 200 | 200 |
| `GET /docs`, `/redoc`, `/openapi.json` | 404 | 200 |
| Valid `POST /echo-length` | 200 | 200 |
| Invalid body | 400, generic message, input not echoed | 400 |

The build used Linux aarch64 wheels; the package is 9.5 MB. `sam validate --lint`
passes.

## Retrieval

Top-3 hits, with top-1 hits in brackets. Development questions: 3 per language.
Paraphrases: 12 per language, written for the spike, not taken from the held-out
set.

| Set | Language | Lexical | Semantic | Hybrid (RRF) | Hybrid, lexical weight 0.3 |
| --- | --- | --- | --- | --- | --- |
| Development | EN | 3/3 | 3/3 | 3/3 | 3/3 |
| Development | JA | 3/3 | 3/3 | 3/3 | 3/3 |
| Paraphrase | EN | 5/12 (1) | 11/12 (4) | 9/12 (3) | 11/12 (3) |
| Paraphrase | JA | 5/12 (4) | 12/12 (9) | 9/12 (5) | 11/12 (8) |

Lexical: BM25, with character bigrams for Japanese. Semantic:
multilingual-e5-small run locally. Hybrid: reciprocal rank fusion, k = 60.

Findings:

- Lexical search alone misses most paraphrases. Embeddings are needed.
- Plain fusion lets lexical noise pull good semantic hits down. Weighting lexical
  lower keeps semantic recall while keeping exact matches (order IDs, fee names).
- Similarity cannot detect "no source": unsupported questions scored 0.77–0.80,
  overlapping the lowest answerable score (0.795 EN, 0.806 JA). The "no matching
  source" answer must come from the model's checked source IDs, not a threshold.

## Infrastructure draft

`infra/web.yaml`, `infra/data.yaml`, and `infra/api.yaml` all pass
`sam validate --lint`. Nothing is deployed.

- web: private S3 bucket, CloudFront with origin access control, the CSP and other
  security headers, SPA fallback, hashed assets cached long and HTML not cached.
- data: one on-demand DynamoDB table with TTL.
- api: Lambda Function URL, reserved concurrency of at most 2, 7-day logs, CORS for
  the site origin only, and least-privilege access to the table, the app's own SSM
  path, and the two chosen models.
- Secrets and the live-mode flag are SSM parameters created by scripts, never in a
  template.

## Tooling note

Homebrew's SAM CLI failed with Python 3.15 (`No such command 'build'`, caused by a
missing libexpat symbol). Running a pinned SAM with Python 3.13 through `uvx`
works; the command is in `spikes/README.md`.
