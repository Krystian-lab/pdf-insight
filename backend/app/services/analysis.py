"""Przypadek użycia „przeanalizuj PDF" — fasada nad odczytem, strategią LLM i potokiem.

Serwis zna tylko porty (PdfReader, JsonGenerator); konkretne adaptery dostaje w konstruktorze
od composition root (app.main). Nie wie nic o HTTP — ten sam serwis obsłużyłby CLI czy kolejkę.
"""

import asyncio
import time

from app.config import Settings
from app.domain.document import ExtractedPdf
from app.domain.errors import AppError
from app.domain.schema import AnalysisResult, FullDocumentInfo, Meta
from app.services import chunking
from app.services.ports import JsonGenerator, PdfReader
from app.services.postprocessing import Context, postprocess
from app.services.strategies import choose_strategy
from app.services.structured import StructuredLlm


class AnalysisService:
    def __init__(self, settings: Settings, reader: PdfReader, generator: JsonGenerator) -> None:
        self._settings = settings
        self._reader = reader
        self._llm = StructuredLlm(generator)

    async def analyze(self, data: bytes, *, file_name: str) -> AnalysisResult:
        # PyMuPDF i Tesseract blokują — poza pętlą zdarzeń, żeby serwer obsługiwał inne żądania.
        extracted = await asyncio.to_thread(self._reader.extract, data)
        return await self.analyze_extracted(extracted, file_name=file_name)

    async def analyze_extracted(self, extracted: ExtractedPdf, *, file_name: str) -> AnalysisResult:
        settings = self._settings
        started = time.monotonic()
        warnings = list(extracted.warnings)

        pages, truncated = chunking.truncate_pages(extracted.pages, settings.max_text_chars)
        if truncated:
            warnings.append(
                f"Dokument jest bardzo długi — przeanalizowano pierwsze "
                f"{settings.max_text_chars:,} znaków.".replace(",", " ")
            )

        strategy = choose_strategy(pages, settings)
        try:
            async with asyncio.timeout(settings.total_timeout_s):
                analysis, model = await strategy.run(self._llm)
        except TimeoutError as exc:
            raise AppError("AI_TIMEOUT") from exc

        ctx = Context(source_text="\n".join(p.text for p in pages), warnings=warnings)
        analysis = postprocess(analysis, ctx)

        return AnalysisResult(
            **analysis.model_dump(exclude={"document"}),
            document=FullDocumentInfo(
                **analysis.document.model_dump(),
                fileName=file_name,
                pages=extracted.page_count,
            ),
            meta=Meta(
                model=model,
                ocrPages=extracted.ocr_pages,
                skippedPages=extracted.skipped_pages,
                chunks=strategy.chunks,
                processingMs=int((time.monotonic() - started) * 1000),
                warnings=ctx.warnings,
            ),
        )
