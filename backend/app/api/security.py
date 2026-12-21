"""Ochrona endpointu analizy: tożsamość klienta, dzienny budżet, middleware nagłówków i Origin."""

import threading
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from fastapi import Request
from fastapi.responses import Response

from app.api.errors import error_response
from app.config import Settings
from app.domain.errors import AppError

_MULTIPART_OVERHEAD = 64 * 1024
_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
ANALYZE_PATH = "/api/analyze"


def client_ip(request: Request) -> str:
    """IP klienta. Cloud Run dopisuje prawdziwy adres na końcu X-Forwarded-For,
    więc ostatni wpis jest wiarygodny (wcześniejsze może podrobić klient)."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


class DailyBudget:
    """Globalny licznik analiz na dobę (UTC) — chroni darmowy limit Gemini przed wyczerpaniem.
    Działa per instancja; przy max-instances=2 limit efektywny to 2× wartość."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._day = ""
        self._count = 0
        self._lock = threading.Lock()

    def take(self) -> bool:
        today = datetime.now(UTC).date().isoformat()
        with self._lock:
            if today != self._day:
                self._day, self._count = today, 0
            if self._count >= self._limit:
                return False
            self._count += 1
            return True


Middleware = Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]


def request_guard(settings: Settings) -> Middleware:
    """Odrzuca żądanie, zanim serwer przeczyta plik, i dokleja nagłówki bezpieczeństwa."""

    def rejection(request: Request) -> AppError | None:
        if request.url.path != ANALYZE_PATH:
            return None
        origin = request.headers.get("origin")
        if (
            request.method == "POST"
            and origin is not None
            and origin.rstrip("/") not in settings.allowed_origins
        ):
            # CORS blokuje tylko odczyt odpowiedzi — sam POST z obcej strony (np. formularz)
            # i tak by tu dotarł i zużył limit AI. Przeglądarka zawsze wysyła Origin przy POST.
            return AppError("ORIGIN_NOT_ALLOWED")
        length = request.headers.get("content-length")
        if (
            length is not None
            and length.isdigit()
            and int(length) > settings.max_file_bytes + _MULTIPART_OVERHEAD
        ):
            return AppError("FILE_TOO_LARGE")
        return None

    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        error = rejection(request)
        response = error_response(error) if error else await call_next(request)
        response.headers.update(_SECURITY_HEADERS)
        return response

    return guard
