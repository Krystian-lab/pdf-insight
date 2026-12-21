"""Kontrakt schematu — te same pliki fixtures sprawdza frontend (Vitest)."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.schema import AnalysisResult
from app.domain.sentences import count_sentences

FIXTURES = Path(__file__).resolve().parents[2] / "shared" / "fixtures"
VALID = sorted((FIXTURES / "valid").glob("*.json"))
INVALID = sorted((FIXTURES / "invalid").glob("*.json"))


def _load(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def test_fixtures_exist() -> None:
    assert len(VALID) >= 3
    assert len(INVALID) >= 10


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.stem)
def test_valid_fixture_passes(path: Path) -> None:
    AnalysisResult.model_validate(_load(path))


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.stem)
def test_invalid_fixture_fails(path: Path) -> None:
    with pytest.raises(ValidationError):
        AnalysisResult.model_validate(_load(path))


def test_serialized_result_keeps_brief_keys() -> None:
    result = AnalysisResult.model_validate(_load(FIXTURES / "valid" / "brief-example.json"))
    dumped = result.model_dump()
    assert set(dumped) >= {
        "document",
        "summary",
        "keyPoints",
        "entities",
        "amounts",
        "dates",
        "keywords",
    }
    assert set(dumped["document"]) == {"fileName", "pages", "language", "type", "title", "date"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", 0),
        ("Jedno zdanie bez kropki", 1),
        ("Pierwsze. Drugie! Trzecie?", 3),
        ("Umowę podpisała A. Kowalczyk. Siedziba: ul. Portowa 18. Koniec.", 3),
        ("Zawarta 12.03.2026 r. w Gdańsku. Kwota 184 500,00 zł. Tak.", 3),
        ("Firma Przykład sp. z o.o. świadczy usługi. Dr Nowak to potwierdza.", 2),
        ("He said „Yes.” Then left.", 2),
        (
            "Wynagrodzenie wynosi 184 500,00 zł netto, tj. 226 935,00 zł brutto. "
            "Abonament wynosi ok. 12 300 zł. Zmiana § 5 ust. 2 umowy. "
            "Spotkanie o godz. 10:00. Koniec.",
            5,
        ),
        ("Kosztuje 5 zł. 3 osoby się zgodziły.", 2),
    ],
)
def test_count_sentences(text: str, expected: int) -> None:
    assert count_sentences(text) == expected
