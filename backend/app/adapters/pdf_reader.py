"""Adapter PdfReader: tekst z warstwy tekstowej PyMuPDF, a dla stron bez niej — OCR.

Silnik OCR przychodzi z zewnątrz (OcrEngine z ocr.py) — ten moduł decyduje tylko,
KTÓRE strony rozpoznać, w jakim budżecie czasu i jakie ostrzeżenia z tego wynikają.
"""

import io
import logging
import math
import re
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, wait

import pymupdf
from PIL import Image

from app.adapters.ocr import OcrEngine, OcrError
from app.config import Settings
from app.domain.document import ExtractedPdf, PageText
from app.domain.errors import AppError

log = logging.getLogger(__name__)

_MANY_SPACES = re.compile(r"[ \t]{4,}")
# Edytory zapisują twarde spacje i miękkie dywizy (U+00AD) — w tekście dla modelu i w wyniku
# („Klimat\xadPro") wyglądałyby jak błędy. Dywiz na końcu wiersza to przeniesienie wyrazu.
_SOFT_HYPHEN_EOL = re.compile("\u00ad[ \t]*\n[ \t]*")
_HARD_SPACES = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2007": " ", "\u00ad": "-"})


def clean_text(text: str) -> str:
    text = _SOFT_HYPHEN_EOL.sub("", text).translate(_HARD_SPACES)
    return _MANY_SPACES.sub("   ", text).strip()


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


class PyMuPdfReader:
    def __init__(self, settings: Settings, ocr: OcrEngine) -> None:
        self._settings = settings
        self._ocr = ocr

    def extract(self, data: bytes) -> ExtractedPdf:
        settings = self._settings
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
                # sort=True zachowuje układ kolumn, ale dokleja długie ciągi spacji — skracamy je.
                text = clean_text(doc[index].get_text("text", sort=True))
                if len(text) >= settings.ocr_min_page_chars:
                    texts[index + 1] = text
                else:
                    needs_ocr.append(index + 1)

            result = ExtractedPdf(page_count=doc.page_count, pages=[])
            if needs_ocr:
                self._run_ocr(doc, needs_ocr, texts, result)
            # MuPDF „naprawia" uszkodzone pliki po cichu; bez treści to plik nieczytelny.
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
        self,
        doc: pymupdf.Document,
        candidates: list[int],
        texts: dict[int, str],
        result: ExtractedPdf,
    ) -> None:
        settings = self._settings
        if not settings.ocr_enabled or not self._ocr.available():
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
                pool.submit(self._ocr.recognize, img, remaining): n for n, img in images.items()
            }
            done, not_done = wait(futures, timeout=remaining)
            for future in not_done:
                future.cancel()
                timed_out.append(futures[future])
            for future in done:
                n = futures[future]
                try:
                    ocr = future.result()
                except OcrError as exc:
                    log.warning("OCR strony %s nieudany: %s", n, exc)
                    timed_out.append(n)
                    continue
                # ocr_min_page_chars decyduje tylko, czy uruchomić OCR. Krótka strona ze skanu
                # (np. same podpisy) to wciąż treść — pomijamy jedynie strony bez liter i cyfr.
                if _alnum_count(ocr.text) < _MIN_OCR_ALNUM:
                    continue
                texts[n] = ocr.text
                result.ocr_pages.append(n)
                if ocr.confidence < 60:
                    low_quality.append(n)

        result.ocr_pages.sort()
        skipped = sorted(over_limit + timed_out)
        result.skipped_pages.extend(skipped)
        if result.ocr_pages:
            result.warnings.append(
                f"{_pages_subject(result.ocr_pages)} odczytano przez OCR — tekst może zawierać "
                "błędy."
            )
        if low_quality:
            result.warnings.append(f"Niska jakość skanu na stronach {_pages(sorted(low_quality))}.")
        if skipped:
            result.warnings.append(
                f"{_pages_subject(skipped)} pominięto (limit OCR: {settings.ocr_max_pages} stron / "
                f"{settings.ocr_time_budget_s:.0f} s)."
            )


_MIN_OCR_ALNUM = 3


def _alnum_count(text: str) -> int:
    return sum(ch.isalnum() for ch in text)


def _pages(numbers: list[int]) -> str:
    return ", ".join(str(n) for n in numbers)


def _pages_subject(numbers: list[int]) -> str:
    """Podmiot zdania w poprawnej liczbie: „Stronę 11” albo „Strony 3, 4”."""
    return f"{'Stronę' if len(numbers) == 1 else 'Strony'} {_pages(numbers)}"
