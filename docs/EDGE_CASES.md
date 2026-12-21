# Testy brzegowe na wdrożonej aplikacji

Data: 2026-12-20 · środowisko: produkcja (Cloud Run, `gemini-3.5-flash-lite`, Tesseract `pol+eng`).

Pliki generuje [`scripts/edge_cases/make_pdfs.py`](../scripts/edge_cases/make_pdfs.py), a
[`scripts/edge_cases/run.py`](../scripts/edge_cases/run.py) wysyła je do API i sprawdza oczekiwania
(kody błędów, kwoty z walutami, typ, datę, język, strony OCR, brak wymyślonych dat i znaków U+00AD).

```bash
cd backend && .venv/Scripts/python ../scripts/edge_cases/make_pdfs.py ../tmp/edge
python ../scripts/edge_cases/run.py ../tmp/edge https://pdf-insight-api-745141768794.europe-central2.run.app
```

> API ma limit 5 zapytań/min i 30/dzień z jednego IP — pełny przebieg to 14 zapytań.

## Wyniki

| # | Przypadek | Oczekiwanie | Wynik | Czas |
|---|---|---|---|---|
| 01 | Faktura w całości jako obraz (2 strony, 200 dpi) | OCR obu stron, typ `faktura`, 4 920 / 4 000 / 920 PLN, data 2026-11-05 | ✅ wszystkie 8 pozycji faktury poprawnie | 7,3 s |
| 02 | Słaby skan: 110 dpi, JPEG, obrót 1,8°, rozmycie, szum | OCR + ostrzeżenie o jakości, kwota 7 350 PLN | ✅ kwota i ostrzeżenie „Niska jakość skanu” · ⚠️ błędy OCR: nr 148 zamiast 118, termin 8.10 zamiast 28.10, brak nazwisk | 3,9 s |
| 03 | Raport 140 stron (≈221 tys. znaków) | map-reduce, kwoty ze str. 2 i 70, kwota ze str. 138 obcięta | ✅ 6 fragmentów, ostrzeżenie o przycięciu do 200 tys. znaków, 999 999 USD poprawnie pominięte | 8,4–8,9 s |
| 04 | 151 stron | `TOO_MANY_PAGES` (422) | ✅ | 0,1 s |
| 05 | Pusta strona | `NO_CONTENT` (422) | ✅ (OCR uruchomiony, nic nie znalazł) | 0,9 s |
| 06 | Plik 0 bajtów | 400 | ✅ `NO_FILE` | 0,1 s |
| 07 | Tekst z rozszerzeniem .pdf | `NOT_A_PDF` (415) | ✅ | 0,1 s |
| 08 | PDF zaszyfrowany hasłem | `PDF_UNREADABLE` (422) | ✅ | 0,1 s |
| 09 | PDF ucięty w 1/3 | `PDF_UNREADABLE` (422) | ✅ po poprawce (wcześniej `NO_CONTENT`) | 1,2 s |
| 10 | 13,8 MB | `FILE_TOO_LARGE` (413) | ✅ odrzucony po nagłówku Content-Length | 2,0 s |
| 11 | Akapity łamane co 1–3 słowa, dzielenie wyrazów, dwie kolumny | typ `oferta`, 38 400 / 47 232 PLN, data ważności | ✅ · po poprawce „Klimat-Pro” zamiast „Klimat\u00adPro” | 5,9–7,1 s |
| 12 | Błędne kwoty: `12.500,00 zł`, `3,200.00 EUR`, `1 2 5 0 zł`, `2 50O,00 zł`, `-500,00 zł`, `zł 99,-`, `USD 1.234,56`, cyfry ≠ słownie | poprawne wartości i waluty, ostrzeżenia dla kwot nieczytelnych | ✅ 9 kwot z poprawnymi walutami; ostrzeżenia dla `1 2 5 0` i `2 50O`; po poprawce korekta opisana „pomniejsza wynagrodzenie” · ⚠️ rozbieżność 25 000 vs „dwadzieścia tysięcy” nie jest zgłaszana | 2,2–10,2 s |
| 13 | Kwoty łamane między wierszami (`184⏎500,00 zł`, `12 300,⏎00 PLN`, waluta w nowym wierszu) | 5 kwot, żadnych fałszywych ostrzeżeń | ✅ wszystkie 5, bez ostrzeżeń | 2,3 s |
| 14 | Umowa po angielsku, GBP i USD | `en`, `umowa`, 18 500 GBP, 7 250 USD | ✅ | 2,0 s |

**14/14 zgodnych z oczekiwaniami** po poprawkach, z dwoma znanymi ograniczeniami opisanymi niżej.

## Znalezione i naprawione błędy

| Błąd | Przyczyna | Poprawka |
|---|---|---|
| Uszkodzony PDF dawał komunikat „brak tekstu” zamiast „plik nieczytelny” | MuPDF po cichu „naprawia” plik do pustego dokumentu | jeśli dokument był naprawiany i nie ma treści → `PDF_UNREADABLE` |
| W nazwach firm pojawiał się niewidoczny znak U+00AD („Klimat\u00adPro”) | edytory zapisują łącznik jako miękki dywiz, a spacje jako twarde | normalizacja tekstu: miękki dywiz na końcu wiersza łączy wyraz, w środku → „-”, twarde spacje → spacja |
| Raport „za 2026 r.” dostawał datę dokumentu 2026-01-01, „w sierpniu 2026” → 2026-08-01 | model uzupełniał brakujący dzień i miesiąc | reguła w prompcie: tylko daty z dniem, miesiącem i rokiem |
| Angielska faktura z datą „03/04/2026 (MM/DD/YYYY)” miała datę dokumentu, ale pustą listę dat (znalezione w recenzji z wysyłką PDF) | kontrola dat w tekście (`grounding.py`) znała tylko kolejność dzień–miesiąc–rok i po cichu odrzucała datę | dodany zapis miesiąc/dzień/rok, tylko z ukośnikiem (polskie „03.04.2026” z kropkami nadal oznacza 3 kwietnia), oraz skróty miesięcy „Mar 12, 2026” |
| Korekta `-500,00 zł` trafiała do wyniku jako zwykłe 500 PLN | schemat dopuszcza tylko kwoty ≥ 0, model gubił znak | reguła w prompcie: wartość bezwzględna, a w kontekście „pomniejsza …” |

## Znane ograniczenia

- **Słaby skan (110 dpi z szumem):** OCR myli cyfry (1↔4, 28→8) i gubi nazwiska. Aplikacja ostrzega
  „Niska jakość skanu”, ale nie wskaże, które wartości są błędne. Kwota główna była poprawna.
- **Rozbieżność cyfr i zapisu słownego** (25 000 zł vs „dwadzieścia tysięcy”) nie jest zgłaszana mimo
  reguły w prompcie — `flash-lite` bierze wartość z cyfr. Wykrywanie wymagałoby parsera liczebników
  w kodzie albo mocniejszego modelu.
- **Kwoty z literą w środku** (`2 50O,00`) model po cichu „naprawia” na 2 500; kontrola w kodzie
  wyłapuje to i pokazuje ostrzeżenie, że kwoty nie ma dosłownie w tekście.
- **Dokumenty > 200 000 znaków** są przycinane (z ostrzeżeniem) — treść końcowych stron nie trafia do
  analizy.
