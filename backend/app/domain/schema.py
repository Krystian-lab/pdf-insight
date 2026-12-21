"""Kontrakt wyniku analizy (sekcja 04 briefu).

Nazwy pól są w camelCase, bo dokładnie tak wyglądają klucze w JSON-ie. Zasady walidacji muszą
pozostać zgodne z frontend/src/lib/schema.ts — pilnują tego wspólne pliki shared/fixtures.
"""

import math
import re
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.domain.iso_codes import CURRENCY_CODES, LANGUAGE_CODES
from app.domain.sentences import count_sentences

DocumentType = Literal["faktura", "umowa", "oferta", "raport", "inne"]

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _iso_date(value: str) -> str:
    if not _ISO_DATE.match(value):
        raise ValueError("data musi mieć format RRRR-MM-DD")
    date.fromisoformat(value)  # odrzuca np. 2026-02-30
    return value


def _language(value: str) -> str:
    if value not in LANGUAGE_CODES:
        raise ValueError("język musi być kodem ISO 639-1, np. 'pl'")
    return value


def _currency(value: str) -> str:
    if value not in CURRENCY_CODES:
        raise ValueError("waluta musi być kodem ISO 4217, np. 'PLN'")
    return value


def _summary(value: str) -> str:
    n = count_sentences(value)
    if not 3 <= n <= 5:
        raise ValueError(f"podsumowanie musi mieć 3–5 zdań, ma {n}")
    return value


def _finite(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("kwota musi być liczbą skończoną")
    return value


IsoDate = Annotated[str, AfterValidator(_iso_date)]
Language = Annotated[str, AfterValidator(_language)]
Currency = Annotated[str, AfterValidator(_currency)]
Summary = Annotated[str, AfterValidator(_summary)]
NonEmpty = Annotated[str, Field(min_length=1)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True, frozen=True)


class Entities(_Model):
    organizations: list[NonEmpty]
    people: list[NonEmpty]


class Amount(_Model):
    value: Annotated[float, AfterValidator(_finite), Field(ge=0, strict=True)]
    currency: Currency
    context: NonEmpty


class DateItem(_Model):
    date: IsoDate
    context: NonEmpty


class DocumentInfo(_Model):
    language: Language
    type: DocumentType
    title: NonEmpty | None
    date: IsoDate | None


class FullDocumentInfo(DocumentInfo):
    fileName: NonEmpty
    pages: Annotated[int, Field(ge=1)]


class _AnalysisBody(_Model):
    summary: Summary
    keyPoints: Annotated[list[NonEmpty], Field(min_length=3, max_length=7)]
    entities: Entities
    amounts: list[Amount]
    dates: list[DateItem]
    keywords: list[NonEmpty]


class LlmAnalysis(_AnalysisBody):
    """To, co zwraca model. fileName i pages ustala kod, nie LLM."""

    document: DocumentInfo


class Meta(_Model):
    model: str
    ocrPages: list[int]
    skippedPages: list[int]
    chunks: Annotated[int, Field(ge=1)]
    processingMs: Annotated[int, Field(ge=0)]
    warnings: list[str]


class AnalysisResult(_AnalysisBody):
    """Pełna odpowiedź API: schemat z briefu + dodane pole meta."""

    document: FullDocumentInfo
    meta: Meta | None = None


# ---- Wyniki częściowe dla długich dokumentów (map-reduce) -----------------------------------


class ChunkHints(_Model):
    language: Language | None
    type: DocumentType | None
    title: NonEmpty | None
    date: IsoDate | None


class ChunkExtraction(_Model):
    summary: NonEmpty
    hints: ChunkHints
    entities: Entities
    amounts: list[Amount]
    dates: list[DateItem]
    keywords: list[NonEmpty]


class ReducedOverview(_Model):
    document: DocumentInfo
    summary: Summary
    keyPoints: Annotated[list[NonEmpty], Field(min_length=3, max_length=7)]
    keywords: list[NonEmpty]
