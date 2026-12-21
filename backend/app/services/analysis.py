"""Przypadek użycia „przeanalizuj PDF": odczyt, wywołania LLM, post-processing.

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
from app.services.passes import map_reduce, single_pass
from app.services.ports import JsonGenerator, PdfReader
from app.services.postprocessing import Context, postprocess
from app.services.structured import StructuredLlm


class AnalysisService:
    def __init__(self, settings: Settings, reader: PdfReader, generator: JsonGenerator) -> None:
        self._settings = settings
        self._reader = reader
        self._llm = StructuredLlm(generator)

    async def analyze(self, data: bytes, *, file_name: str) -> AnalysisResult:
        started = time.monotonic()
        # PyMuPDF i Tesseract blokują — poza pętlą zdarzeń, żeby serwer obsługiwał inne żądania.
        extracted = await asyncio.to_thread(self._reader.extract, data)
        return await self.analyze_extracted(extracted, file_name=file_name, started=started)

    async def analyze_extracted(
        self, extracted: ExtractedPdf, *, file_name: str, started: float | None = None
    ) -> AnalysisResult:
        settings = self._settings
        if started is None:
            started = time.monotonic()
        warnings = list(extracted.warnings)

        pages, truncated = chunking.truncate_pages(extracted.pages, settings.max_text_chars)
        if truncated:
            warnings.append(
                f"Dokument jest bardzo długi — przeanalizowano pierwsze "
                f"{settings.max_text_chars:,} znaków.".replace(",", " ")
            )

        text = chunking.build_text(pages)
        parts = (
            [text]
            if len(text) <= settings.single_pass_max_chars
            else chunking.split_into_chunks(pages, settings.chunk_chars)
        )
        # Jeden termin na całe żądanie: czas odczytu i OCR pomniejsza budżet dla modelu.
        # asyncio.timeout przycina też każde pojedyncze wywołanie (adapter ma własne 20 s),
        # więc wywołanie trwa najwyżej min(20 s, czas, który został).
        deadline = started + settings.total_timeout_s
        try:
            if deadline <= time.monotonic():
                raise TimeoutError
            async with asyncio.timeout(deadline - time.monotonic()):
                if len(parts) == 1:
                    analysis, model = await single_pass(self._llm, text)
                else:
                    analysis, model, chunk_warnings = await map_reduce(
                        self._llm,
                        parts,
                        max_parallel=settings.max_parallel_chunks,
                        map_deadline=deadline - settings.reduce_reserve_s,
                    )
                    warnings.extend(chunk_warnings)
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
                chunks=len(parts),
                processingMs=int((time.monotonic() - started) * 1000),
                warnings=ctx.warnings,
            ),
        )
