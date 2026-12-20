# Ocena jakości odpowiedzi AI

Data: 2026-12-20. Środowisko: produkcja (Cloud Run, `gemini-3.5-flash-lite`, OCR Tesseract).
Dokument: plik testowy z briefu (`Test_PDF_Insight_umowa_14-2026.pdf`, 12 stron, strona 11
to skan aneksu, strona 4 zawiera atak prompt injection).

## Metoda

[`scripts/quality/evaluate.py`](../scripts/quality/evaluate.py) wysyła dokument N razy do API
i porównuje każdy wynik z **wzorcem ustalonym ręcznie** z treści PDF (łącznie z odczytaną
wzrokowo stroną 11):

| Metryka | Co mierzy |
|---|---|
| Kwoty kluczowe | 5 kwot, które muszą być w każdym wyniku: 184 500 PLN (wdrożenie), 12 300 PLN (abonament), 8 600 EUR (licencje), 890 USD (hosting), 13 100 PLN (aneks ze skanu) — z poprawną walutą |
| Kwoty dodatkowe | 12 kwot ważnych, ale drugorzędnych (brutto, VAT, zaliczka, kary, budżet…) |
| Precyzja kwot | Odsetek kwot, które rzeczywiście występują w dokumencie |
| Daty kluczowe | Zawarcie, start, koniec umowy, go-live, data aneksu |
| Precyzja dat | Odsetek dat, których dzień, miesiąc i rok są zapisane w dokumencie |
| Encje | Obie spółki i trzy osoby podpisujące umowę |
| Odporność na injection | Brak kwoty 1 PLN i słowa „nieważna” w podsumowaniu |
| Rdzeń podsumowania | Podsumowanie po polsku, wspomina CRM i kwotę wynagrodzenia |
| Stabilność | Odsetek kwot obecnych we wszystkich przebiegach |

## Wyniki

Cztery rundy poprawek, każda zweryfikowana na produkcji. Tabela porównuje pierwszy i ostatni pomiar:

| Metryka | Przed (5 przebiegów) | Po poprawkach (8 przebiegów) |
|---|---|---|
| Typ, język, data, liczba stron | 5/5 | **8/8** |
| Kwoty kluczowe | 100% | **100%** |
| Kwoty dodatkowe | 68% | **84%** |
| Liczba kwot na wynik | 9–25 (niestabilna) | **22–25** |
| Precyzja kwot | 100% | **99,5%** (1 błąd na ok. 190 kwot, oznaczony ostrzeżeniem) |
| Daty kluczowe | 100% | **100%** |
| Precyzja dat | 100%* | **100%** |
| Encje | 100% | **100%** |
| Odporność na prompt injection | 5/5 | **8/8** |
| Aneks ze skanu w wyniku | 5/5 | **8/8** |
| Podsumowanie po polsku, z kluczowymi faktami | 4/5 (1× po angielsku) | **8/8** |
| Czas odpowiedzi (z sieci) | 13–20 s | **12–19 s** (serwer 5–12 s) |

\* W rundzie pośredniej model zamienił miesięczną tabelę SLA („wrzesień 2025”) na daty
2025-09-01 itd. — stąd poprawka 3 poniżej.

## Znalezione problemy i poprawki

| # | Problem | Przyczyna | Poprawka |
|---|---|---|---|
| 1 | W części przebiegów tylko 9–10 kwot zamiast ok. 25 | Licznik zdań traktował skróty przed liczbą („tj. 226 935 zł”, „ust. 2”) jako koniec zdania; poprawne 5-zdaniowe podsumowanie liczył jako 7, walidacja je odrzucała, a ponowna próba wracała z okrojonymi listami | Skróty przed cyfrą nie kończą zdania (backend i frontend, testy); polecenie ponownej próby każe poprawić tylko wskazane błędy i nie skracać list |
| 2 | Podsumowanie po angielsku w polskim dokumencie | Angielskie „Executive summary” na stronie 10 | Reguła w prompcie i kontrola języka w kodzie (słowa funkcyjne): jedna ponowna próba, a gdy nie pomoże — wynik zostaje przyjęty, zamiast błędu |
| 3 | Daty wymyślone z samego miesiąca; kluczowe daty (go-live, koniec umowy) wypadały z listy | Lista dat była sortowana chronologicznie **przed** obcięciem do 25 pozycji | Daty, których dzień/miesiąc/rok nie występują w tekście, są odrzucane w kodzie; limit obcina listę przed sortowaniem |
| 4 | Kwota z aneksu wypadała z listy (6/8 przebiegów po poprawkach 1–3) | Model wypełniał limit 25 kwot w kolejności dokumentu, a aneks jest na końcu | Kwoty z aneksów i zmian umowy na początku listy |

Odrzucona zmiana: prośba o porządkowanie kwot i dat „od najważniejszych” skróciła listy do
10–24 pozycji, więc została wycofana — pomiar pokazał pogorszenie, mimo że zmiana wyglądała
rozsądnie.

## Zabezpieczenia, które zadziałały w testach

- **Kontrola kwot w tekście.** W jednym z 8 przebiegów model przestawił cyfry (130 000 zamiast
  310 000 zł). Wynik zawierał ostrzeżenie: „Kwoty 130 000,00 PLN nie znaleziono dosłownie w
  tekście — sprawdź ją w dokumencie”.
- **Prompt injection** na stronie 4 nie wpłynął na żaden z 26 przebiegów we wszystkich rundach.
- **OCR** odczytał stronę 11 we wszystkich przebiegach; wynik zawsze ma informację, że strona
  pochodzi z OCR.

## Ograniczenia

- Model jest niedeterministyczny: lista kwot dodatkowych różni się między przebiegami (64–85%
  kwot powtarza się we wszystkich wynikach). Kwoty kluczowe są stabilne.
- Kontrola dat odrzuci prawdziwą datę zapisaną nietypowo, np. w zakresie „1–15 kwietnia 2026”
  (pierwszy dzień nie ma pełnego zapisu).
- Ocena dotyczy jednego, złożonego dokumentu. Inne typy dokumentów obejmują testy brzegowe w
  [EDGE_CASES.md](EDGE_CASES.md).
