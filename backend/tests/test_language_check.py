import json

import pytest

from app.domain.language import detect_other_language
from app.domain.schema import LlmAnalysis
from app.services.passes import language_problems
from app.services.structured import StructuredLlm
from tests.conftest import FakeGenerator, llm_payload


def _check(r: LlmAnalysis) -> str | None:
    return language_problems(r.summary, r.keyPoints, r.document.language)


EN = (
    "This document is a framework agreement between Alfa Logistyka and Beta Software. "
    "The agreement includes project phases and the remuneration for the implementation. "
    "It was signed in Gdańsk on 12 March 2026."
)
PL = (
    "Umowa ramowa pomiędzy Alfa Logistyka a Beta Software dotyczy wdrożenia systemu CRM. "
    "Wynagrodzenie za wdrożenie wynosi 184 500,00 zł netto. Umowa obowiązuje od 1 kwietnia 2026 r."
)


@pytest.mark.parametrize(
    ("text", "expected", "result"),
    [
        (EN, "pl", "en"),
        (PL, "pl", None),
        (PL + " Executive summary: the system is expected to reduce response time.", "pl", None),
        (EN, "en", None),
        (EN, "de", None),  # brak słownika — nie zgadujemy
        ("Krótko.", "pl", None),
    ],
)
def test_detect_other_language(text: str, expected: str, result: str | None) -> None:
    assert detect_other_language(text, expected) == result


def _payload(summary: str) -> str:
    data = llm_payload()
    data["document"]["language"] = "pl"
    data["summary"] = summary
    return json.dumps(data)


async def test_summary_in_wrong_language_is_retried_once() -> None:
    gen = FakeGenerator([_payload(EN), _payload(PL)])
    result, _ = await StructuredLlm(gen).generate(
        LlmAnalysis, system="s", prompt="p", schema={}, soft_check=_check
    )
    assert result.summary == PL
    assert len(gen.calls) == 2
    assert "written in 'en'" in gen.calls[1].prompt
    assert "do not shorten the amounts" in gen.calls[1].prompt


async def test_wrong_language_twice_is_accepted_not_failed() -> None:
    gen = FakeGenerator([_payload(EN), _payload(EN)])
    result, _ = await StructuredLlm(gen).generate(
        LlmAnalysis, system="s", prompt="p", schema={}, soft_check=_check
    )
    assert result.summary == EN
