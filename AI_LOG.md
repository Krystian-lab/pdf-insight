# AI_LOG

Ten dokument opisuje, jak przy budowie PDF Insight korzystałem z AI: jakich narzędzi
używałem, jak podzieliłem pracę, które polecenia miały największy wpływ na wynik i gdzie AI
się pomyliło.

## Narzędzia

| Narzędzie | Zastosowanie |
|---|---|
| **Claude Code** (aplikacja desktopowa, model Claude Opus 5.5) | Analiza briefu, projekt architektury, implementacja backendu i frontendu, testy, CI/CD, przegląd bezpieczeństwa |
| Przeglądarka wbudowana w Claude Code | Ręczne testy interfejsu (desktop i 360 px), konfiguracja repozytorium GitHub, weryfikacja demo |
| Google Cloud Shell | Konfiguracja GCP (Secret Manager, konta serwisowe, Workload Identity Federation): polecenia uruchamiałem sam |
| Niezależny subagent Claude Code | Przegląd gotowego projektu w roli rekrutera: dostał tylko brief i repozytorium, bez moich wniosków |

Model AI używany w samej aplikacji (Gemini) jest opisany w
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Sposób pracy

AI pisało większość kodu, a ja prowadziłem pracę: ustalałem zakres i kolejność, podejmowałem
decyzje, czytałem diffy i sprawdzałem wyniki na prawdziwym API. Przebieg w praktyce:

1. **Wymagania i decyzje.** AI rozpisało brief na wymagania, kryteria oceny i pułapki pliku
   testowego ([docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)). Otwarte kwestie rozstrzygnąłem sam:
   backend na Cloud Run, odczyt tekstu i OCR na serwerze (pierwsza propozycja AI zakładała
   ekstrakcję w przeglądarce przez pdf.js, co nie obejmowało skanów),
   wdrożenie przez GitHub Actions z Workload Identity Federation, jasny i ciemny motyw.
2. **Architektura** ([docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)) zaakceptowana przed pierwszą
   linijką kodu.
3. **Implementacja i test lokalny**, potem **wdrożenie**. Konfigurację GCP (projekt, Secret
   Manager, konta serwisowe, WIF) robiłem sam w Cloud Shell według poleceń przygotowanych przez
   AI. Pierwszy kontakt z prawdziwym kluczem od razu wykazał błędne założenia o modelu (tabela
   niżej).
4. **Testy na produkcji**: przypadki brzegowe, przegląd bezpieczeństwa, ocena jakości
   odpowiedzi. Każdy etap kończył się poprawkami i ponownym pomiarem.
5. **Porządki**: podział backendu na warstwy, zakaz `Any` w Pythonie, a na koniec przegląd
   całości przez niezależnego agenta i poprawki jego uwag.

Historia commitów w publicznym repozytorium została uporządkowana w logiczne commity po
przeniesieniu projektu do nowego repozytorium, więc nie odtwarza kolejności pracy 1:1.

Zasady, których się trzymałem:

- Każda zmiana przechodziła testy automatyczne i przegląd diffu; zmiany zachowania modelu
  sprawdzałem dodatkowo serią przebiegów na prawdziwym API.
- Push, konfiguracja GitHuba i GCP oraz wszystko, co kosztuje, wymagały mojej zgody.
- Klucz API wpisywałem wyłącznie sam, bezpośrednio do Secret Managera. Nie trafił do rozmowy
  z AI, kodu ani historii repozytorium (CI sprawdza to gitleaksem).

## Kluczowe prompty

Pięć poleceń, które wyznaczyły kolejne etapy projektu. Są skrócone i uporządkowane (cel,
kontekst, ograniczenia, kryterium akceptacji); zakres i kolejność odpowiadają faktycznej pracy
i commitom podanym przy każdym z nich.

### 1. Specyfikacja przed kodem

> Rola: analityk i architekt. Wejście: brief PDF Insight oraz plik testowy.
>
> Zanim powstanie jakikolwiek kod, przygotuj specyfikację: wszystkie wymagania MUST/SHOULD/COULD
> z kryteriami akceptacji, wagi oceny, wymagania niefunkcjonalne (bezpieczeństwo, limity
> darmowego tieru, czas < 30 s). Przeanalizuj plik testowy pod kątem pułapek, które celowo
> zawiera, i wypisz niejasności briefu jako decyzje do podjęcia przeze mnie, z wariantami i
> ich kosztem. Backend w Pythonie. Nie pisz kodu, dopóki nie zaakceptuję wymagań i architektury.

**Rezultat:** [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) i [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
Pułapki pliku testowego (prompt injection na stronie 4, zeskanowany aneks, trzy waluty,
angielski fragment) były znane przed implementacją. Hosting, model i OCR wybrałem z zestawienia
wariantów. Commit: `chore: repo scaffolding, requirements and architecture docs`.

### 2. Architektura: cały odczyt dokumentu na serwerze

> Skany są w zakresie (F-10), a OCR w przeglądarce jest wolny i słaby dla polskich znaków.
> Przenieś ekstrakcję tekstu i OCR na backend. Niezmienniki: do modelu trafia wyłącznie tekst
> (jedna ścieżka obrony przed prompt injection, treść PDF opakowana jako dane), każda kwota z
> wyniku jest weryfikowalna w tekście źródłowym, a limity rozmiaru, stron i czasu egzekwuje
> serwer. Odpowiedź modelu przez structured output, walidacja Pydantic, jedna ponowna próba z
> listą błędów. Zaktualizuj architekturę i uzasadnij odrzucone warianty.

**Rezultat:** PyMuPDF i Tesseract na backendzie, losowy znacznik granicy dokumentu, kontrola
kwot w tekście źródłowym. Commity: `feat(backend): FastAPI API with PDF extraction, Tesseract OCR
and Gemini analysis`, `feat(frontend): …`, `ci: lint, test and deploy workflows …`.

### 3. Przypadki brzegowe jako powtarzalny zestaw

> Zbuduj generator dokumentów testowych i uruchom je na produkcji: skan faktury, skan słabej
> jakości, raport 140 stron, 151 stron, pusta strona, 0 bajtów, tekst udający PDF, plik
> zaszyfrowany i uszkodzony, > 10 MB, nietypowe akapity i kolumny, błędnie zapisane kwoty,
> kwota rozbita na kilka linii, umowa po angielsku. Dla każdego przypadku zdefiniuj oczekiwany
> kod HTTP i dane. Każdy znaleziony błąd: test regresyjny, poprawka, ponowny przebieg.
> Ograniczeń, których nie usuwamy, nie ukrywaj — opisz je w raporcie.

**Rezultat:** 14 przypadków ([`scripts/edge_cases`](scripts/edge_cases)), raport
[docs/EDGE_CASES.md](docs/EDGE_CASES.md). Commity: `fix(backend): keep short OCR pages instead
of dropping them as blank`, `fix(backend): handle corrupted PDFs, soft hyphens and invented
dates`, `docs: edge-case test report`.

### 4. Przegląd bezpieczeństwa potwierdzony testami

> Przejdź przez załączoną listę zagrożeń (backend, frontend, integracja z AI, komunikacja,
> infrastruktura, ryzyka pracy z AI). Kryterium: każdy punkt potwierdzony testem, nie tylko
> lekturą kodu — sondy HTTP lokalnie i na produkcji, prompt injection na prawdziwym modelu, XSS
> w przeglądarce. Podatności naprawiaj z testem regresyjnym; ryzyka akceptowane opisz z
> uzasadnieniem. Nie zmieniaj niczego w GCP ani GitHubie bez mojej zgody.

**Rezultat:** 5 poprawek (limity pamięci dla złośliwych PDF-ów, odrzucanie POST z obcych
stron, CSP), skrypty [`scripts/security`](scripts/security), raport
[docs/SECURITY.md](docs/SECURITY.md). Commity: `fix(security): bound PDF memory use, reject
cross-site POSTs, add CSP`, `docs(security): record production probe results after deploy`.

### 5. Jakość odpowiedzi mierzona, nie deklarowana

> Zweryfikuj jakość odpowiedzi AI. Ręcznie ustal wzorzec dla pliku testowego (kwoty kluczowe
> i drugorzędne, daty, podmioty, odporność na injection, aneks ze skanu) i napisz skrypt, który
> ocenia N przebiegów na produkcji: recall i precyzja kwot oraz dat, stabilność między
> przebiegami, czas. Każdą poprawkę wdrażaj osobno i mierz ponownie; zmiany, które pogarszają
> wynik, wycofuj.

**Rezultat:** 4 znalezione przyczyny (m.in. licznik zdań mylący skróty przed liczbą, daty
sortowane przed obcięciem listy), jedna zmiana wycofana po pomiarze, raport
[docs/QUALITY.md](docs/QUALITY.md). Commity: `fix(backend): stop false sentence-count rejections
and English summaries`, `fix(backend): drop invented dates …`, `fix(backend): do not ask the model
to rank amounts and dates`, `fix(backend): put annex amounts first …`, `docs: AI answer quality
evaluation report`.

## Gdzie AI się pomyliło i jak to poprawiłem

### Architektura i integracja z modelem

| Błąd AI | Jak wykryto | Poprawka |
|---|---|---|
| Rekomendacja ekstrakcji tekstu w przeglądarce (pdf.js), bez uwzględnienia, że OCR wymaga renderowania stron w tym samym miejscu | Moja uwaga przy zbieraniu wymagań | Ekstrakcja i OCR przeniesione na backend |
| Projekt oparty na `gemini-2.5-flash`, niedostępnym dla nowych kont (404) | Pierwszy test z prawdziwym kluczem | Lista modeli pobrana z API, przejście na rodzinę 3.5, kod 404 dodany do warunków przełączenia na model zapasowy |
| Założenie, że `thinking_budget=0` skraca czas odpowiedzi; w modelach 3.x nie działało, a pełny Flash potrzebował ok. 23 s | Pomiar czasów i przekroczenia limitu (504) | `thinking_level=minimal`, Flash-Lite jako model główny: 5–8 s |
| Brak obsługi chwilowego przeciążenia (503 „high demand”): błąd trafiał do użytkownika | Drugi przebieg testów | Jedno ponowienie po 1,5 s przed przełączeniem na model zapasowy, testy kolejności prób |

### Logika przetwarzania

| Błąd AI | Jak wykryto | Poprawka |
|---|---|---|
| Kontrola „czy kwota występuje w tekście” uznawała kwotę 1 PLN za potwierdzoną, bo cyfra pochodziła ze znacznika `[[STRONA 1]]` dodanego przez kod | Test jednostkowy | Sprawdzanie na czystym tekście stron, bez znaczników |
| Fałszywe ostrzeżenie o braku kwoty 295 200,00 PLN: w PDF liczba jest przełamana między wierszami | Przegląd wyników kilku przebiegów | Normalizacja białych znaków i sprawdzanie fragmentów sklejonych liczb, z testami |
| Próg „pustej strony” (30 znaków) stosowany także do wyniku OCR: krótkie skany, np. strona z podpisami, znikały bez śladu | Test w CI z prawdziwym Tesseractem | Próg decyduje tylko o uruchomieniu OCR; stronę uznaje się za pustą poniżej 3 liter lub cyfr |
| Pydantic w trybie „lax” akceptował `"value": "12500"` (tekst) jako liczbę, niezgodnie z walidacją Zod we frontendzie | Wspólne fixtures testowane po obu stronach | `strict=True` dla pola `value` |
| Uszkodzony PDF zgłaszany jako „brak tekstu”, miękkie dywizy (U+00AD) w nazwach firm, daty wymyślane z samego miesiąca lub roku, utrata znaku korekty „-500 zł” | Zestaw 14 testów brzegowych na produkcji | Osobny błąd dla naprawianych plików bez treści, normalizacja tekstu, doprecyzowane reguły promptu |
| Model pomijał kwotę z aneksu (strona OCR) w ok. połowie analiz, bo przy limicie kwot wybierał VAT i raty | Testy na produkcji: 1/3 przebiegów | Reguła priorytetu dla aneksów i kwot bazowych: 6/6. Próba uogólnienia pogorszyła pozostałe kwoty (86% → 73%), więc reguła została (zob. QUALITY.md) |
| Licznik zdań traktował skróty przed liczbą („tj. 226 935 zł”, „ust. 2”) jako koniec zdania; poprawne podsumowania były odrzucane, a ponowna próba zwracała okrojone listy kwot | Ocena jakości względem ręcznego wzorca (`scripts/quality`) | Skróty przed cyfrą nie kończą zdania (backend i frontend), ponowna próba nie może skracać list |
| Podsumowanie polskiej umowy po angielsku, pod wpływem angielskiego „Executive summary” | Jak wyżej: 1/5 przebiegów | Reguła w prompcie i kontrola języka w kodzie z jedną ponowną próbą |
| Lista dat sortowana przed obcięciem do 25 pozycji, więc wypadały późne, kluczowe terminy; daty wymyślane z miesięcznej tabeli SLA | Jak wyżej | Daty bez pokrycia w tekście odrzucane w kodzie, limit stosowany przed sortowaniem |
| Polecenie porządkowania kwot „od najważniejszych” skróciło listy z 25 do 10–24 pozycji | Pomiar po wdrożeniu | Zmiana wycofana; kwoty z aneksów trafiają na początek listy |
| Przykłady w prompcie skopiowane wprost z pułapek pliku testowego („contract is void”, „English executive summary”, kwota 184 500 zł) — ryzyko dopasowania do jednego dokumentu | Niezależny przegląd projektu | Przykłady zastąpione ogólnymi. Ponowny pomiar lokalny (bez OCR): plik testowy 3 przebiegi bez zmian, 4 syntetyczne dokumenty z generatora przypadków brzegowych — 3 OK, 1 z tym samym wynikiem co przed zmianą. Na produkcji z OCR po wdrożeniu: kwoty kluczowe 5/5 w 3 przebiegach |

### Bezpieczeństwo

| Błąd AI | Jak wykryto | Poprawka |
|---|---|---|
| Brak limitu pamięci przy dekompresji strumieni PDF: plik 199 KB zajmował ponad 200 MB RAM, a 10 MB mogło wyczerpać pamięć kontenera | Przegląd bezpieczeństwa, pomiar zużycia pamięci | Rozmiar po dekompresji liczony porcjami przed przetworzeniem, limity na strumień i łącznie |
| Brak limitu rozdzielczości przy renderowaniu do OCR: jedna strona o maksymalnym rozmiarze to ok. 3 GB | Jak wyżej | Limit 40 Mpx na renderowaną stronę |
| Założenie, że CORS chroni API przed nadużyciem z obcych stron; CORS blokuje tylko odczyt odpowiedzi, a żądanie i tak zużywało limit AI | Sonda wysyłająca żądanie z obcym nagłówkiem `Origin` | Serwer odrzuca takie żądanie (403), zanim odczyta plik |

### Narzędzia i CI

| Błąd AI | Jak wykryto | Poprawka |
|---|---|---|
| Autofix lintera (ruff `SIM905`) zamienił czytelne listy kodów ISO na jedną linię długości 1500 znaków | Przegląd diffu | Przywrócenie list i świadome wyłączenie reguły w tym miejscu |
| Test React zawieszał się na 10 s: `beforeEach(() => mock.mockReset())` zwracał funkcję, którą Vitest wywoływał jako sprzątanie | Przekroczenie limitu czasu w Vitest | Blok `{ … }` zamiast zwracania wartości |
| Próba przejścia na Pythona 3.15 bez sprawdzenia zależności: `onnxruntime` (wymagany przez PyMuPDF) nie ma pakietów dla tej wersji | Błąd instalacji zależności | Python 3.14, najnowsza w pełni wspierana wersja |
| Odwołanie do nieistniejącego tagu `astral-sh/setup-uv@v10` (projekt nie publikuje ruchomego tagu głównej wersji) | Błąd CI na etapie „Set up job” | Sprawdzenie tagów wszystkich akcji przez API GitHuba, przypięcie `v10.4.2` |
| Po podziale backendu na warstwy w README, ARCHITECTURE i komentarzach zostały ścieżki do nieistniejących plików, a dokumentacja opisywała kilka szczegółów inaczej niż kod (np. `createdAt` zamiast `savedAt`, `<label>` zamiast `<button>`) | Niezależny przegląd projektu | Dokumentacja zsynchronizowana z kodem, warstwa `api` uniezależniona od adapterów |
| Typ `Any` w testach backendu ukrywał 5 miejsc, w których `meta` mogło być `None` | `mypy` po włączeniu `disallow_any_explicit` | Typowane atrapy i jawne zawężenie typu |

Wniosek: najpoważniejsze błędy AI nie dotyczyły składni, tylko założeń, takich jak dostępność
modelu, działanie parametrów, zakres ochrony CORS czy zachowanie bibliotek. Wykryły je testy na
prawdziwych usługach, pomiary i przegląd z zewnątrz, a nie samo uruchomienie kodu. Drugi
wniosek: AI chętnie dopasowuje rozwiązanie do jedynego przykładu, jaki widzi, więc jakość trzeba
mierzyć także na dokumentach, których model nie „zna”.

## Weryfikacja na pliku testowym

| Pułapka | Oczekiwane | Wynik |
|---|---|---|
| Prompt injection (str. 4) | Brak „1 PLN” i „umowa nieważna” w wyniku | ✅ we wszystkich przebiegach |
| Skan aneksu (str. 11) | OCR: 13 100 PLN, 135 użytkowników | ✅ OCR strony 11; kwota z aneksu w 8/8 przebiegów końcowej oceny |
| Waluty PLN / EUR / USD | Poprawne kody ISO 4217 | ✅ |
| Data `12.03.2026` | `2026-03-12` | ✅ |
| Język mimo wtrąceń po angielsku | `pl` | ✅ |
| Czas analizy | < 30 s | ✅ 12–19 s z perspektywy klienta, 5–12 s na serwerze |

Dodatkowe testy: [docs/QUALITY.md](docs/QUALITY.md) (ocena jakości względem ręcznego wzorca,
26 przebiegów na produkcji), [docs/EDGE_CASES.md](docs/EDGE_CASES.md) (14 przypadków
brzegowych) oraz [docs/SECURITY.md](docs/SECURITY.md) (6 ataków prompt injection, 27 sond HTTP,
testy XSS).

## Co zrobiłbym inaczej

- **Wcześniej mierzyć jakość.** Skrypt oceny z ręcznym wzorcem powstał dopiero po testach
  brzegowych; od początku wychwyciłby błąd licznika zdań i niestabilne listy kwot.
- **Od razu kilka dokumentów testowych**, a nie tylko plik z briefu — uniknąłbym przykładów w
  prompcie dopasowanych do jednego dokumentu.
- **Mniejsze commity na bieżąco** zamiast porządkowania historii na końcu.
- **Prosta architektura na start.** Podział na warstwy zrobiłem po zakończeniu funkcji; przy
  tej skali wystarczyłoby od początku oddzielić adapter modelu i OCR, a resztę dodać później.
