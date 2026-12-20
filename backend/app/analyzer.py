"""Orkiestracja analizy: tekst → LLM (jedno wywołanie albo map-reduce) → walidacja → wynik."""

import asyncio
import json
import logging
import time
from collections import Counter
from collections.abc import Callable
from typing import Protocol

from pydantic import BaseModel, ValidationError

from app import chunking, llm
from app.config import Settings
from app.errors import AppError
from app.language_check import detect_other_language
from app.pdf_reader import ExtractedPdf
from app.postprocess import (
    date_in_text,
    dedupe_amounts,
    dedupe_dates,
    dedupe_strings,
    format_amount,
    ungrounded_amounts,
)
from app.schema import (
    AnalysisResult,
    ChunkExtraction,
    DocumentInfo,
    Entities,
    FullDocumentInfo,
    LlmAnalysis,
    Meta,
    ReducedOverview,
)

log = logging.getLogger(__name__)

_MAX_ITEMS = 25


def _format_errors(exc: ValidationError) -> str:
    lines = []
    for err in exc.errors()[:10]:
        location = ".".join(str(p) for p in err["loc"]) or "(root)"
        lines.append(f"- {location}: {err['msg']}")
    return "\n".join(lines)


class _Overview(Protocol):
    summary: str
    keyPoints: list[str]
    document: DocumentInfo


def language_problems(result: _Overview) -> str | None:
    """Miękka kontrola: podsumowanie i kluczowe punkty muszą być w języku dokumentu."""
    expected = result.document.language
    other = detect_other_language(" ".join([result.summary, *result.keyPoints]), expected)
    if other is None:
        return None
    return (
        f"- summary, keyPoints: written in '{other}', but document.language is '{expected}'. "
        "Write every text value in the dominant language of the document."
    )


async def generate_validated[M: BaseModel](
    generator: llm.JsonGenerator,
    model_cls: type[M],
    *,
    system: str,
    prompt: str,
    schema: llm.JsonSchema,
    soft_check: Callable[[M], str | None] | None = None,
) -> tuple[M, str]:
    """Wywołuje LLM i waliduje wynik. Zła odpowiedź → jedna ponowna próba → AI_INVALID_RESPONSE.

    soft_check zgłasza problemy jakościowe: wymuszają ponowną próbę, ale gdy druga odpowiedź też
    ich nie usunie, zostaje przyjęta — lepszy wynik niedoskonały niż błąd dla użytkownika."""
    attempt_prompt = prompt
    for attempt in (1, 2):
        reply = await generator.generate(system=system, prompt=attempt_prompt, schema=schema)
        try:
            if not reply.text:
                raise ValueError("pusta odpowiedź modelu")
            result = model_cls.model_validate(json.loads(reply.text))
            problems = soft_check(result) if soft_check else None
            if problems is None or attempt == 2:
                if problems:
                    log.warning("Odpowiedź AI przyjęta mimo uwag: %s", problems)
                return result, reply.model
            errors = problems
        except ValidationError as exc:
            errors = _format_errors(exc)
        except ValueError as exc:  # json.JSONDecodeError dziedziczy po ValueError
            errors = f"- (root): odpowiedź nie jest poprawnym JSON-em ({exc})"
        log.warning("Niepoprawna odpowiedź AI (próba %s): %s", attempt, errors)
        attempt_prompt = prompt + llm.retry_suffix(errors)
    raise AppError("AI_INVALID_RESPONSE")


async def analyze_document(
    extracted: ExtractedPdf,
    *,
    file_name: str,
    settings: Settings,
    generator: llm.JsonGenerator,
) -> AnalysisResult:
    started = time.monotonic()
    warnings = list(extracted.warnings)

    pages, truncated = chunking.truncate_pages(extracted.pages, settings.max_text_chars)
    if truncated:
        warnings.append(
            f"Dokument jest bardzo długi — przeanalizowano pierwsze {settings.max_text_chars:,} "
            "znaków.".replace(",", " ")
        )
    full_text = chunking.build_text(pages)

    try:
        async with asyncio.timeout(settings.total_timeout_s):
            if len(full_text) <= settings.single_pass_max_chars:
                analysis, model = await _single_pass(full_text, generator)
                chunks = 1
            else:
                parts = chunking.split_into_chunks(pages, settings.chunk_chars)
                analysis, model = await _map_reduce(parts, generator, settings)
                chunks = len(parts)
    except TimeoutError as exc:
        raise AppError("AI_TIMEOUT") from exc

    amounts = dedupe_amounts(analysis.amounts)[:_MAX_ITEMS]
    # Bez znaczników [[STRONA n]] — numery stron nie mogą „potwierdzać" kwot.
    source_text = "\n".join(p.text for p in pages)
    for amount in ungrounded_amounts(amounts, source_text):
        warnings.append(
            f"Kwoty {format_amount(amount)} ({amount.context}) nie znaleziono dosłownie w "
            "tekście — mogła zostać wyliczona przez model. Sprawdź ją w dokumencie."
        )
    # Data bez dnia w tekście („wrzesień 2025") to wymysł modelu, nie fakt — odrzucamy ją, zanim
    # zajmie miejsce na liście ograniczonej do 25 pozycji.
    dates = [d for d in analysis.dates if date_in_text(d.date, source_text)]
    if len(dates) < len(analysis.dates):
        log.info("Odrzucono %s dat bez pokrycia w tekście", len(analysis.dates) - len(dates))

    return AnalysisResult(
        document=FullDocumentInfo(
            **analysis.document.model_dump(),
            fileName=file_name,
            pages=extracted.page_count,
        ),
        summary=analysis.summary,
        keyPoints=analysis.keyPoints,
        entities=Entities(
            organizations=dedupe_strings(analysis.entities.organizations),
            people=dedupe_strings(analysis.entities.people),
        ),
        amounts=amounts,
        dates=dedupe_dates(dates, limit=_MAX_ITEMS),
        keywords=dedupe_strings(analysis.keywords),
        meta=Meta(
            model=model,
            ocrPages=extracted.ocr_pages,
            skippedPages=extracted.skipped_pages,
            chunks=chunks,
            processingMs=int((time.monotonic() - started) * 1000),
            warnings=warnings,
        ),
    )


async def _single_pass(text: str, generator: llm.JsonGenerator) -> tuple[LlmAnalysis, str]:
    tag = llm.new_tag()
    return await generate_validated(
        generator,
        LlmAnalysis,
        system=llm.system_prompt(llm.SYSTEM_FULL, tag),
        prompt=llm.wrap_document(text, tag, intro="Analyze this document:"),
        schema=llm.FULL_SCHEMA,
        soft_check=language_problems,
    )


async def _map_reduce(
    parts: list[str], generator: llm.JsonGenerator, settings: Settings
) -> tuple[LlmAnalysis, str]:
    semaphore = asyncio.Semaphore(settings.max_parallel_chunks)

    async def extract(index: int, text: str) -> tuple[ChunkExtraction, str]:
        tag = llm.new_tag()
        async with semaphore:
            return await generate_validated(
                generator,
                ChunkExtraction,
                system=llm.system_prompt(llm.SYSTEM_CHUNK, tag),
                prompt=llm.wrap_document(text, tag, intro=f"Fragment {index + 1} of {len(parts)}:"),
                schema=llm.CHUNK_SCHEMA,
            )

    mapped = await asyncio.gather(*(extract(i, t) for i, t in enumerate(parts)))
    extractions = [m for m, _ in mapped]

    # REDUCE: listy scalamy w kodzie, LLM dostaje tylko streszczenia fragmentów i metadane.
    digest = "\n\n".join(
        f"Fragment {i + 1}:\nsummary: {e.summary}\nhints: {e.hints.model_dump_json()}"
        for i, e in enumerate(extractions)
    )
    tag = llm.new_tag()
    overview, model = await generate_validated(
        generator,
        ReducedOverview,
        system=llm.system_prompt(llm.SYSTEM_REDUCE, tag),
        prompt=llm.wrap_document(digest, tag, intro="Fragment summaries of one document:"),
        schema=llm.REDUCE_SCHEMA,
        soft_check=language_problems,
    )

    keyword_counts = Counter(k.casefold() for e in extractions for k in dedupe_strings(e.keywords))
    chunk_keywords = sorted(
        dedupe_strings(k for e in extractions for k in e.keywords),
        key=lambda k: -keyword_counts[k.casefold()],
    )
    analysis = LlmAnalysis(
        document=DocumentInfo.model_validate(overview.document.model_dump()),
        summary=overview.summary,
        keyPoints=overview.keyPoints,
        entities=Entities(
            organizations=[o for e in extractions for o in e.entities.organizations],
            people=[p for e in extractions for p in e.entities.people],
        ),
        amounts=[a for e in extractions for a in e.amounts],
        dates=[d for e in extractions for d in e.dates],
        keywords=dedupe_strings([*overview.keywords, *chunk_keywords])[:12],
    )
    return analysis, model
