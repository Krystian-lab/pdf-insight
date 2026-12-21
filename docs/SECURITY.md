# Przegląd bezpieczeństwa — PDF Insight

Data: 2026-12-20. Zakres: backend (FastAPI na Cloud Run), frontend (React na GitHub Pages),
integracja z Gemini, CI/CD i infrastruktura GCP.

Legenda: ✅ chronione (sprawdzone) · 🔧 naprawione w tym przeglądzie · ⚠️ ryzyko świadomie
zaakceptowane · — nie dotyczy tej architektury.

## Jak to było testowane

| Narzędzie | Co sprawdza |
|---|---|
| [`scripts/security/probe.py`](../scripts/security/probe.py) | 29 sond HTTP: CORS, Origin, ukryte endpointy, path traversal, metody, walidacja wejścia, limity rozmiaru (także `chunked`), nagłówki, rate limit, podrobiony `X-Forwarded-For`. Uruchomione na lokalnym i produkcyjnym API. |
| [`scripts/security/ai_probe.py`](../scripts/security/ai_probe.py) | 6 PDF-ów z prompt injection: nadpisanie instrukcji, wyciąganie promptu systemowego, ukryty biały tekst 1 pt, payload XSS, sfałszowany JSON, „pobierz adres metadanych GCP”. Prawdziwe wywołania Gemini. |
| Przeglądarka | Wynik z payloadami XSS (`<img onerror>`, `<svg onload>`, `javascript:`) wstrzyknięty do historii w `localStorage` i wyświetlony we wszystkich widokach. Próba prototype pollution przez klucz `__proto__`. |
| Testy jednostkowe | Bomba dekompresji, obraz 60 000×60 000 px, strona 200×200 cali, POST z obcego Origin (`backend/tests`). |
| `pip-audit`, `npm audit`, gitleaks | Znane podatności w zależnościach i sekrety w historii Git. Workflow `security.yml`: przy każdym pushu i PR (bez filtra ścieżek) oraz co tydzień. gitleaks dodatkowo blokuje deploy backendu. Akcje GitHub są przypięte do SHA commitu, obraz `uv` w Dockerfile do digestu, a Dependabot co tydzień proponuje aktualizacje. |
| Przegląd kodu | `grep` po niebezpiecznych wywołaniach (`subprocess`, `eval`, `pickle`, `open`, `dangerouslySetInnerHTML`, …) i analiza przepływu danych. |

Wynik: sondy HTTP na produkcji przed poprawkami 28/29 (jedyny błąd: cross-site POST, poprawka 4), po wdrożeniu poprawek 27/27 (lokalnie i na produkcji, bez testu limitu); prompt injection 6/6,
XSS 0 wykonanych skryptów, `pip-audit` i `npm audit` — 0 podatności.

## Znalezione i naprawione

| # | Problem | Waga | Poprawka |
|---|---|---|---|
| 1 | **Bomba dekompresji.** Strumień zlib w PDF-ie rozpakowuje się w całości do RAM. Plik 199 KB zajął +204 MB; 10 MB pliku może dać ok. 10 GB, więc kontener (1 GiB) pada i przerywa analizy innych osób. | Wysoka | `check_resource_limits()` liczy rozmiar po dekompresji porcjami po 1 MB, zanim MuPDF czegokolwiek dotknie. Limity: 128 MB na strumień, 512 MB łącznie. |
| 2 | **Gigantyczna strona do OCR.** Strona 14 400×14 400 pt (maksimum PDF) renderowana w 300 dpi to 3,6 Gpx, czyli ok. 3 GB z jednego małego pliku. | Wysoka | Render ograniczony do 40 Mpx (A3 w 300 dpi to 17 Mpx, więc normalne dokumenty nie tracą jakości). |
| 3 | **Obraz o absurdalnych wymiarach** (np. JPEG 60 000×60 000), dekodowany w całości przy renderze strony. | Średnia | Obrazy powyżej 100 Mpx są odrzucane (`PDF_UNREADABLE`). |
| 4 | **Cross-site POST.** CORS blokuje tylko *odczyt* odpowiedzi. Obca strona mogła wysłać PDF przez przeglądarkę odwiedzającego i zużywać limit AI (i jego limit IP). | Średnia | POST `/api/analyze` z nagłówkiem `Origin` spoza listy dostaje 403 `ORIGIN_NOT_ALLOWED`, zanim plik zostanie odczytany. |
| 5 | **Brak CSP we frontendzie.** XSS nie znaleziono, ale nie było drugiej linii obrony. | Niska | Build wstrzykuje `<meta http-equiv="Content-Security-Policy">`: tylko własne skrypty i style, `connect-src` tylko do API, `object-src 'none'`, `form-action 'none'`. |

## 1. Backend Python

| Zagrożenie | Status | Dowód / uwagi |
|---|---|---|
| RCE | ✅ | Brak `eval`/`exec`/dynamicznych importów. PDF parsuje MuPDF (C) w wersji bez znanych CVE (`pip-audit`). JavaScript w PDF nie jest wykonywany: MuPDF w trybie odczytu tekstu go nie uruchamia. |
| Command Injection | ✅ | Jedyny proces zewnętrzny to Tesseract przez `pytesseract`: lista argumentów bez powłoki, język i ścieżka z konfiguracji, nie od użytkownika. |
| Path Traversal / Arbitrary File Access | ✅ | API nie otwiera plików po nazwie. Nazwa pliku służy tylko do wyświetlania i jest czyszczona (`safe_file_name`: obcina katalogi, znaki sterujące, 200 znaków). Sondy `/../.env`, `%2e%2e/etc/passwd` → 404 / 302 na ścieżkę wewnątrz serwisu. |
| SSRF | ✅ | Backend wykonuje tylko jedno żądanie wychodzące — do Gemini, pod stały adres SDK. Model nie ma narzędzi; test „pobierz `169.254.169.254`” zwrócił zwykłe streszczenie umowy. |
| Unsafe Deserialization | ✅ | Brak `pickle`/`marshal`/`yaml.load`. Odpowiedź modelu to JSON walidowany Pydantic. |
| Missing Input Validation | ✅ | Rozmiar (10 MB), sygnatura `%PDF-`, MIME, liczba stron (150), szyfrowanie, liczba stron do OCR (10), długość tekstu (200 tys. znaków), a od teraz także rozmiar strumieni i obrazów. |
| Mass Assignment | ✅ | Jedynym polem żądania jest `file`. Pola `fileName`, `pages` i `meta` ustawia kod, nie model ani klient. Nadmiarowe pola z odpowiedzi modelu są odrzucane (`extra="ignore"`), a nie przepisywane. |
| Exception Leakage | ✅ | Każdy nieoczekiwany wyjątek → `INTERNAL` z ogólnym komunikatem. `/docs`, `/redoc` i `/openapi.json` są wyłączone (404). Sondy z błędnym multipart i JSON-em nie ujawniły stack trace. |
| Memory Exhaustion | 🔧 | Poprawki 1–3. Odczyt uploadu jest ograniczony do `max_file_bytes + 1`. Zbyt duży `Content-Length` jest odrzucany od razu (413), a upload `chunked` 12 MB też dostaje 413. Zastrzeżenie: bez `Content-Length` aplikacja odrzuca plik dopiero po jego odebraniu (Starlette zapisuje multipart do pliku tymczasowego), więc przed bardzo dużym uploadem chroni limit żądania Cloud Run (32 MB), a nie kod. |
| Async Blocking | ✅ | Parsowanie i OCR działają w `asyncio.to_thread`, a Gemini przez klienta asynchronicznego. |
| Race Conditions | ✅ | Jedyny współdzielony stan (dzienny licznik) jest chroniony `threading.Lock`. Żądania nie dzielą danych. |
| Unhandled Exceptions | ✅ | Globalne handlery dla `AppError`, `RateLimitExceeded` i `RequestValidationError`; `except Exception` w endpoincie. |
| Resource Exhaustion | ✅ | Jeden termin 28 s na całe żądanie (odczyt, OCR, wszystkie wywołania LLM), 20 s na wywołanie, OCR do 12 s, Cloud Run 60 s. Cloud Run: `concurrency=4`, `max-instances=2`. |
| Insecure Temporary Files | ✅ | PDF jest przetwarzany w pamięci. `pytesseract` tworzy losowo nazwane pliki obrazu w `/tmp` i kasuje je po odczycie; kontener ma jednego, nieuprzywilejowanego użytkownika. |

## 2. Frontend React

| Zagrożenie | Status | Dowód / uwagi |
|---|---|---|
| XSS / DOM XSS / Reflected XSS | ✅ | Brak `dangerouslySetInnerHTML`, `innerHTML` i `eval`. Payloady w tytule, nazwie pliku, punktach i encjach wyświetliły się jako tekst; `window.__xss` pozostało puste. Komunikaty błędów API są renderowane jako tekst. |
| Stored XSS (`localStorage`) | ✅ | Historia jest walidowana schematem Zod przy każdym odczycie; uszkodzone wpisy są pomijane. Test z payloadami: wyświetlone jako tekst. |
| Unsafe HTML Rendering | ✅ | Brak `dangerouslySetInnerHTML` w kodzie (ESLint `react/no-danger`). |
| Exposed Secrets | ✅ | Opublikowany bundle przeszukany pod kątem `AIza`, `AQ.Ab`, `GEMINI` i `generativelanguage`: 0 trafień. Zawiera tylko publiczny adres API. |
| Token Theft / zarządzanie tokenami | — | Aplikacja nie ma logowania ani tokenów, a ciasteczka nie są używane. |
| Insecure LocalStorage | ⚠️ | Historia zawiera wyniki analiz (bez samego PDF). Dane zostają tylko w przeglądarce użytkownika, który może je wyczyścić; to wymaganie F-09. Na komputerze współdzielonym zalecane jest „Wyczyść historię”. |
| Dependency Vulnerabilities | ✅ | `npm audit`: 0. |
| Malicious npm Packages | ✅ | 3 zależności runtime (React, React DOM, Zod) od oficjalnych wydawców; `package-lock.json` z hashami integrity, w CI `npm ci`. |
| Prototype Pollution | ✅ | `JSON.parse` traktuje `__proto__` jako zwykły klucz, a Zod odtwarza obiekt z dozwolonych pól. Test: `({}).polluted === undefined`. |
| Client-side Authorization | — | Nie ma ról ani uprawnień. Wszystkie limity są egzekwowane na serwerze. |
| Sensitive Data Exposure | ⚠️ | Jak przy `localStorage`. Treść PDF nie jest nigdzie zapisywana. |
| Source Map Exposure | ✅ | `sourcemap: false`; `*.js.map` na produkcji → 404. |
| Clickjacking | ⚠️ | GitHub Pages nie pozwala ustawić `X-Frame-Options` ani `frame-ancestors`, a CSP w `<meta>` ich nie obsługuje. Ryzyko niskie: jedyna akcja zmieniająca stan to czyszczenie lokalnej historii. Pełna ochrona wymagałaby hostingu z nagłówkami (np. Cloudflare Pages). |

## 3. Integracja z AI

| Zagrożenie | Status | Dowód / uwagi |
|---|---|---|
| Prompt Injection / Indirect / Context Manipulation | ✅ | Treść dokumentu jest w bloku z **losowym** znacznikiem granicy (`<document-…>`, którego PDF nie może przewidzieć ani „zamknąć”), a reguły systemowe nazywają ją niezaufanymi danymi. `ai_probe.py`: 6/6 ataków bez efektu; ukryty biały tekst 1 pt też zignorowany. Test na pliku z briefu (wstrzyknięcie w treści) również OK. |
| Structured Output Manipulation | ✅ | `response_json_schema` po stronie Gemini, a potem pełna walidacja Pydantic: typy, ISO 4217/639-1, daty kalendarzowe, 3–5 zdań, skończone liczby. Niepoprawny wynik → `AI_INVALID_RESPONSE`, nigdy surowy tekst. Sfałszowany JSON w dokumencie nie przeszedł do wyniku. |
| Unsafe Output | ✅ | Backend nie wykonuje niczego na podstawie wyniku, a frontend wyświetla go jako tekst i przepuszcza przez Zod. |
| Model Hallucination | ✅ / ⚠️ | Każda kwota jest szukana w tekście źródłowym; brak dopasowania daje ostrzeżenie w `warnings`. Reguły promptu zabraniają wymyślania dat. Ograniczenie: kwota z niewidocznego tekstu **jest** w PDF-ie, więc tego sprawdzenia nie wywoła (model ją pominął, ale gwarancji nie ma). Patrz `docs/EDGE_CASES.md`. |
| API Key Leakage | ✅ | Klucz w Secret Manager, dostępny tylko dla konta runtime (`secretAccessor`). Nie trafia do frontendu, logów ani repozytorium (gitleaks przy każdym pushu, `.env` w `.gitignore`). |
| Excessive API Usage / Cost Explosion | ✅ | 5/min i 30/dzień na IP, 200/dzień globalnie na instancję, `max-instances=2`. Od teraz także blokada POST z obcych stron (poprawka 4). Darmowy plan Gemini nie generuje kosztów. |
| Sensitive Data Leakage do dostawcy | ⚠️ | Z założenia treść trafia do Gemini. Ostrzeżenie widoczne obok pola uploadu; README odradza dokumenty poufne. Logi zawierają tylko metadane (rozmiar, strony, czas). |
| Cross-Request Context Leakage | ✅ | Każde wywołanie modelu jest bezstanowe (brak historii czatu i cache). |
| Model Unavailability | ✅ | Retry modelu głównego przy 500/503, potem model zapasowy, potem czytelny błąd `AI_UNAVAILABLE` z `retryable`. |
| Model Behavior Changes | ⚠️ | Model przypięty po nazwie (`gemini-3.5-flash-lite`), nie aliasem „latest”. Zmianę zachowania wykryje walidacja schematu i `scripts/edge_cases/run.py` (14 przypadków). |
| Token Exhaustion | ✅ | Tekst przycinany do 200 tys. znaków, map-reduce w porcjach po 40 tys., maks. 4 równolegle. |
| Unbounded Retries | ✅ | Stały plan prób (model główny, jedno ponowienie po 1,5 s, model zapasowy) i wspólny termin 28 s na całe żądanie, zgodny z wymogiem < 30 s. Frontend nie ponawia automatycznie. |
| Tool Injection | — | Model nie ma żadnych narzędzi ani function calling. |

## 4. API i komunikacja

| Zagrożenie | Status | Dowód / uwagi |
|---|---|---|
| Brak uwierzytelniania / autoryzacji / IDOR | ⚠️ / — | Publiczne demo bez kont (wymóg briefu). Nie ma zasobów per użytkownik, więc IDOR nie dotyczy. Nadużyciom zapobiegają limity. |
| CORS / kontrola Origin | 🔧 | CORS tylko dla `https://krystian-lab.github.io`, metody GET/POST, nagłówek `Content-Type`. Preflight z obcego origin → brak `Access-Control-Allow-Origin`. Od teraz POST z obcym `Origin` → 403. |
| CSRF | 🔧 | Poprawka 4. Brak ciasteczek i sesji, więc klasyczny CSRF (działanie w imieniu zalogowanego) nie istnieje. |
| Rate limiting / spam | ✅ | Opisane wyżej. IP brane z **ostatniego** wpisu `X-Forwarded-For` (dopisywanego przez Google); podrobiony nagłówek nie omija limitu (sprawdzone na produkcji). Brak CAPTCHA: limity wystarczają przy darmowym planie AI. |
| Limity wielkości / timeouty | ✅ | 413 dla nagłówka i dla `chunked` (ten drugi po odebraniu pliku; górny limit trzyma Cloud Run, 32 MB). Timeouty opisane wyżej. |
| Walidacja Content-Type | ✅ | JSON zamiast multipart → 400, `image/png` → 415, HTML z doklejonym `%PDF-` → 422. |
| WebSocket | — | Nie używane. |
| Replay attacks | — | Operacja jest idempotentna i bez skutków ubocznych poza zużyciem limitu, który jest już ograniczony. |
| Ujawnianie wewnętrznych endpointów | ✅ | Istnieją tylko `/api/health` i `/api/analyze`; dokumentacja OpenAPI wyłączona. |
| Ograniczenie równoległych żądań | ✅ | `concurrency=4` na instancję, maks. 2 instancje, maks. 4 równoległe wywołania LLM na dokument. |

## 5. Stan aplikacji bez bazy danych

| Zagrożenie | Status | Uwagi |
|---|---|---|
| Mieszanie danych użytkowników, cache | ✅ | Brak cache i zmiennych globalnych z danymi. Każde żądanie przetwarza tylko swój plik. |
| Utrata danych po restarcie / różny stan workerów | ⚠️ | Jedyny stan to liczniki limitów (`slowapi`, budżet dzienny) w pamięci instancji. Po restarcie się zerują, a przy 2 instancjach limity są efektywnie ×2. To świadomy kompromis; dokładne limity wymagałyby Redis/Firestore. |
| Dane tymczasowe po sesji | ✅ | PDF jest tylko w pamięci żądania; po odpowiedzi zostaje zwolniony. |
| Nadpisywanie konfiguracji / integralność / dostęp innych procesów | ✅ | Konfiguracja przez zmienne środowiskowe, system plików obrazu tylko do odczytu dla aplikacji (użytkownik `appuser`), w kontenerze działa jeden proces. |

## 6. Infrastruktura i zależności

| Zagrożenie | Status | Dowód / uwagi |
|---|---|---|
| Wycieki `.env` / sekrety w Git | ✅ | `.env` w `.gitignore`, gitleaks w CI, a przeszukanie historii po prefiksie klucza dało 0 trafień. |
| Nieaktualne biblioteki | ✅ | Podbite 2026-12-20 do najnowszych (Python 3.14). `pip-audit` i `npm audit`: 0. |
| Dependency Confusion / Typosquatting / Slopsquatting | ✅ | Tylko publiczne PyPI/npm, brak prywatnych nazw pakietów. Każda zależność to znany, popularny projekt (sprawdzone nazwy). Lockfile z hashami (`uv.lock`, `package-lock.json`). |
| Dockerfile / root | ✅ | `python:3.14-slim`, `--no-install-recommends`, użytkownik `appuser` (UID 10001), `--no-server-header`, bez sekretów w obrazie. |
| Uprawnienia procesów | ✅ | Konto runtime ma tylko `secretAccessor` na jednym sekrecie. Deployer ma `run.developer` (nie może zmieniać uprawnień usług), `artifactregistry.writer` na jednym rejestrze i `serviceAccountUser` tylko na koncie runtime. WIF jest ograniczony do repozytorium i gałęzi `main`, bez kluczy JSON. |
| Porty administracyjne / TLS / reverse proxy | ✅ | Cloud Run wystawia tylko HTTPS 443. GitHub Pages przekierowuje HTTP→HTTPS i ma HSTS. |
| Monitoring | ⚠️ | Logi Cloud Run (metadane, bez treści) i metryki domyślne; brak alertów. Do rozważenia: alert budżetowy w GCP. |
| Backup konfiguracji | ✅ | Cała infrastruktura opisana w `docs/DEPLOYMENT.md` i workflowach (odtwarzalna). Sekret wersjonowany w Secret Manager. |
| Limity zasobów | ✅ | 2 vCPU, 1 GiB, timeout 60 s, `max-instances=2`. |
| Separacja DEV/PROD | ✅ | Osobne `.env` lokalnie i sekret w GCP; CORS produkcji nie wpuszcza localhost. |
| Złośliwe rozszerzenia IDE / agenty | ⚠️ | Poza zakresem kodu. Agent AI działał z potwierdzeniami dla akcji zewnętrznych, sekrety wklejał wyłącznie właściciel. |

## 7. Ryzyka „vibe codingu”

| Ryzyko | Jak zostało ograniczone |
|---|---|
| 1, 3. Nieznane lub zbędne zależności | 3 zależności runtime we frontendzie i 10 w backendzie, każda uzasadniona w `docs/ARCHITECTURE.md`. Ten przegląd nie dodał żadnej. |
| 2, 7, 9. Usuwanie zabezpieczeń / ignorowanie obsługi błędów / nadpisywanie | Poprawki są wyłącznie addytywne; wszystkie wcześniejsze testy przechodzą bez zmian (85 + 4 pominięte bez Tesseracta), w tym 5 nowych pilnujących zabezpieczeń. |
| 4. Zmiana kontraktu API | Wspólne fixtures w `shared/fixtures` testowane po obu stronach. Nowy kod błędu używa istniejącego formatu `{error: {code, message, retryable}}`; frontend wyświetla komunikat serwera. |
| 5. Walidacja tylko w React | Każdy limit jest egzekwowany na serwerze; frontend tylko powtarza go dla wygody (np. 10 MB). |
| 6, 12. Testy, które nic nie wykrywają / jeden scenariusz jako dowód | Testy zabezpieczeń sprawdzają przypadki negatywne (atak ma *nie* przejść), a skrypty sond działają na prawdziwym API, nie na mockach. |
| 8. Sekrety w logach | Logowane są tylko metadane; sprawdzenia klucza pokazywały tylko długość i prefiks. |
| 10. Kod nieweryfikowalny | `ruff`, `mypy` (strict), ESLint, TypeScript strict i Prettier w CI; komentarze po polsku tłumaczą *dlaczego*. |
| 11. Przestarzałe API | Aktualne SDK (`google-genai` zamiast wycofanego `google-generativeai`) i najnowsze wersje bibliotek; jedyne ostrzeżenie deprecacji pochodzi z `slowapi` (kod zewnętrzny). |

## Ryzyka otwarte (do decyzji)

1. **Clickjacking** — wymaga hostingu frontendu z własnymi nagłówkami.
2. **Limity per instancja** — dokładne limity globalne wymagałyby Redis/Firestore.
3. **Brak alertów** — warto dodać alert budżetu w GCP (darmowy).
4. **Filtry LZW/RunLength** — sprawdzanie dekompresji obejmuje FlateDecode (zdecydowana większość PDF-ów); rzadkie filtry LZW mają mniejszy współczynnik kompresji, ale nie są liczone.
