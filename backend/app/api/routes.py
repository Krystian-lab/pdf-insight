"""Endpointy HTTP. Cienka warstwa: walidacja wejścia, limity, logowanie — logika jest w serwisie."""

import asyncio
import logging
import re
from pathlib import PurePath

from fastapi import APIRouter, File, Request, UploadFile
from slowapi import Limiter

from app.api.security import ANALYZE_PATH, DailyBudget
from app.config import Settings
from app.domain.document import has_pdf_signature
from app.domain.errors import AppError
from app.domain.schema import AnalysisResult
from app.services.analysis import AnalysisService

log = logging.getLogger("pdf_insight")

_ACCEPTED_MIME = {"application/pdf", "application/x-pdf", "application/octet-stream", ""}


def safe_file_name(raw: str | None) -> str:
    name = PurePath((raw or "").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:200] or "dokument.pdf"


async def read_upload(file: UploadFile, max_bytes: int) -> bytes:
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise AppError("FILE_TOO_LARGE")
    if not data:
        raise AppError("NO_FILE")
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in _ACCEPTED_MIME or not has_pdf_signature(data):
        raise AppError("NOT_A_PDF")
    return data


def build_router(
    service: AnalysisService, settings: Settings, limiter: Limiter, budget: DailyBudget
) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.post(
        ANALYZE_PATH.removeprefix("/api"),
        response_model=AnalysisResult,
        response_model_exclude_none=False,
    )
    @limiter.limit(settings.rate_limit_per_ip)
    async def analyze(request: Request, file: UploadFile = File(...)) -> AnalysisResult:  # noqa: B008
        started = asyncio.get_running_loop().time()
        try:
            data = await read_upload(file, settings.max_file_bytes)
            if not budget.take():
                raise AppError("RATE_LIMITED", retry_after_s=3600)
            result = await service.analyze(data, file_name=safe_file_name(file.filename))
        except AppError as exc:
            log.info("analyze: błąd %s", exc.code)
            raise
        except Exception as exc:
            log.exception("analyze: nieoczekiwany błąd")
            raise AppError("INTERNAL") from exc
        # Logujemy tylko metadane — nigdy treści dokumentu.
        meta = result.meta
        log.info(
            "analyze: ok bytes=%s pages=%s ocr=%s chunks=%s ms=%s",
            len(data),
            result.document.pages,
            len(meta.ocrPages) if meta else "-",
            meta.chunks if meta else "-",
            int((asyncio.get_running_loop().time() - started) * 1000),
        )
        return result

    return router
