"""Porty (architektura heksagonalna): interfejsy, których potrzebuje logika aplikacji.

Warstwa services zależy tylko od tych protokołów. Implementacje — Gemini, Tesseract, PyMuPDF —
są w app.adapters i składane w jednym miejscu (app.main). Dzięki temu zmiana dostawcy LLM albo
silnika OCR nie dotyka logiki analizy, a testy podstawiają atrapy bez sieci i bez Tesseracta.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from app.domain.document import ExtractedPdf

# Wartość JSON — rekurencyjnie, bez Any. Mapping/Sequence (kowariantne) zamiast dict/list,
# żeby zagnieżdżone schematy dało się składać bez rzutowania.
type JsonValue = str | int | float | bool | Sequence[JsonValue] | Mapping[str, JsonValue] | None
JsonSchema = Mapping[str, JsonValue]


@dataclass(frozen=True)
class GeneratedText:
    text: str | None
    model: str


class LlmCallError(Exception):
    """Błąd wywołania modelu, niezależny od SDK dostawcy. `status` ma znaczenie jak w HTTP."""

    def __init__(self, status: int, model: str) -> None:
        super().__init__(f"{model}: HTTP {status}")
        self.status = status
        self.model = model


class JsonGenerator(Protocol):
    """Model językowy zwracający JSON zgodny ze schematem (structured output)."""

    async def generate(self, *, system: str, prompt: str, schema: JsonSchema) -> GeneratedText: ...


@dataclass(frozen=True)
class OcrText:
    text: str
    confidence: float  # średnia pewność rozpoznania 0–100


class OcrError(Exception):
    """OCR jednej strony się nie udał (limit czasu, błąd silnika)."""


class OcrEngine(Protocol):
    def available(self) -> bool: ...

    def recognize(self, image: Image.Image, timeout_s: float) -> OcrText: ...


class PdfReader(Protocol):
    """Zamienia bajty PDF na tekst stron. Synchroniczny — wołany w wątku roboczym."""

    def extract(self, data: bytes) -> ExtractedPdf: ...
