# CLAUDE.md

Instructions for AI coding agents working in this repository. Read before changing code.
Human-facing docs live in `docs/`; this file only states rules and commands.

PDF Insight: upload a PDF → backend extracts text (PyMuPDF, Tesseract OCR for scans) →
Gemini returns structured JSON → code validates and grounds it → React UI shows it.
Contract and requirements come from the recruitment brief (`docs/REQUIREMENTS.md`).

## Commands

Run the checks for every side you touched before saying a change is done.

```bash
# backend (Python 3.14, uv)
cd backend
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy app tests
uv run pytest -q
uv run uvicorn app.main:app --port 8000   # needs backend/.env (copy .env.example)

# frontend (Node 26, React 19, Vite)
cd frontend
npm ci
npm run lint        # eslint --max-warnings 0 + prettier --check
npm run typecheck
npm test
npm run build
```

Tests run without network: Gemini and OCR are faked. Real-Tesseract tests are skipped when
Tesseract is not installed; CI installs it.

## Backend architecture (rules, not suggestions)

```
backend/app/
  domain/    schema (Pydantic), errors, iso_codes, sentences, language, grounding, document
  services/  ports.py (Protocols), analysis.py, passes.py, structured.py,
             postprocessing.py, prompts.py, chunking.py
  adapters/  gemini.py, resilience.py, ocr.py (OcrEngine), tesseract.py, pdf_reader.py
  api/       routes.py, security.py, errors.py
  main.py    composition root: create_app(settings, generator_factory, ocr)
```

- `domain` imports only `domain`, the standard library and Pydantic. No I/O.
- `services` never imports `google`, `fastapi`, `pymupdf` or anything from `adapters`/`api`.
  It talks to the outside world only through the Protocols in `services/ports.py`.
- `adapters` implement the ports and translate vendor errors (e.g. `genai` `APIError` →
  `LlmCallError`). Nothing outside `adapters` catches vendor exceptions.
- `api` imports `services` and `domain`, never `adapters`.
- Only `main.py` wires concrete adapters. Tests inject fakes through `create_app(...)`;
  do not use `monkeypatch` to replace dependencies (patching a module constant, such as a
  size limit, is fine).
- Domain models are `frozen=True`. Change them with `model_copy(update=...)`.
- Post-processing steps in `PIPELINE` are functions `(analysis, ctx) -> analysis`; their order
  matters (ungrounded dates are dropped before the 25-item limit). Every step has its own test.
- `passes.py`: `single_pass` or `map_reduce`, chosen by one `if` in `analysis.py`. A fragment
  that misses the map deadline is skipped with a warning (partial result, not `AI_TIMEOUT`).
- Before adding a pattern or abstraction, check `docs/DESIGN.md` → "Czego świadomie nie ma".
  The task is one endpoint and one screen; prefer a function over a class.

## Frontend architecture

```
frontend/src/
  api/client.ts          XHR client, maps every failure to ApiError, validates with Zod
  state/analysisMachine  discriminated union + pure reducer (no impossible states)
  hooks/                 useAnalysis (client injected), useHistory
  lib/                   schema (Zod), sentences, isoCodes, history repository, messages
  components/            views only; no fetch, no localStorage
```

- `App.tsx` only composes hooks and views.
- All user-facing text is Polish and lives in `lib/messages.ts`.
- Never use `dangerouslySetInnerHTML`; model output is rendered as text.

## The result contract

- Defined twice: Pydantic `backend/app/domain/schema.py` and Zod `frontend/src/lib/schema.ts`.
  **Change both in the same commit.** Both are tested against `shared/fixtures/{valid,invalid}`;
  add a fixture for every new rule.
- Missing information is `null` or `[]`. The model must not guess. Dates are ISO 8601,
  currencies ISO 4217, languages ISO 639-1. Summary has 3–5 sentences (counted by
  `sentences.py` / `sentences.ts`; both test suites use the same example texts, so a change to
  one counter must be mirrored in the other).
- The code, not the model, has the last word: amounts not found in the source text get a
  warning, dates not found in the text are dropped, amounts and dates are capped at 25 items each
  (`MAX_ITEMS`).

## Working with the prompt (`services/prompts.py`)

- Document text is always wrapped in a random boundary tag and treated as data. Never put
  document content into the system prompt.
- Examples in the prompt must be generic. **Never copy wording, names or amounts from the
  brief's test PDF** into the prompt — it overfits and was already flagged in review.
- One deliberate exception, kept after a measurement: the rules that put amounts changed by
  annexes first and drop share capital first when there are more than 25 amounts. They target
  a common Polish contract layout, not one file's wording; a generalised version lowered
  "other amounts" from 86% to 73% (`docs/QUALITY.md`). Change them only with a broader
  document set than the single test PDF.
- A prompt change is accepted only with a measurement: from `backend/`, run
  `uv run python ../scripts/quality/evaluate.py <test.pdf> http://localhost:8000 3` before and
  after, and record the result in `docs/QUALITY.md`. Revert changes that make the metrics worse.
- Fallback model runs only on provider errors (404, 429, 500, 503), never after a timeout:
  it is slower and would not fit the 28 s deadline. Keep it that way.
- Model: `gemini-3.5-flash-lite` with `thinking_level=minimal`. Stronger models were measured
  and do not fit the 30 s requirement (see `docs/QUALITY.md`). Do not switch models without a
  new measurement.

## Hard limits (from the brief; do not loosen without asking)

| Limit | Value | Where |
|---|---|---|
| Whole request, incl. OCR and every LLM call | 28 s (brief: result < 30 s) | `config.total_timeout_s` |
| One LLM call | 20 s | `config.llm_call_timeout_s` |
| File size / pages / text | 10 MB / 150 pages / 200 000 chars | `config.py` |
| OCR | 10 pages, 12 s | `config.py` |
| Items per list | 25 | `postprocessing.MAX_ITEMS` |
| Rate limits | 5/min and 30/day per IP, 200/day global | `config.py` |

## Code standards

- Python: mypy `strict` with `disallow_any_explicit`; ruff rules in `pyproject.toml`
  (incl. `T20`: no `print`). TypeScript: `strict`, ESLint forbids `any` and `console`.
  Do not add `# type: ignore`, `eslint-disable` or `noqa` to silence a real problem; the few
  existing `noqa` comments are deliberate and explained inline.
- Every bug fix comes with a regression test that fails without the fix.
- Conventional Commits (`feat`, `fix`, `refactor`, `test`, `docs`, `build`, `ci`), one logical
  change per commit, English subject, body explains *why*. End every commit with the
  `Co-Authored-By` line given by the session.
- Docs must match the code. If a change makes a statement in `README.md` or `docs/*.md` false,
  fix the doc in the same change.

## Security (non-negotiable)

- The Gemini API key exists only in GCP Secret Manager and in the local, git-ignored
  `backend/.env`. Never print it, log it, commit it or send it to the frontend. Never read
  `backend/.env` aloud in output.
- Never commit `.env`; `.env.example` holds names only. gitleaks runs in CI.
- Do not run `git push`, change GitHub settings or touch GCP (IAM, Cloud Run, secrets)
  without the user's explicit approval in the current conversation.
- Production API has a small daily budget. Do not send files to `/api/analyze` in loops;
  use the local server (`RATE_LIMIT_PER_IP="100/minute"`) for repeated measurements.

## Where to look

- Requirements and acceptance criteria: `docs/REQUIREMENTS.md`
- Architecture, data flow, error codes: `docs/ARCHITECTURE.md`
- Layers and patterns, and what is deliberately absent: `docs/DESIGN.md`
- Threat model and probe results: `docs/SECURITY.md` (`scripts/security/`)
- AI answer quality and how it is measured: `docs/QUALITY.md` (`scripts/quality/`)
- Edge cases: `docs/EDGE_CASES.md` (`scripts/edge_cases/`)
- Deployment and IAM: `docs/DEPLOYMENT.md`
