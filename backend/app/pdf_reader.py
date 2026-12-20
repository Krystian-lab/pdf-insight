"""Odczyt PDF: tekst z warstwy tekstowej, a dla stron bez niej — OCR Tesseractem."""

import io
import logging
import math
import re
import shutil
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Literal

import pymupdf
import pytesseract
from PIL import Image

from app.config import Settings
from app.errors import AppError

log = logging.getLogger(__name__)

PDF_SIGNATURE = b"%PDF-"
_MANY_SPACES = re.compile(r"[ \t]{4,}")
# Edytory zapisują twarde spacje i miękkie dywizy (U+00AD) — w tekście dla modelu i w wyniku
# („Klimat\xadPro") wyglądałyby jak błędy. Dywiz na końcu wiersza to przeniesienie wyrazu.
_SOFT_HYPHEN_EOL = re.compile("\u00ad[ \t]*\n[ \t]*")
_HARD_SPACES = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2007": " ", "\u00ad": "-"})


def clean_text(text: str) -> str:
    text = _SOFT_HYPHEN_EOL.sub("", text).translate(_HARD_SPACES)
    return _MANY_SPACES.sub("   ", text).strip()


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


def has_pdf_signature(data: bytes) -> bool:
    # Specyfikacja dopuszcza śmieci przed nagłówkiem — szukamy go w pierwszym 1 KB.
    return PDF_SIGNATURE in data[:1024]


def _open(data: bytes) -> pymupdf.Document:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # PyMuPDF rzuca różne typy błędów dla uszkodzonych plików
        raise AppError("PDF_UNREADABLE") from exc
    if doc.needs_pass and not doc.authenticate(""):
        doc.close()
        raise AppError("PDF_UNREADABLE")
    return doc


# Limity chroniące RAM przed złośliwymi plikami: 10 MB pliku może po dekompresji zająć
# dziesiątki GB (bomba zlib), a jedna strona 200×200 cali renderowana do OCR — kilka GB.
MAX_STREAM_BYTES = 128 * 1024 * 1024
MAX_TOTAL_STREAM_BYTES = 512 * 1024 * 1024
MAX_IMAGE_PIXELS = 100_000_000
MAX_RENDER_PIXELS = 40_000_000  # A3 w 300 dpi to ok. 17,4 Mpx


def _inflated_size(raw: bytes, cap: int) -> int:
    """Rozmiar po dekompresji zlib liczony porcjami — nigdy nie trzyma w pamięci więcej niż 1 MB.
    Zwraca wartość > cap, gdy limit został przekroczony."""
    inflater = zlib.decompressobj()
    total = 0
    data = raw
    while data:
        try:
            chunk = inflater.decompress(data, 1 << 20)
        except zlib.error:
            return total  # uszkodzony strumień: MuPDF sam go odrzuci albo pominie
        total += len(chunk)
        if total > cap:
            return total
        data = inflater.unconsumed_tail
    return total


def check_resource_limits(doc: pymupdf.Document) -> None:
    """Odrzuca PDF-y, których przetworzenie zajęłoby nieproporcjonalnie dużo pamięci."""
    total = 0
    for xref in range(1, doc.xref_length()):
        if not doc.xref_is_stream(xref):
            continue
        if doc.xref_get_key(xref, "Subtype")[1] == "/Image":
            width, height = (doc.xref_get_key(xref, key)[1] for key in ("Width", "Height"))
            if width.isdigit() and height.isdigit() and int(width) * int(height) > MAX_IMAGE_PIXELS:
                raise AppError("PDF_UNREADABLE")
        filters = doc.xref_get_key(xref, "Filter")[1]
        if not filters.lstrip("[ ").startswith("/FlateDecode"):
            continue
        size = _inflated_size(doc.xref_stream_raw(xref), MAX_STREAM_BYTES)
        total += size
        if size > MAX_STREAM_BYTES or total > MAX_TOTAL_STREAM_BYTES:
            log.warning("PDF odrzucony: strumień %s rozpakowuje się do ponad %s B", xref, size)
            raise AppError("PDF_UNREADABLE")


def _render(page: pymupdf.Page, dpi: int) -> Image.Image:
    zoom = dpi / 72
    area = page.rect.width * page.rect.height
    if area * zoom * zoom > MAX_RENDER_PIXELS:
        zoom = math.sqrt(MAX_RENDER_PIXELS / area) * 0.99  # zapas na zaokrąglenie w górę
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY)
    return Image.open(io.BytesIO(pix.tobytes("png")))


def _ocr(image: Image.Image, languages: str, timeout_s: float) -> tuple[str, float]:
    """Zwraca (tekst, średnia pewność 0–100). Tekst składany jest z wierszy Tesseracta."""
    data = pytesseract.image_to_data(
        image,
        lang=languages,
        config="--psm 3",
        output_type=pytesseract.Output.DICT,
        timeout=max(1, int(timeout_s)),
    )
    lines: dict[tuple[int, int, int], list[str]] = {}
    confidences: list[float] = []
    for i, word in enumerate(data["text"]):
        word = word.strip()
        conf = float(data["conf"][i])
        if not word or conf < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        confidences.append(conf)
    text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return text, mean_conf


def tesseract_available(settings: Settings) -> bool:
    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    return shutil.which(settings.tesseract_cmd or "tesseract") is not None


def extract_pdf(data: bytes, settings: Settings) -> ExtractedPdf:
    doc = _open(data)
    try:
        if doc.page_count == 0:
            raise AppError("PDF_UNREADABLE")
        if doc.page_count > settings.max_pages:
            raise AppError("TOO_MANY_PAGES")
        check_resource_limits(doc)

        texts: dict[int, str] = {}
        needs_ocr: list[int] = []
        for index in range(doc.page_count):
            page = doc[index]
            # sort=True zachowuje układ kolumn, ale dokleja długie ciągi spacji — skracamy je.
            text = clean_text(page.get_text("text", sort=True))
            if len(text) >= settings.ocr_min_page_chars:
                texts[index + 1] = text
            else:
                needs_ocr.append(index + 1)

        result = ExtractedPdf(page_count=doc.page_count, pages=[])
        if needs_ocr:
            _run_ocr(doc, needs_ocr, texts, result, settings)
        # MuPDF „naprawia" uszkodzone pliki po cichu; bez treści to plik nieczytelny, nie pusty.
        repaired = doc.is_repaired
    finally:
        doc.close()

    ocr_set = set(result.ocr_pages)
    result.pages = [
        PageText(number=n, text=texts[n], source="ocr" if n in ocr_set else "text")
        for n in sorted(texts)
    ]
    if not result.pages:
        raise AppError("PDF_UNREADABLE" if repaired else "NO_CONTENT")
    return result


def _run_ocr(
    doc: pymupdf.Document,
    candidates: list[int],
    texts: dict[int, str],
    result: ExtractedPdf,
    settings: Settings,
) -> None:
    if not settings.ocr_enabled or not tesseract_available(settings):
        result.skipped_pages.extend(candidates)
        result.warnings.append(
            f"Strony bez warstwy tekstowej ({_pages(candidates)}) zostały pominięte — OCR "
            "jest niedostępny."
        )
        return

    to_ocr = candidates[: settings.ocr_max_pages]
    over_limit = candidates[settings.ocr_max_pages :]

    started = time.monotonic()
    # PyMuPDF nie jest bezpieczny wątkowo — renderujemy sekwencyjnie, OCR równolegle.
    images = {n: _render(doc[n - 1], settings.ocr_dpi) for n in to_ocr}
    remaining = max(1.0, settings.ocr_time_budget_s - (time.monotonic() - started))

    timed_out: list[int] = []
    low_quality: list[int] = []
    with ThreadPoolExecutor(max_workers=settings.ocr_workers) as pool:
        futures = {
            pool.submit(_ocr, img, settings.ocr_languages, remaining): n
            for n, img in images.items()
        }
        done, not_done = wait(futures, timeout=remaining)
        for future in not_done:
            future.cancel()
            timed_out.append(futures[future])
        for future in done:
            n = futures[future]
            try:
                text, conf = future.result()
            except (RuntimeError, pytesseract.TesseractError) as exc:
                log.warning("OCR strony %s nieudany: %s", n, type(exc).__name__)
                timed_out.append(n)
                continue
            # ocr_min_page_chars decyduje tylko, czy uruchomić OCR. Krótka strona ze skanu
            # (np. same podpisy) to wciąż treść — pomijamy jedynie strony bez liter i cyfr.
            if _alnum_count(text) < _MIN_OCR_ALNUM:
                continue
            texts[n] = text
            result.ocr_pages.append(n)
            if conf < 60:
                low_quality.append(n)

    result.ocr_pages.sort()
    skipped = sorted(over_limit + timed_out)
    result.skipped_pages.extend(skipped)
    if result.ocr_pages:
        result.warnings.append(
            f"Strony {_pages(result.ocr_pages)} odczytano przez OCR — tekst może zawierać błędy."
        )
    if low_quality:
        result.warnings.append(f"Niska jakość skanu na stronach {_pages(sorted(low_quality))}.")
    if skipped:
        result.warnings.append(
            f"Strony {_pages(skipped)} pominięto (limit OCR: {settings.ocr_max_pages} stron / "
            f"{settings.ocr_time_budget_s:.0f} s)."
        )


_MIN_OCR_ALNUM = 3


def _alnum_count(text: str) -> int:
    return sum(ch.isalnum() for ch in text)


def _pages(numbers: list[int]) -> str:
    return ", ".join(str(n) for n in numbers)
