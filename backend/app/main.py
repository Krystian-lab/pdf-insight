"""Composition root: jedyne miejsce, które zna wszystkie warstwy i skleja adaptery z serwisem.

api (HTTP) ──▶ services (analiza, wywołania LLM, post-processing) ──▶ domain (modele, reguły)
                    │ interfejsy (Protocol)
                    ▼
adapters (Gemini, Tesseract, PyMuPDF) — wstrzykiwane tutaj
"""

import logging
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from slowapi import Limiter

from app.adapters.gemini import GeminiGenerator
from app.adapters.ocr import OcrEngine
from app.adapters.pdf_reader import PyMuPdfReader
from app.adapters.resilience import ResilientGenerator, UnavailableGenerator
from app.adapters.tesseract import TesseractOcr
from app.api.errors import register_error_handlers
from app.api.routes import build_router
from app.api.security import DailyBudget, client_ip, request_guard
from app.config import Settings, get_settings
from app.services.analysis import AnalysisService
from app.services.ports import JsonGenerator

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pdf_insight")


def build_generator(settings: Settings) -> JsonGenerator:
    """Gemini (model główny) udekorowany ponowieniem i modelem zapasowym."""
    if not settings.gemini_api_key.get_secret_value():
        log.error("Brak GEMINI_API_KEY — analiza będzie zwracać AI_UNAVAILABLE.")
        return UnavailableGenerator()
    client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())

    def model(name: str) -> GeminiGenerator:
        return GeminiGenerator(
            client,
            name,
            temperature=settings.gemini_temperature,
            thinking_level=settings.gemini_thinking_level,
            timeout_s=settings.llm_call_timeout_s,
        )

    fallback = settings.gemini_fallback_model
    return ResilientGenerator(
        model(settings.gemini_model),
        model(fallback) if fallback and fallback != settings.gemini_model else None,
    )


def create_app(
    settings: Settings | None = None,
    generator_factory: Callable[[Settings], JsonGenerator] = build_generator,
    ocr: OcrEngine | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="PDF Insight API", docs_url=None, redoc_url=None, openapi_url=None)

    service = AnalysisService(
        settings,
        reader=PyMuPdfReader(
            settings, ocr or TesseractOcr(settings.ocr_languages, settings.tesseract_cmd)
        ),
        generator=generator_factory(settings),
    )
    limiter = Limiter(key_func=client_ip, default_limits=[])
    app.state.limiter = limiter

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        max_age=600,
    )
    app.middleware("http")(request_guard(settings))
    register_error_handlers(app)
    app.include_router(
        build_router(service, settings, limiter, DailyBudget(settings.global_daily_limit))
    )
    return app


app = create_app()
