# Spikes

Throwaway experiments from the architecture spike. They test assumptions before the
real app is built; nothing here ships. Results are in `docs/spike-results.md`.

| Folder | Question |
| --- | --- |
| `csp-harness/` | Does a static build work under the strict production CSP? Serves a build with the production headers and drives it with headless Chromium. |
| `nextjs-csp/` | Next.js static export under that CSP (with and without experimental SRI). |
| `vite-csp/` | Plain React + Vite under the same CSP. |
| `lambda-api/` | FastAPI packaged for Lambda (Python 3.13, arm64) with the Mangum adapter, run in the SAM local emulator with Function URL events. |
| `retrieval/` | Lexical-only vs hybrid retrieval with a free local multilingual embedding model, on the development questions plus spike-only paraphrases. Results: `retrieval/results.json`. |

Reproduce (Node 24):

```sh
(cd spikes/csp-harness && npm install && npx playwright install chromium)
(cd spikes/nextjs-csp && npm install && npx next build)
(cd spikes/vite-csp && npm install && npx vite build)
node spikes/csp-harness/serve.mjs spikes/nextjs-csp/out 4310 &
node spikes/csp-harness/check.mjs http://127.0.0.1:4310 / /about/ /sources/en/damage/ /sources/ja/damage/
node spikes/csp-harness/serve.mjs spikes/vite-csp/dist 4311 --spa &
node spikes/csp-harness/check.mjs http://127.0.0.1:4311 / /about/ /sources/en/damage/ /sources/ja/damage/
```

Retrieval (Python 3.13 via uv; downloads about 1 GB of PyTorch and the model, outside Git):

```sh
cd spikes/retrieval && uv sync && uv run python compare.py > results.json
```

Lambda packaging (Docker running). Homebrew's SAM CLI 1.175 fails to load on this
machine (its Python 3.15 has a broken `pyexpat`), so run SAM CLI through uv; the build
also needs a `python3.13` on `PATH`:

```sh
cd spikes/lambda-api
uvx --python 3.13 --from aws-sam-cli==1.175.0 sam build
uvx --python 3.13 --from aws-sam-cli==1.175.0 sam local invoke ApiFunction -e events/health.json
uvx --python 3.13 --from aws-sam-cli==1.175.0 sam local invoke ApiFunction -e events/docs.json --parameter-overrides AppEnv=development
```
