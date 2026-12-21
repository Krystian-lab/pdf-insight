// Wszystkie komunikaty interfejsu w jednym miejscu (po polsku).

export const MAX_FILE_MB = 10;

export const messages = {
  appTitle: 'PDF Insight',
  appTagline: 'Wgraj PDF — w kilka sekund dostaniesz podsumowanie i uporządkowane dane w JSON.',

  dropTitle: 'Upuść plik PDF tutaj',
  dropOr: 'lub',
  dropButton: 'Wybierz plik z dysku',
  dropHint: `Tylko PDF, maksymalnie ${MAX_FILE_MB} MB. Skany są odczytywane przez OCR. Treść trafi do analizy w Google Gemini.`,
  dropActive: 'Upuść, aby przeanalizować',

  aiNoticeTitle: 'Twój plik trafi do zewnętrznego API AI',
  aiNotice:
    'Treść dokumentu jest wysyłana na nasz serwer, a następnie do Google Gemini w celu analizy. ' +
    'Korzystamy z darmowego planu, w którym Google może wykorzystywać przesłane dane do ulepszania ' +
    'swoich usług. Nie wgrywaj dokumentów poufnych ani zawierających wrażliwe dane osobowe. ' +
    'Serwer nie zapisuje plików.',

  emptyTitle: 'Nic jeszcze nie przeanalizowano',
  emptyBody: 'Po wgraniu dokumentu zobaczysz tutaj:',
  emptyItems: [
    'podsumowanie w 3–5 zdaniach w języku dokumentu',
    'kluczowe punkty, osoby i organizacje',
    'kwoty z walutami i najważniejsze daty',
    'gotowy plik JSON do pobrania',
  ],

  stageUpload: 'Wysyłanie pliku…',
  stageAnalysis: 'Odczyt treści i analiza AI…',
  stageHint: 'Zwykle trwa to 5–20 sekund. Dłuższe dokumenty i skany mogą wymagać więcej czasu.',
  cancel: 'Anuluj',

  errorTitle: 'Nie udało się przeanalizować dokumentu',
  retry: 'Spróbuj ponownie',
  chooseAnother: 'Wybierz inny plik',

  fileNotPdf: 'To nie jest plik PDF. Wybierz plik z rozszerzeniem .pdf.',
  fileTooLarge: `Plik jest za duży. Maksymalny rozmiar to ${MAX_FILE_MB} MB.`,
  fileEmpty: 'Plik jest pusty.',
  fileMultiple: 'Upuść tylko jeden plik naraz.',

  networkError: 'Brak połączenia z serwerem. Sprawdź internet i spróbuj ponownie.',
  timeoutError: 'Serwer nie odpowiedział w wymaganym czasie. Spróbuj ponownie.',
  invalidResponse:
    'Serwer zwrócił dane niezgodne ze schematem. Spróbuj ponownie — model AI czasem się myli.',
  unknownError: 'Wystąpił nieoczekiwany błąd. Spróbuj ponownie.',

  tabResults: 'Wyniki',
  tabJson: 'JSON',
  download: 'Pobierz JSON',
  copy: 'Kopiuj',
  copied: 'Skopiowano',

  historyTitle: 'Ostatnie analizy',
  historyEmpty: 'Historia jest pusta. Wyniki zapisują się tylko w tej przeglądarce.',
  historyClear: 'Wyczyść historię',
  historyClearConfirm: 'Usunąć wszystkie zapisane analizy? Tej operacji nie można cofnąć.',
  historyRemove: 'Usuń z historii',
  fromHistory: 'Wynik z historii',

  skipLink: 'Przejdź do treści',
  footer:
    'PDF Insight · analiza: Google Gemini · OCR: Tesseract · wyniki AI mogą zawierać błędy — ' +
    'sprawdzaj je w dokumencie źródłowym.',
  uploadRegion: 'Wgrywanie pliku PDF',
  uploadProgress: 'Postęp wysyłania',
  jsonRegion: 'Podgląd JSON',
  tabsLabel: 'Widok wyniku',

  cardWarnings: 'Uwagi',
  cardSummary: 'Podsumowanie',
  cardDocument: 'Dokument',
  cardKeyPoints: 'Kluczowe punkty',
  cardOrganizations: 'Organizacje',
  cardPeople: 'Osoby',
  cardAmounts: 'Kwoty',
  cardDates: 'Daty',
  cardKeywords: 'Słowa kluczowe',
  factFile: 'Plik',
  factType: 'Typ',
  factDate: 'Data',
  factLanguage: 'Język',
  factPages: 'Strony',
  factOcr: 'OCR',
  factOcrPages: 'str.',
  factTime: 'Czas analizy',
  colAmount: 'Kwota',
  colCurrency: 'Waluta',
  colContext: 'Kontekst',
  colDate: 'Data',
  amountsCaption: 'Kwoty znalezione w dokumencie',
  datesCaption: 'Daty znalezione w dokumencie',
  noAmounts: 'Brak kwot w dokumencie.',
  noDates: 'Brak dat w dokumencie.',
  none: 'Brak.',
} as const;
