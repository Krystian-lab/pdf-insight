"""Błędy domenowe API. Każdy ma stały kod, status HTTP i komunikat po polsku."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorSpec:
    status: int
    message: str
    retryable: bool


ERRORS: dict[str, ErrorSpec] = {
    "ORIGIN_NOT_ALLOWED": ErrorSpec(403, "Żądanie z niedozwolonej strony.", False),
    "NO_FILE": ErrorSpec(400, "Nie przesłano pliku.", False),
    "FILE_TOO_LARGE": ErrorSpec(413, "Plik jest za duży. Maksymalny rozmiar to 10 MB.", False),
    "NOT_A_PDF": ErrorSpec(415, "To nie jest plik PDF. Wybierz plik z rozszerzeniem .pdf.", False),
    "PDF_UNREADABLE": ErrorSpec(
        422, "Nie udało się otworzyć pliku PDF. Plik może być uszkodzony lub zaszyfrowany.", False
    ),
    "TOO_MANY_PAGES": ErrorSpec(422, "Dokument ma zbyt wiele stron (maksymalnie 150).", False),
    "NO_CONTENT": ErrorSpec(
        422, "W dokumencie nie znaleziono tekstu do analizy (również po OCR).", False
    ),
    "RATE_LIMITED": ErrorSpec(
        429, "Wysłano zbyt wiele zapytań. Odczekaj chwilę i spróbuj ponownie.", True
    ),
    "AI_INVALID_RESPONSE": ErrorSpec(
        502, "Model AI zwrócił niepoprawne dane. Spróbuj ponownie.", True
    ),
    "AI_UNAVAILABLE": ErrorSpec(
        503, "Usługa AI jest chwilowo niedostępna lub wyczerpała limit. Spróbuj za chwilę.", True
    ),
    "AI_TIMEOUT": ErrorSpec(504, "Analiza trwała zbyt długo. Spróbuj ponownie.", True),
    "INTERNAL": ErrorSpec(500, "Wystąpił nieoczekiwany błąd serwera. Spróbuj ponownie.", True),
}


class AppError(Exception):
    def __init__(self, code: str, *, retry_after_s: int | None = None) -> None:
        if code not in ERRORS:
            raise KeyError(code)
        super().__init__(code)
        self.code = code
        self.spec = ERRORS[code]
        self.retry_after_s = retry_after_s

    def to_body(self) -> dict[str, dict[str, object]]:
        return {
            "error": {
                "code": self.code,
                "message": self.spec.message,
                "retryable": self.spec.retryable,
            }
        }
