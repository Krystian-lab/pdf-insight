# PDF Insight

Aplikacja webowa, która wczytuje PDF, tworzy jego krótkie podsumowanie i zamienia treść w uporządkowane dane JSON.

**Demo:** https://krystian-lab.github.io/pdf-insight/ · **Repozytorium:** https://github.com/Krystian-lab/pdf-insight

![PDF Insight — wynik analizy umowy testowej (motyw ciemny)](docs/screenshot.jpg)

## Co potrafi

| | Funkcja |
|---|---|
| F-01 | Drag & drop i wybór pliku; tylko PDF (MIME + sygnatura `%PDF-`), maks. 10 MB — sprawdzane w przeglądarce **i** na serwerze |
| F-02 | Ekstrakcja tekstu z warstwy tekstowej (PyMuPDF) |
| F-03 | Podsumowanie 3–5 zdań w języku dokumentu |
| F-04 | Wynik zgodny ze schematem, walidowany na backendzie (Pydantic) i ponownie przed wyświetleniem (Zod); zła odpowiedź AI → 1 ponowna próba → komunikat błędu |
| F-05 | Czytelne karty wyników, podgląd JSON, pobieranie `.json` |
| F-06 | Stany: pusty, ładowanie (wysyłanie z postępem → analiza z licznikiem), błąd z „Spróbuj ponownie" |
| F-07 | Frontend na GitHub Pages, backend na Google Cloud Run |
| F-08 | Długie dokumenty: podział na fragmenty (map-reduce), listy scalane deterministycznie w kodzie |
| F-09 | Historia 10 ostatnich analiz w `localStorage` (bez treści PDF) |
| F-10 | OCR stron bez warstwy tekstowej (Tesseract `pol+eng`) |

## Architektura

```
React SPA (GitHub Pages) ──POST /api/analyze──▶ FastAPI (Cloud Run) ──▶ Gemini 3.5 Flash-Lite
                                                 │  PyMuPDF + Tesseract     (klucz w Secret Manager)
                                                 └─ walidacja Pydantic, retry, post-processing
```

```
frontend/   React 19 + Vite + TypeScript strict — src/{api,components,hooks,lib,state}, testy Vitest
backend/    Python 3.14 + FastAPI — app/{api,services,adapters,domain} + main.py (składanie zależności)
shared/     fixtures/{valid,invalid}/*.json — wspólny kontrakt schematu dla pytest i Vitest
docs/       REQUIREMENTS, ARCHITECTURE, DESIGN, DEPLOYMENT, SECURITY, QUALITY, EDGE_CASES
scripts/    testy na żywym API: przypadki brzegowe, ocena jakości, sondy bezpieczeństwa
AI_LOG.md   jak pracowałem z AI: narzędzia, kluczowe prompty, błędy AI i ich poprawki
CLAUDE.md   reguły i polecenia dla agentów AI pracujących w tym repozytorium
```

Pełny opis i uzasadnienia: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Najważniejsze decyzje:

- **Backend w Pythonie na Cloud Run** — GitHub Pages hostuje tylko statyczne pliki, a klucz API musi zostać na serwerze. Cloud Run ma darmowy limit i krótki cold start (Render Free usypia na ~50 s, co łamie wymóg < 30 s). Frontend dodatkowo „budzi" backend przy wejściu na stronę.
- **Ekstrakcja i OCR na serwerze** — jedna ścieżka dla tekstu i skanów; do modelu zawsze trafia sam tekst, więc ochrona przed prompt injection i kontrola kwot działają tak samo dla stron ze skanu.
- **Gemini 3.5 Flash-Lite + structured output** (`response_json_schema`, `thinking_level=minimal`) — darmowy plan, model nie może zwrócić prozy. Na pliku testowym: ok. 5–8 s (pełny Flash: ~23 s, za blisko limitu 30 s). Przy przeciążeniu (503) jedno ponowienie po 1,5 s, potem fallback na `gemini-3.5-flash`; przy przekroczeniu czasu fallbacku nie ma, bo wolniejszy model nie zmieściłby się w 28 s. (`gemini-2.5-flash` nie jest już dostępny dla nowych kont.)
- **`fileName` i `pages` ustala kod**, nie model.
- **Dwie warstwy walidacji** z tymi samymi regułami (w tym licznik zdań odporny na „ul.", „A. Kowalczyk", „12.03.2026 r.") i wspólnymi fixtures.
- **Kontrola ugruntowania**: każda kwota jest szukana w tekście źródłowym (także w formatach `184 500,00`, `12,300.00`, `4,2 mln`); brak dopasowania → ostrzeżenie w `meta.warnings`.

### Kontrakt API

`POST /api/analyze` (`multipart/form-data`, pole `file`) → JSON zgodny ze schematem z briefu + dodane pole `meta` (`model`, `ocrPages`, `skippedPages`, `chunks`, `processingMs`, `warnings`).
Błędy: `{ "error": { "code", "message" (PL), "retryable" } }` — `NOT_A_PDF` 415, `FILE_TOO_LARGE` 413, `PDF_UNREADABLE`/`NO_CONTENT`/`TOO_MANY_PAGES` 422, `RATE_LIMITED` 429, `AI_INVALID_RESPONSE` 502, `AI_UNAVAILABLE` 503, `AI_TIMEOUT` 504.
`GET /api/health` → `{ "status": "ok" }`.

## Bezpieczeństwo

- Klucz Gemini tylko w Google Secret Manager → zmienna środowiskowa kontenera. Nigdy we froncie ani w repo (`.env` w `.gitignore` od pierwszego commita, `gitleaks` w CI). Deploy przez Workload Identity Federation — bez klucza konta serwisowego.
- CORS ograniczony do domeny demo; limit 5 żądań/min i 30/dzień na IP + globalny limit dzienny; limit 10 MB, 150 stron, 10 stron OCR, 200 000 znaków.
- Prompt injection: treść PDF jest otoczona losowym znacznikiem generowanym per żądanie i opisana w instrukcji systemowej jako niezaufane dane; structured output + walidacja. Sprawdzone na pliku testowym z wstrzykniętą instrukcją.
- Brak `dangerouslySetInnerHTML` (reguła ESLint `react/no-danger` = error); wszystko renderowane jako tekst.
- Serwer nie zapisuje plików i nie loguje treści — tylko rozmiar, liczbę stron, czas i kod błędu.
- UI informuje, że plik trafia do zewnętrznego API AI (darmowy plan Gemini może używać danych do ulepszania usług).

## Uruchomienie lokalne

Wymagania: Python 3.14, [uv](https://docs.astral.sh/uv/), Node 22.12+ (CI: Node 26), opcjonalnie Tesseract (do OCR).

```bash
# Backend — http://localhost:8000
cd backend
cp .env.example .env          # uzupełnij GEMINI_API_KEY (https://aistudio.google.com/apikey)
uv sync
uv run uvicorn app.main:app --reload --port 8000

# Frontend — http://localhost:5173
cd frontend
cp .env.example .env.local    # VITE_API_URL=http://localhost:8000
npm ci
npm run dev
```

Testy i jakość:

```bash
cd backend  && uv run ruff check . && uv run mypy app tests && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm test
```

### Zmienne środowiskowe

| Backend (`backend/.env`) | Domyślnie | Opis |
|---|---|---|
| `GEMINI_API_KEY` | — | klucz API (sekret) |
| `GEMINI_MODEL` / `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash-lite` / `gemini-3.5-flash` | modele |
| `GEMINI_THINKING_LEVEL` | `minimal` | poziom „myślenia” modelu (wpływa na czas) |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | dozwolone originy, oddzielone przecinkami |
| `RATE_LIMIT_PER_IP` | `5/minute;30/day` | limit na IP |
| `GLOBAL_DAILY_LIMIT` | `200` | limit analiz na dobę (na instancję) |
| `TESSERACT_CMD` | z `PATH` | ścieżka do Tesseracta (Windows) |
| `OCR_LANGUAGES` | `pol+eng` | języki OCR |

| Frontend | Opis |
|---|---|
| `VITE_API_URL` | publiczny adres backendu (nie jest sekretem) |
| `BASE_PATH` | ścieżka bazowa builda; w CI `/<repo>/` |

Wdrożenie (GCP + GitHub): [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Znane ograniczenia

- **Darmowy plan Gemini** ma niskie limity (rzędu kilkuset zapytań dziennie) i może używać przesłanych danych — aplikacja nie nadaje się do dokumentów poufnych.
- **Cold start** Cloud Run (`min-instances=0`): pierwsze żądanie po dłuższej przerwie może trwać kilka sekund dłużej; łagodzi to rozgrzewanie przy wejściu na stronę.
- **OCR** ograniczony do 10 stron i 12 s (resztę z 28 s budżetu żądania dostaje model); jakość zależy od skanu. Tekst z OCR może zawierać błędy (UI pokazuje ostrzeżenie).
- Limity żądań są liczone w pamięci instancji (bez Redisa) — przy kilku instancjach są przybliżone.
- Licznik zdań jest heurystyczny; nietypowe skróty mogą zaniżyć lub zawyżyć liczbę zdań. Backend wtedy ponawia zapytanie, a frontend celowo odrzuca wynik spoza 3–5 zdań (brief: „walidowany przed wyświetleniem”); oba liczniki mają wspólne przypadki testowe.
- Treść podsumowania generuje model — mimo zabezpieczeń może zawierać błędy; kwoty niepotwierdzone w tekście są oznaczane ostrzeżeniem.
- Rozbieżność kwoty zapisanej cyframi i słownie nie jest sprawdzana w kodzie — zgłasza ją model w kluczowych punktach, ale nie zawsze; przy bardzo słabych skanach OCR potrafi pomylić cyfry w numerach i datach.
- Wyniki testów brzegowych (skany, 140 stron, puste/uszkodzone/zaszyfrowane pliki, błędne i łamane kwoty): [docs/EDGE_CASES.md](docs/EDGE_CASES.md).
- PyMuPDF jest na licencji AGPL — w porządku dla publicznego repozytorium, wymagałoby uwagi w produkcie zamkniętym.

Szczegóły: bezpieczeństwo — [docs/SECURITY.md](docs/SECURITY.md), jakość odpowiedzi AI — [docs/QUALITY.md](docs/QUALITY.md), warstwy kodu i wzorce — [docs/DESIGN.md](docs/DESIGN.md).
