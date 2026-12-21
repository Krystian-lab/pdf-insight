"""Wywołania LLM dla całego dokumentu: krótki tekst w jednym wywołaniu, długi — map-reduce."""

import asyncio
import time
from collections import Counter
from itertools import zip_longest

from app.domain.grounding import dedupe_strings
from app.domain.language import detect_other_language
from app.domain.schema import (
    ChunkExtraction,
    DocumentInfo,
    Entities,
    LlmAnalysis,
    ReducedOverview,
)
from app.services import prompts
from app.services.structured import StructuredLlm


def language_problems(summary: str, key_points: list[str], expected: str) -> str | None:
    """Miękka kontrola: podsumowanie i kluczowe punkty muszą być w języku dokumentu."""
    other = detect_other_language(" ".join([summary, *key_points]), expected)
    if other is None:
        return None
    return (
        f"- summary, keyPoints: written in '{other}', but document.language is '{expected}'. "
        "Write every text value in the dominant language of the document."
    )


async def single_pass(llm: StructuredLlm, text: str) -> tuple[LlmAnalysis, str]:
    tag = prompts.new_tag()
    return await llm.generate(
        LlmAnalysis,
        system=prompts.system_prompt(prompts.SYSTEM_FULL, tag),
        prompt=prompts.wrap_document(text, tag, intro="Analyze this document:"),
        schema=prompts.FULL_SCHEMA,
        soft_check=lambda r: language_problems(r.summary, r.keyPoints, r.document.language),
    )


async def map_reduce(
    llm: StructuredLlm, parts: list[str], *, max_parallel: int, map_deadline: float
) -> tuple[LlmAnalysis, str, list[str]]:
    """MAP: każdy fragment osobno, równolegle z limitem, do `map_deadline` (time.monotonic).
    REDUCE: listy scalane w kodzie, a LLM dostaje tylko streszczenia fragmentów.

    Fragmenty, które nie zdążyły albo się nie udały, są pomijane z ostrzeżeniem — częściowy
    wynik jest lepszy niż AI_TIMEOUT. Zwraca (analiza, model, ostrzeżenia)."""
    extractions, failed = await _map(llm, parts, max_parallel, map_deadline)
    warnings = []
    if failed:
        warnings.append(
            f"Nie udało się przeanalizować fragmentów dokumentu: {', '.join(map(str, failed))} "
            f"z {len(parts)}. Wynik może być niepełny."
        )
    overview, model = await _reduce(llm, extractions)
    return _merge(overview, extractions), model, warnings


async def _map(
    llm: StructuredLlm, parts: list[str], max_parallel: int, deadline: float
) -> tuple[list[ChunkExtraction], list[int]]:
    semaphore = asyncio.Semaphore(max_parallel)

    async def extract(index: int, text: str) -> ChunkExtraction:
        tag = prompts.new_tag()
        async with semaphore:
            result, _ = await llm.generate(
                ChunkExtraction,
                system=prompts.system_prompt(prompts.SYSTEM_CHUNK, tag),
                prompt=prompts.wrap_document(
                    text, tag, intro=f"Fragment {index + 1} of {len(parts)}:"
                ),
                schema=prompts.CHUNK_SCHEMA,
            )
        return result

    tasks = [asyncio.create_task(extract(i, t)) for i, t in enumerate(parts)]
    done, pending = await asyncio.wait(tasks, timeout=max(0.0, deadline - time.monotonic()))
    for task in pending:  # nie zdążyły przed terminem — czas zostaje na REDUCE
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)

    ok: list[ChunkExtraction] = []
    failed: list[int] = []
    first_error: BaseException | None = None
    for number, task in enumerate(tasks, start=1):
        if task in done and task.exception() is None:
            ok.append(task.result())
            continue
        failed.append(number)
        if first_error is None and task in done:
            first_error = task.exception()
    if not ok:
        # Nic się nie udało: pierwszy błąd, a gdy wszystko utknęło — przekroczenie czasu.
        raise first_error or TimeoutError()
    return ok, failed


async def _reduce(
    llm: StructuredLlm, extractions: list[ChunkExtraction]
) -> tuple[ReducedOverview, str]:
    digest = "\n\n".join(
        f"Fragment {i + 1}:\nsummary: {e.summary}\nhints: {e.hints.model_dump_json()}"
        for i, e in enumerate(extractions)
    )
    tag = prompts.new_tag()
    return await llm.generate(
        ReducedOverview,
        system=prompts.system_prompt(prompts.SYSTEM_REDUCE, tag),
        prompt=prompts.wrap_document(digest, tag, intro="Fragment summaries of one document:"),
        schema=prompts.REDUCE_SCHEMA,
        soft_check=lambda r: language_problems(r.summary, r.keyPoints, r.document.language),
    )


def _merge(overview: ReducedOverview, extractions: list[ChunkExtraction]) -> LlmAnalysis:
    counts = Counter(k.casefold() for e in extractions for k in dedupe_strings(e.keywords))
    chunk_keywords = sorted(
        dedupe_strings(k for e in extractions for k in e.keywords),
        key=lambda k: -counts[k.casefold()],
    )
    return LlmAnalysis(
        document=DocumentInfo.model_validate(overview.document.model_dump()),
        summary=overview.summary,
        keyPoints=overview.keyPoints,
        entities=Entities(
            organizations=[o for e in extractions for o in e.entities.organizations],
            people=[p for e in extractions for p in e.entities.people],
        ),
        # Na przemian z każdego fragmentu: późniejszy limit 25 pozycji nie może wyciąć
        # końca dokumentu (np. aneksu), jak przy prostym sklejeniu w kolejności fragmentów.
        amounts=_round_robin([e.amounts for e in extractions]),
        dates=_round_robin([e.dates for e in extractions]),
        keywords=dedupe_strings([*overview.keywords, *chunk_keywords])[:12],
    )


def _round_robin[T](lists: list[list[T]]) -> list[T]:
    """[[a1, a2], [b1], [c1, c2]] -> [a1, b1, c1, a2, c2]."""
    return [item for group in zip_longest(*lists) for item in group if item is not None]
