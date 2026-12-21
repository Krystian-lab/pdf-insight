"""Dokument po odczycie: tekst stron niezależny od tego, czym go odczytano (PyMuPDF, OCR)."""

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class PageText:
    number: int  # numeracja od 1, jak w przeglądarce PDF
    text: str
    source: Literal["text", "ocr"]


@dataclass
class ExtractedPdf:
    page_count: int
    pages: list[PageText]
    ocr_pages: list[int] = field(default_factory=list)
    skipped_pages: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages)


PDF_SIGNATURE = b"%PDF-"


def has_pdf_signature(data: bytes) -> bool:
    # Specyfikacja dopuszcza śmieci przed nagłówkiem — szukamy go w pierwszym 1 KB.
    return PDF_SIGNATURE in data[:1024]
