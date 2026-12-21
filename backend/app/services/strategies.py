"""Strategie analizy: krótki dokument w jednym wywołaniu, długi — map-reduce.

Strategy: AnalysisService nie wie, jak dokument jest dzielony; wybiera strategię fabryką
`choose_strategy` i woła `run`. Nowy sposób (np. analiza pierwszych stron + spisu treści)
to nowa klasa, bez zmian w serwisie.
"""

import asyncio
from collections import Counter
from itertools import zip_longest
from typing import Protocol

from app.config import Settings
from app.domain.document import PageText
from app.domain.grounding import dedupe_strings
from app.domain.language import detect_other_language
from app.domain.schema import (
    ChunkExtraction,
    DocumentInfo,
    Entities,
    LlmAnalysis,
    ReducedOverview,
)
from app.services import chunking, prompts
from app.services.structured import StructuredLlm


class _Overview(Protocol):
    # Właściwości tylko do odczytu, bo modele domenowe są frozen.
    @property
    def summary(self) -> str: ...
    @property
    def keyPoints(self) -> list[str]: ...
    @property
    def document(self) -> DocumentInfo: ...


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


class AnalysisStrategy(Protocol):
    @property
    def chunks(self) -> int: ...

    @property
    def warnings(self) -> list[str]: ...

    async def run(self, llm: StructuredLlm) -> tuple[LlmAnalysis, str]: ...


class SinglePass:
    def __init__(self, text: str) -> None:
        self._text = text

    @property
    def warnings(self) -> list[str]:
        return []

    @property
    def chunks(self) -> int:
        return 1

    async def run(self, llm: StructuredLlm) -> tuple[LlmAnalysis, str]:
        tag = prompts.new_tag()
        return await llm.generate(
            LlmAnalysis,
            system=prompts.system_prompt(prompts.SYSTEM_FULL, tag),
            prompt=prompts.wrap_document(self._text, tag, intro="Analyze this document:"),
            schema=prompts.FULL_SCHEMA,
            soft_check=language_problems,
        )


class MapReduce:
    """MAP: każdy fragment osobno (równolegle, z limitem). REDUCE: listy scalane w kodzie,
    a LLM dostaje tylko streszczenia fragmentów i metadane — mniej tokenów, mniej halucynacji."""

    def __init__(self, parts: list[str], max_parallel: int) -> None:
        self._parts = parts
        self._max_parallel = max_parallel
        self._warnings: list[str] = []

    @property
    def warnings(self) -> list[str]:
        return list(self._warnings)

    @property
    def chunks(self) -> int:
        return len(self._parts)

    async def run(self, llm: StructuredLlm) -> tuple[LlmAnalysis, str]:
        extractions = await self._map(llm)
        overview, model = await self._reduce(llm, extractions)
        return self._merge(overview, extractions), model

    async def _map(self, llm: StructuredLlm) -> list[ChunkExtraction]:
        semaphore = asyncio.Semaphore(self._max_parallel)
        total = len(self._parts)

        async def extract(index: int, text: str) -> ChunkExtraction:
            tag = prompts.new_tag()
            async with semaphore:
                result, _ = await llm.generate(
                    ChunkExtraction,
                    system=prompts.system_prompt(prompts.SYSTEM_CHUNK, tag),
                    prompt=prompts.wrap_document(
                        text, tag, intro=f"Fragment {index + 1} of {total}:"
                    ),
                    schema=prompts.CHUNK_SCHEMA,
                )
            return result

        results = await asyncio.gather(
            *(extract(i, t) for i, t in enumerate(self._parts)), return_exceptions=True
        )
        ok = [r for r in results if isinstance(r, ChunkExtraction)]
        failed = [i + 1 for i, r in enumerate(results) if not isinstance(r, ChunkExtraction)]
        if not ok:
            # Nic się nie udało — przekazujemy pierwszy błąd (np. LlmCallError, AppError).
            first = next(r for r in results if isinstance(r, BaseException))
            raise first
        if failed:
            # Jeden nieudany fragment nie przekreśla analizy, ale użytkownik musi o tym wiedzieć.
            listed = ", ".join(map(str, failed))
            self._warnings.append(
                f"Nie udało się przeanalizować fragmentów dokumentu: {listed} z {total}. "
                "Wynik może być niepełny."
            )
        return ok

    @staticmethod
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
            soft_check=language_problems,
        )

    @staticmethod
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


def choose_strategy(pages: list[PageText], settings: Settings) -> AnalysisStrategy:
    """Factory: dobór strategii do długości tekstu."""
    text = chunking.build_text(pages)
    if len(text) <= settings.single_pass_max_chars:
        return SinglePass(text)
    return MapReduce(
        chunking.split_into_chunks(pages, settings.chunk_chars), settings.max_parallel_chunks
    )
