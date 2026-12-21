"""Interfejs silnika OCR, którego używa PyMuPdfReader. Implementacja: tesseract.py.

Siedzi w adapters, bo OCR to szczegół odczytu PDF — serwis analizy o nim nie wie.
Testy odczytu podstawiają atrapę i sprawdzają limity OCR bez Tesseracta.
"""

from dataclasses import dataclass
from typing import Protocol

from PIL import Image


@dataclass(frozen=True)
class OcrText:
    text: str
    confidence: float  # średnia pewność rozpoznania 0–100


class OcrError(Exception):
    """OCR jednej strony się nie udał (limit czasu, błąd silnika)."""


class OcrEngine(Protocol):
    def available(self) -> bool: ...

    def recognize(self, image: Image.Image, timeout_s: float) -> OcrText: ...
