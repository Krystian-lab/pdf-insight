"""API PDF Insight: POST /api/analyze, GET /api/health."""

import asyncio
import logging
import re
import threading
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import PurePath

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from app import analyzer, llm
from app.config import Settings, get_settings
from app.errors import AppError
from app.pdf_reader import extract_pdf, has_pdf_signature
from app.schema import AnalysisResult

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pdf_insight")

_ACCEPTED_MIME = {"application/pdf", "application/x-pdf", "application/octet-stream", ""}
_MULTIPART_OVERHEAD = 64 * 1024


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


def safe_file_name(raw: str | None) -> str:
    name = PurePath((raw or "").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:200] or "dokument.pdf"


def _error_response(error: AppError) -> JSONResponse:
    headers = {"Retry-After": str(error.retry_after_s)} if error.retry_after_s else None
    return JSONResponse(error.to_body(), status_code=error.spec.status, headers=headers)


def create_app(
    settings: Settings | None = None,
    generator_factory: Callable[[Settings], llm.JsonGenerator] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="PDF Insight API", docs_url=None, redoc_url=None, openapi_url=None)

    generator: llm.JsonGenerator | None = None
    if generator_factory is not None:
        generator = generator_factory(settings)
    elif settings.gemini_api_key.get_secret_value():
        generator = llm.GeminiGenerator(settings)
    else:
        log.error("Brak GEMINI_API_KEY — analiza będzie zwracać AI_UNAVAILABLE.")

    limiter = Limiter(key_func=client_ip, default_limits=[])
    app.state.limiter = limiter
    budget = DailyBudget(settings.global_daily_limit)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        max_age=600,
    )

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        length = request.headers.get("content-length")
        origin = request.headers.get("origin")
        is_analyze = request.url.path == "/api/analyze"
        if (
            is_analyze
            and request.method == "POST"
            and origin is not None
            and (origin.rstrip("/") not in settings.allowed_origins)
        ):
            # CORS blokuje tylko odczyt odpowiedzi — sam POST z obcej strony (np. formularz)
            # i tak by tu dotarł i zużył limit AI. Przeglądarka zawsze wysyła Origin przy POST.
            response: Response = _error_response(AppError("ORIGIN_NOT_ALLOWED"))
        elif (
            is_analyze
            and length is not None
            and length.isdigit()
            and int(length) > settings.max_file_bytes + _MULTIPART_OVERHEAD
        ):
            response = _error_response(AppError("FILE_TOO_LARGE"))
        else:
            response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(AppError)
    async def on_app_error(_: Request, exc: AppError) -> JSONResponse:
        return _error_response(exc)

    @app.exception_handler(RateLimitExceeded)
    async def on_rate_limit(_: Request, __: RateLimitExceeded) -> JSONResponse:
        return _error_response(AppError("RATE_LIMITED", retry_after_s=60))

    @app.exception_handler(RequestValidationError)
    async def on_bad_request(_: Request, __: RequestValidationError) -> JSONResponse:
        return _error_response(AppError("NO_FILE"))

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/analyze", response_model=AnalysisResult, response_model_exclude_none=False)
    @limiter.limit(settings.rate_limit_per_ip)
    async def analyze(request: Request, file: UploadFile = File(...)) -> AnalysisResult:  # noqa: B008
        started = asyncio.get_running_loop().time()
        try:
            data = await _read_upload(file, settings)
            if generator is None:
                raise AppError("AI_UNAVAILABLE")
            if not budget.take():
                raise AppError("RATE_LIMITED", retry_after_s=3600)
            extracted = await asyncio.to_thread(extract_pdf, data, settings)
            result = await analyzer.analyze_document(
                extracted,
                file_name=safe_file_name(file.filename),
                settings=settings,
                generator=generator,
            )
        except AppError as exc:
            log.info("analyze: błąd %s", exc.code)
            raise
        except Exception as exc:
            log.exception("analyze: nieoczekiwany błąd")
            raise AppError("INTERNAL") from exc
        # Logujemy tylko metadane — nigdy treści dokumentu.
        log.info(
            "analyze: ok bytes=%s pages=%s ocr=%s chunks=%s ms=%s",
            len(data),
            extracted.page_count,
            len(extracted.ocr_pages),
            result.meta.chunks if result.meta else "-",
            int((asyncio.get_running_loop().time() - started) * 1000),
        )
        return result

    return app


async def _read_upload(file: UploadFile, settings: Settings) -> bytes:
    data = await file.read(settings.max_file_bytes + 1)
    if len(data) > settings.max_file_bytes:
        raise AppError("FILE_TOO_LARGE")
    if not data:
        raise AppError("NO_FILE")
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in _ACCEPTED_MIME or not has_pdf_signature(data):
        raise AppError("NOT_A_PDF")
    return data


app = create_app()
