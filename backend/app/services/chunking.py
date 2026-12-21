"""Składanie tekstu stron w treść dla modelu i podział długich dokumentów na fragmenty."""

from app.domain.document import PageText


def render_page(page: PageText) -> str:
    label = f"[[STRONA {page.number}{' — OCR' if page.source == 'ocr' else ''}]]"
    return f"{label}\n{page.text}"


def build_text(pages: list[PageText]) -> str:
    return "\n\n".join(render_page(p) for p in pages)


def truncate_pages(pages: list[PageText], max_chars: int) -> tuple[list[PageText], bool]:
    """Obcina dokument do max_chars znaków (na granicy strony, ostatnia strona przycięta)."""
    kept: list[PageText] = []
    used = 0
    for page in pages:
        size = len(render_page(page)) + 2
        if used + size <= max_chars:
            kept.append(page)
            used += size
            continue
        room = max_chars - used - 40
        if room > 500:
            kept.append(PageText(page.number, page.text[:room], page.source))
        return kept, True
    return kept, False


def split_into_chunks(pages: list[PageText], chunk_chars: int) -> list[str]:
    """Dzieli na fragmenty o długości ≤ chunk_chars, tnąc na granicach stron.

    Strona dłuższa niż chunk_chars jest dzielona na granicach akapitów (a w ostateczności twardo).
    """
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for page in pages:
        for piece in _split_page(render_page(page), chunk_chars):
            if current and size + len(piece) + 2 > chunk_chars:
                chunks.append("\n\n".join(current))
                current, size = [], 0
            current.append(piece)
            size += len(piece) + 2
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def _split_page(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    buf = ""
    for para in text.split("\n\n"):
        while len(para) > limit:
            if buf:
                parts.append(buf)
                buf = ""
            parts.append(para[:limit])
            para = para[limit:]
        if buf and len(buf) + len(para) + 2 > limit:
            parts.append(buf)
            buf = para
        else:
            buf = f"{buf}\n\n{para}" if buf else para
    if buf:
        parts.append(buf)
    return parts
