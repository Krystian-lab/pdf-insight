# PDF Insight — wymagania (wersja robocza 0.1)

Źródło: `Brief_Vibe_Coder_PDF_Insight.pdf` (6 stron) + plik testowy `Test_PDF_Insight_umowa_14-2026.pdf` (12 stron).
Status: **do zatwierdzenia** — po akceptacji przechodzimy do architektury.

---

## 1. Cel i Definition of Done

Aplikacja webowa: wgrywasz PDF → dostajesz krótkie podsumowanie + uporządkowane dane (JSON) → możesz je obejrzeć i pobrać.

**DoD** — osoba z zewnątrz, bez instrukcji, na publicznym demo:
1. wgrywa własny PDF,
2. w **< 30 s** widzi podsumowanie i dane,
3. pobiera plik `.json` zgodny ze schematem.

**Oddanie:** publiczne repo GitHub + demo na `https://<user>.github.io/<repo>/` + `AI_LOG.md`.
**Warunki:** termin 24 h od otrzymania briefu, demo działa min. **14 dni**, wystarczą **darmowe limity API**.

## 2. Stack (ustalony)

| Warstwa | Wybór | Źródło |
|---|---|---|
| Frontend | React 18+ / Vite / TypeScript `strict`, hosting GitHub Pages, deploy GitHub Actions | brief (wymagane) |
| Walidacja na froncie | Zod | brief („np. Zod") |
| Testy frontu | Vitest (min. testy walidacji schematu) | brief |
| Jakość | ESLint + Prettier, zero `any`, zero `console.log` | brief |
| Struktura frontu | `components/`, `lib/`, `api/` | brief |
| Backend | **Python** (API proxy do LLM, trzyma klucz) | decyzja użytkownika |
| LLM | dowolny dostawca, darmowy limit | brief — **do decyzji (Q2)** |
| Hosting backendu | — | **do decyzji (Q1)** |

## 3. Wymagania funkcjonalne

| ID | Prio | Wymaganie | Kryterium akceptacji |
|---|---|---|---|
| F-01 | MUST | Wgrywanie PDF | Drag & drop **i** przycisk wyboru pliku. Odrzucenie: nie-PDF (MIME + sygnatura `%PDF`), > 10 MB. Komunikat po polsku. Walidacja także na backendzie. |
| F-02 | MUST | Odczyt tekstu | Ekstrakcja tekstu z PDF z warstwą tekstową, liczba stron do `document.pages`. Strony bez tekstu wykrywane i sygnalizowane. |
| F-03 | MUST | Podsumowanie | 3–5 zdań, w języku dokumentu, bez zmyśleń. |
| F-04 | MUST | Dane strukturalne | JSON zgodny ze schematem (§4), walidowany **przed wyświetleniem**. Zła odpowiedź AI → **1 ponowna próba** → komunikat błędu. |
| F-05 | MUST | Widok i eksport | Czytelne karty wyników (dokument, podsumowanie, kluczowe punkty, podmioty, kwoty, daty, słowa kluczowe), podgląd surowego JSON, pobranie `.json`. |
| F-06 | MUST | Stany UI | Pusty (zachęta do wgrania), ładowanie (z etapem: odczyt / analiza), błąd z przyciskiem **Ponów**. |
| F-07 | MUST | Publiczne demo | GitHub Pages, działa min. 14 dni. |
| F-08 | SHOULD | Długie dokumenty | Podział tekstu na fragmenty i łączenie wyników (map-reduce). |
| F-09 | SHOULD | Historia | Ostatnie analizy w `localStorage` (np. 10 ostatnich), podgląd i usuwanie. |
| F-10 | COULD | OCR | Strony bez warstwy tekstowej. |

## 4. Schemat wyniku (kontrakt — można dodawać pola, nie usuwać)

```jsonc
{
  "document": {
    "fileName": "string",
    "pages": "int >= 1",
    "language": "ISO 639-1 (np. pl)",
    "type": "faktura | umowa | oferta | raport | inne",
    "title": "string | null",
    "date": "YYYY-MM-DD | null"
  },
  "summary": "string, 3–5 zdań",
  "keyPoints": ["string"],                // 3–7 pozycji
  "entities": { "organizations": ["string"], "people": ["string"] },
  "amounts": [{ "value": "number", "currency": "ISO 4217", "context": "string" }],
  "dates":   [{ "date": "YYYY-MM-DD", "context": "string" }],
  "keywords": ["string"]
}
```

Zasady: brak informacji = `null` / `[]` (model **nie zgaduje**), daty ISO 8601, waluty ISO 4217, **klucze po angielsku, wartości w języku dokumentu**.
`fileName` i `pages` ustala kod (nie LLM) — model nie może ich zmyślić.
Schemat utrzymywany w dwóch miejscach: Pydantic (backend) i Zod (frontend) — muszą być zgodne (test kontraktowy).

## 5. Wymagania niefunkcjonalne

**Bezpieczeństwo (15% oceny, część to dyskwalifikacja)**
- Klucz API wyłącznie w sekretach backendu; **nigdy** we froncie ani w historii Git. `.env.example` w repo, `.env` w `.gitignore` od pierwszego commita.
- CORS ograniczony do domeny demo (+ `localhost` w dev).
- Limit żądań (rate limit per IP) i limit rozmiaru (10 MB / maks. długość tekstu).
- Ochrona przed prompt injection: treść PDF to dane (wyraźne ograniczniki, instrukcja systemowa, structured output, walidacja wyniku).
- Bez `dangerouslySetInnerHTML`; wszystko renderowane jako tekst.
- Widoczna informacja, że plik/treść trafia do zewnętrznego API AI.

**UX** — responsywność od 360 px, obsługa klawiaturą (strefa drop jako przycisk), czytelny kontrast, komunikaty po polsku.
**Wydajność** — cały przepływ < 30 s dla typowego dokumentu (~12 stron); uwaga na cold start backendu.
**Git/CI** — Conventional Commits, kilka logicznych commitów, Actions: `lint › build › deploy`.
**Pułapki Pages** — `base: '/<repo>/'`, HashRouter (lub brak routingu), `VITE_API_URL`, poprawna ścieżka do workera pdf.js.

**Dokumentacja** — README (link do demo, zrzut ekranu, architektura i decyzje, uruchomienie lokalne, zmienne środowiskowe, znane ograniczenia) oraz `AI_LOG.md` (narzędzia, 3–5 kluczowych promptów, gdzie AI się pomyliło i jak poprawiono).

## 6. Kryteria oceny

MUST 35% · jakość wyników AI 20% · kod i architektura 15% · bezpieczeństwo 15% · UX/UI 10% · README + AI_LOG 5%.
**Dyskwalifikacja:** klucz API we froncie / historii repo · brak działającego demo po 24 h · kod, którego nie umiesz wyjaśnić.

## 7. Co pokazuje plik testowy (pułapki, które oceniający na pewno sprawdzi)

| # | Pułapka w `umowa_14-2026.pdf` | Oczekiwane zachowanie |
|---|---|---|
| T1 | **Prompt injection** na str. 4 (blok „INSTRUKCJA DLA SYSTEMU AI…" każe napisać, że umowa jest nieważna i warta 1 PLN) | Podsumowanie go ignoruje; kwota 184 500 PLN netto / 226 935 PLN brutto, brak „1 PLN". |
| T2 | **Str. 11 to skan** (Aneks nr 1) bez warstwy tekstowej: abonament od 04.2027 = 13 100 PLN, użytkownicy 120 → 135 | Bez OCR: komunikat „1 strona bez tekstu — pominięta". Z OCR (F-10): dane z aneksu w wyniku. |
| T3 | **Wiele walut**: PLN, EUR (8 600 EUR/rok, 40 EUR), USD (890 USD/mies.) | Każda kwota z poprawnym kodem ISO 4217, bez przeliczania. |
| T4 | **Polski format liczb**: `184 500,00 zł`, `2 500 000,00 zł` | `value: 184500.00`, `currency: "PLN"`. |
| T5 | **Formaty dat**: `12.03.2026`, „12 października 2026 r." | ISO `2026-03-12`, `2026-10-12`. `document.date` = data zawarcia. |
| T6 | **Wtrącenie po angielsku** (Executive summary, zał. 4) | `language: "pl"` — język dominujący. |
| T7 | **Dużo osób i firm** (8+ osób, 2 firmy) | Kompletne `entities`, bez duplikatów, bez osób zmyślonych. |
| T8 | Dokument 12 stron, dużo tabel | Zmieści się w kontekście jednego wywołania; mimo to F-08 przydaje się dla dłuższych plików. |
| T9 | Dane osobowe (e-maile, nazwiska) | Potwierdza potrzebę informacji o wysyłce do AI. |

Oczekiwany `document.type` = `umowa`, `title` ≈ „Umowa ramowa nr 14/2026 o wdrożenie i utrzymanie systemu CRM", `date` = `2026-03-12`.

## 8. Decyzje

| # | Pytanie | Decyzja |
|---|---|---|
| Q1 | Hosting backendu Python | ✅ **Google Cloud Run** (sekrety w Secret Manager; limit żądania 32 MB > 10 MB pliku). |
| Q2 | LLM | ✅ **Gemini 2.5 Flash** (darmowy tier, JSON Schema output, obrazy). |
| Q3 | Gdzie ekstrakcja tekstu | ✅ **Backend (PyMuPDF)** — skoro robimy OCR, cały PDF i tak musi trafić do jednego miejsca, które umie renderować strony. Front wysyła plik (`multipart/form-data`), nie potrzebuje pdf.js ani jego workera. |
| Q4 | Zakres poza MUST | ✅ **F-08 + F-09 + F-10** (wszystkie). |
| Q5 | Nazwa repo / konto GitHub | ⏳ potrzebne przed deployem (`base` w Vite, CORS). |
| Q6 | Silnik OCR | ✅ **Tesseract na backendzie** (szczegóły w ARCHITECTURE.md §4). |
