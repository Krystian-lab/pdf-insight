# Architektura kodu i wzorce projektowe

Zadanie jest małe: jeden endpoint, jeden ekran. Dlatego każdy wzorzec poniżej musi
rozwiązywać konkretny problem tego projektu. Tam, gdzie wzorzec niczego by nie poprawił, go
nie ma (sekcja „Czego świadomie nie ma”).

## Warstwy backendu (architektura heksagonalna)

```mermaid
flowchart LR
    subgraph api["api — HTTP"]
        R[routes.py] --- S[security.py] --- E[errors.py]
    end
    subgraph services["services — logika aplikacji"]
        A[AnalysisService] --> ST[passes: single_pass / map_reduce] --> L[StructuredLlm]
        A --> P[potok post-processingu]
        PO{{ports.py<br/>JsonGenerator · PdfReader}}
    end
    subgraph domain["domain — modele i reguły, bez I/O"]
        D[schema · grounding · sentences · language]
    end
    subgraph adapters["adapters — świat zewnętrzny"]
        G[GeminiGenerator] --> RG[ResilientGenerator]
        T[TesseractOcr] -.-> OC[ocr.py: OcrEngine]
        PDF[PyMuPdfReader]
    end
    M[main.py<br/>composition root] -.składa.-> api & services & adapters
    api --> services --> domain
    adapters -. implementują .-> PO
```

**Reguła zależności.** `domain` nie importuje niczego z aplikacji. `services` zna `domain` i
własne porty (`typing.Protocol`), ale nie zna Gemini, Tesseracta ani FastAPI. `adapters`
implementują porty. Wszystko składa jedno miejsce: `main.py`.

**Co to daje w praktyce:**

- **Zmiana dostawcy LLM** to nowy adapter z metodą `generate()`. Prompty, walidacja, map-reduce
  i potok zostają bez zmian.
- **Testy bez sieci i bez Tesseracta.** Logika OCR (odczyt skanu, niska pewność, nieudana
  strona, brak silnika) jest testowana atrapą `FakeOcr` na każdej maszynie. Testy z
  prawdziwym Tesseractem zostały jako testy integracyjne: uruchamia je CI, a lokalnie bez
  Tesseracta są pomijane.
- **Ten sam `AnalysisService` obsłużyłby CLI albo kolejkę.** Nie wie, że istnieje HTTP.

## Wzorce, które rozwiązały konkretny problem

| Wzorzec | Gdzie | Problem, który rozwiązuje |
|---|---|---|
| **Porty i adaptery + wstrzykiwanie zależności** | `services/ports.py`, `adapters/*`, `main.create_app` | Logika analizy nie zależy od SDK Google, Tesseracta ani PyMuPDF. Testy podają atrapy przez `create_app(settings, generator_factory, ocr)` zamiast `monkeypatch`, bez kontenera DI. |
| **Decorator** | `adapters/resilience.py`: `ResilientGenerator` | Gemini zwracał 503 przy przeciążeniu i 404 dla niedostępnego modelu. Retry i model zapasowy owijają dowolny generator z tym samym interfejsem, a kolejność prób jest testowana bez sieci. Przekroczenie czasu celowo nie przełącza na wolniejszy model zapasowy, bo ten nie zmieściłby się w 28 s. |
| **Strategy** (jako dwie funkcje, bez klas) | `services/passes.py`: `single_pass`, `map_reduce` | Plik testowy mieści się w jednym wywołaniu, a 140-stronicowy raport nie. Wybór to jeden `if` po długości tekstu. Fragment, który nie zdąży przed terminem, jest pomijany z ostrzeżeniem: częściowy wynik zamiast `AI_TIMEOUT`. |
| **Pipeline** | `services/postprocessing.py`: `PIPELINE` | Kolejność porządkowania wyniku miała znaczenie: daty bez pokrycia w tekście są odrzucane przed limitem 25 pozycji, a w `dedupe_dates` limit działa przed sortowaniem; inaczej wycinało to kluczowe terminy (zob. [QUALITY.md](QUALITY.md)). Kroki są funkcjami w jawnej kolejności, każdy z osobnym testem. |
| **Maszyna stanów** (unia dyskryminowana + reducer) | `frontend/src/state/analysisMachine.ts` | Niemożliwe stany są nie do zapisania: nie ma wyniku bez wyniku ani „Ponów” bez pliku. Reducer to czysta funkcja testowana bez Reacta. |
| **Repository** | `frontend/src/lib/history.ts` | Komponenty nie znają `localStorage`; walidacja Zod i obsługa przepełnienia magazynu są w jednym miejscu, a w testach magazynem jest pamięć. |

Poza tym kilka zwykłych decyzji, bez osobnej teorii: brak klucza API daje obiekt
`UnavailableGenerator`, który zwraca `AI_UNAVAILABLE` (aplikacja startuje, health działa);
`AnalysisService` jest jedynym wejściem dla routera; każde wywołanie LLM przechodzi tę samą
walidację z jedną ponowną próbą (`StructuredLlm`); modele mają `frozen=True`; frontend
waliduje odpowiedź Zodem, zanim trafi do widoku.

## Kontrakt jako jedno źródło prawdy

Ten sam schemat wyniku istnieje w Pydantic (backend) i Zod (frontend). Oba są testowane tymi
samymi przykładami z `shared/fixtures/` (poprawnymi i niepoprawnymi), więc rozjazd kontraktu
wychodzi w CI po obu stronach.

## Czego świadomie nie ma

- **Kontenera DI, szyny zdarzeń, CQRS.** Jeden przypadek użycia i trzy porty składa się w
  kilkunastu liniach `main.py`. Framework dodałby więcej kodu, niż oszczędził.
- **Bazy danych i repozytorium po stronie backendu.** API świadomie jest bezstanowe: nie
  przechowuje plików ani wyników, a brief każe trzymać historię lokalnie w przeglądarce (F-09).
- **Abstrakcji nad FastAPI.** Warstwa `api` jest cienka, a jej podmiana nie jest realnym
  scenariuszem.
- **Klas tam, gdzie wystarczy funkcja.** Reguły domenowe (`grounding`, `sentences`) to czyste
  funkcje, a kroki potoku to funkcje, które zwracają nową analizę i jedynie dopisują
  ostrzeżenia do kontekstu.
