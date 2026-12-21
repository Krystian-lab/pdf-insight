"""Interfejsy (Protocol), przez które serwis analizy rozmawia ze światem zewnętrznym.

Warstwa services zależy tylko od tych protokołów. Implementacje (Gemini, PyMuPDF z OCR) są
w app.adapters i składane w jednym miejscu (app.main). Testy podstawiają atrapy bez sieci.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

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


class PdfReader(Protocol):
    """Zamienia bajty PDF na tekst stron. Synchroniczny — wołany w wątku roboczym."""

    def extract(self, data: bytes) -> ExtractedPdf: ...
