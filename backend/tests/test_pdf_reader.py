import pymupdf
import pytest

from app.adapters import pdf_reader
from app.adapters.pdf_reader import PyMuPdfReader, clean_text
from app.adapters.tesseract import TesseractOcr
from app.config import Settings
from app.domain.document import ExtractedPdf, has_pdf_signature
from app.domain.errors import AppError
from app.services.ports import OcrError, OcrText
from tests.conftest import make_pdf


def extract_pdf(data: bytes, settings: Settings) -> ExtractedPdf:
    ocr = TesseractOcr(settings.ocr_languages, settings.tesseract_cmd)
    return PyMuPdfReader(settings, ocr).extract(data)


class FakeOcr:
    """Atrapa portu OcrEngine — logika OCR (limity, ostrzeżenia) testowana bez Tesseracta."""

    def __init__(self, *results: OcrText | Exception, available: bool = True) -> None:
        self._results = list(results)
        self._available = available

    def available(self) -> bool:
        return self._available

    def recognize(self, image: object, timeout_s: float) -> OcrText:
        result = self._results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


TEXT = "Umowa ramowa nr 14/2026 o wdrozenie systemu CRM. Kwota 184 500,00 zl netto."


def test_signature() -> None:
    assert has_pdf_signature(b"%PDF-1.7\n...")
    assert not has_pdf_signature(b"PK\x03\x04 zip")


def test_extracts_text_pages(settings: Settings) -> None:
    result = extract_pdf(make_pdf([TEXT, "Druga strona " * 5]), settings)
    assert result.page_count == 2
    assert [p.number for p in result.pages] == [1, 2]
    assert "184 500,00" in result.pages[0].text
    assert result.ocr_pages == []


def test_garbage_is_unreadable(settings: Settings) -> None:
    with pytest.raises(AppError) as exc:
        extract_pdf(b"%PDF-1.4 this is not really a pdf", settings)
    assert exc.value.code == "PDF_UNREADABLE"


def test_encrypted_pdf_is_unreadable(settings: Settings) -> None:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), TEXT)
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="o")
    with pytest.raises(AppError) as exc:
        extract_pdf(data, settings)
    assert exc.value.code == "PDF_UNREADABLE"


def test_too_many_pages(settings: Settings) -> None:
    settings.max_pages = 2
    with pytest.raises(AppError) as exc:
        extract_pdf(make_pdf([TEXT] * 3), settings)
    assert exc.value.code == "TOO_MANY_PAGES"


def test_scan_without_ocr_is_skipped_with_warning(settings: Settings) -> None:
    settings.ocr_enabled = False
    result = extract_pdf(
        make_pdf([TEXT, "ANEKS NR 1 abonament 13 100 PLN"], image_pages=frozenset({2})), settings
    )
    assert result.skipped_pages == [2]
    assert [p.number for p in result.pages] == [1]
    assert any("pominięte" in w for w in result.warnings)


def test_only_scans_without_ocr_has_no_content(settings: Settings) -> None:
    settings.ocr_enabled = False
    with pytest.raises(AppError) as exc:
        extract_pdf(make_pdf(["SKAN"], image_pages=frozenset({1})), settings)
    assert exc.value.code == "NO_CONTENT"


needs_tesseract = pytest.mark.skipif(
    not TesseractOcr("pol+eng").available(),
    reason="Tesseract nie jest zainstalowany (test uruchamia się w CI i w Dockerze)",
)


@needs_tesseract
def test_ocr_reads_scanned_page(settings: Settings) -> None:
    pdf = make_pdf([TEXT, "ANEKS NR 1 abonament 13100 PLN"], image_pages=frozenset({2}))
    result = extract_pdf(pdf, settings)
    assert result.ocr_pages == [2]
    ocr_page = next(p for p in result.pages if p.number == 2)
    assert ocr_page.source == "ocr"
    assert "ANEKS" in ocr_page.text
    assert "13100" in ocr_page.text


@needs_tesseract
def test_ocr_page_limit(settings: Settings) -> None:
    settings.ocr_max_pages = 1
    pdf = make_pdf(["SKAN PIERWSZY", "SKAN DRUGI"], image_pages=frozenset({1, 2}))
    result = extract_pdf(pdf, settings)
    assert result.ocr_pages == [1]
    assert result.skipped_pages == [2]


@needs_tesseract
def test_short_scanned_page_is_kept(settings: Settings) -> None:
    pdf = make_pdf([TEXT, "PODPISY"], image_pages=frozenset({2}))
    result = extract_pdf(pdf, settings)
    assert result.ocr_pages == [2]


@needs_tesseract
def test_blank_scanned_page_is_ignored(settings: Settings) -> None:
    pdf = make_pdf([TEXT, ""], image_pages=frozenset({2}))
    result = extract_pdf(pdf, settings)
    assert result.ocr_pages == []
    assert [p.number for p in result.pages] == [1]


def test_truncated_pdf_is_unreadable_not_empty(settings: Settings) -> None:
    pdf = make_pdf([TEXT])
    with pytest.raises(AppError) as exc:
        extract_pdf(pdf[: len(pdf) // 3], settings)
    assert exc.value.code == "PDF_UNREADABLE"


def test_clean_text_normalises_hard_spaces_and_soft_hyphens() -> None:
    raw = "Klimat\u00adPro\u00a0sp.\u00a0z\u00a0o.o.\nwyna\u00ad\ngrodzenie 1\u202f250\u00a0zł"
    assert clean_text(raw) == "Klimat-Pro sp. z o.o.\nwynagrodzenie 1 250 zł"


def test_decompression_bomb_is_rejected(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf_reader, "MAX_STREAM_BYTES", 1024 * 1024)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Umowa sprzedaży z ceną 1 000 zł do zapłaty w terminie.")
    content = page.get_contents()[0]
    doc.update_stream(content, doc.xref_stream(content) + b" " * (4 * 1024 * 1024))
    data = doc.tobytes(deflate=True)
    assert len(data) < 64 * 1024  # mały plik, który rozpakowuje się do 4 MB
    with pytest.raises(AppError) as err:
        extract_pdf(data, settings)
    assert err.value.code == "PDF_UNREADABLE"


def test_image_with_absurd_dimensions_is_rejected(settings: Settings) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Umowa sprzedaży z ceną 1 000 zł do zapłaty w terminie.")
    xref = doc.get_new_xref()
    doc.update_object(
        xref,
        "<< /Type /XObject /Subtype /Image /Width 60000 /Height 60000 "
        "/ColorSpace /DeviceGray /BitsPerComponent 8 >>",
    )
    doc.update_stream(xref, b"\x00")
    with pytest.raises(AppError) as err:
        extract_pdf(doc.tobytes(), settings)
    assert err.value.code == "PDF_UNREADABLE"


def test_huge_page_is_rendered_within_pixel_budget() -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=14400, height=14400)  # maksymalny rozmiar strony PDF
    image = pdf_reader._render(page, 300)
    assert image.width * image.height <= pdf_reader.MAX_RENDER_PIXELS


def test_scanned_page_goes_through_ocr_port(settings: Settings) -> None:
    pdf = make_pdf([TEXT, "skan"], image_pages=frozenset({2}))
    result = PyMuPdfReader(settings, FakeOcr(OcrText("ANEKS NR 1 13100 PLN", 91.0))).extract(pdf)
    assert result.ocr_pages == [2]
    assert result.pages[1].text == "ANEKS NR 1 13100 PLN"
    assert result.pages[1].source == "ocr"
    assert any("odczytano przez OCR" in w for w in result.warnings)


def test_page_subject_uses_singular_for_one_page() -> None:
    from app.adapters.pdf_reader import _pages_subject

    assert _pages_subject([11]) == "Stronę 11"
    assert _pages_subject([3, 4]) == "Strony 3, 4"


def test_low_confidence_ocr_is_flagged(settings: Settings) -> None:
    pdf = make_pdf([TEXT, "skan"], image_pages=frozenset({2}))
    result = PyMuPdfReader(settings, FakeOcr(OcrText("ANEKS NR 1", 42.0))).extract(pdf)
    assert any("Niska jakość skanu na stronach 2" in w for w in result.warnings)


def test_failed_ocr_page_is_skipped_with_warning(settings: Settings) -> None:
    pdf = make_pdf([TEXT, "skan"], image_pages=frozenset({2}))
    result = PyMuPdfReader(settings, FakeOcr(OcrError("timeout"))).extract(pdf)
    assert result.ocr_pages == []
    assert result.skipped_pages == [2]


def test_unavailable_ocr_skips_scanned_pages(settings: Settings) -> None:
    pdf = make_pdf([TEXT, "skan"], image_pages=frozenset({2}))
    result = PyMuPdfReader(settings, FakeOcr(available=False)).extract(pdf)
    assert result.skipped_pages == [2]
    assert any("OCR jest niedostępny" in w for w in result.warnings)
