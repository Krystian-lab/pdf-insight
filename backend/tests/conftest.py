import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

import pymupdf
import pytest

from app.config import Settings
from app.services.ports import GeneratedText, JsonSchema

FIXTURES = Path(__file__).resolve().parents[2] / "shared" / "fixtures"


class _Document(TypedDict):
    language: str
    type: str
    title: str | None
    date: str | None


class _Amount(TypedDict):
    value: float
    currency: str
    context: str


class _Date(TypedDict):
    date: str
    context: str


class _Entities(TypedDict):
    organizations: list[str]
    people: list[str]


class LlmPayload(TypedDict):
    """Odpowiedź modelu w postaci JSON — typowana, żeby testy mogły ją bezpiecznie psuć."""

    document: _Document
    summary: str
    keyPoints: list[str]
    entities: _Entities
    amounts: list[_Amount]
    dates: list[_Date]
    keywords: list[str]


def llm_payload() -> LlmPayload:
    """Poprawna odpowiedź modelu (bez fileName/pages, które ustala kod)."""
    raw = json.loads((FIXTURES / "valid" / "brief-example.json").read_text(encoding="utf-8"))
    raw["document"].pop("fileName")
    raw["document"].pop("pages")
    payload: LlmPayload = raw
    return payload


@dataclass(frozen=True)
class Call:
    system: str
    prompt: str
    schema: JsonSchema


class FakeGenerator:
    """Atrapa LLM: zwraca kolejne odpowiedzi z listy (lub wynik funkcji) i zapisuje wywołania."""

    def __init__(self, replies: list[str | Exception] | Callable[[str, JsonSchema], str]) -> None:
        self._replies = replies
        self.calls: list[Call] = []

    async def generate(self, *, system: str, prompt: str, schema: JsonSchema) -> GeneratedText:
        self.calls.append(Call(system, prompt, schema))
        if callable(self._replies):
            return GeneratedText(self._replies(prompt, schema), "fake-model")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return GeneratedText(reply, "fake-model")


def make_pdf(pages: list[str], *, image_pages: frozenset[int] = frozenset()) -> bytes:
    """Buduje PDF w pamięci. Strony z image_pages zawierają tekst tylko jako obraz (skan)."""
    doc = pymupdf.open()
    for index, text in enumerate(pages, start=1):
        page = doc.new_page(width=595, height=842)
        if index in image_pages:
            src = pymupdf.open()
            src_page = src.new_page(width=595, height=842)
            src_page.insert_text((72, 120), text, fontsize=28)
            pix = src_page.get_pixmap(dpi=200)
            page.insert_image(page.rect, pixmap=pix)
            src.close()
        else:
            page.insert_text((72, 72), text, fontsize=11)
    data: bytes = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def settings() -> Settings:
    return Settings(
        gemini_api_key="test",
        allowed_origins=["https://demo.github.io"],
        rate_limit_per_ip="100/minute",
        tesseract_cmd=None,
        _env_file=None,
    )
