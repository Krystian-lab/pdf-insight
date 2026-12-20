"""Kolejność prób w kliencie Gemini: ponowienie przy przeciążeniu i model zapasowy."""

from typing import Any

import pytest
from google.genai import errors as genai_errors

from app import llm
from app.config import Settings
from app.errors import AppError


def _api_error(code: int) -> genai_errors.APIError:
    return genai_errors.APIError(code, {"error": {"code": code, "message": "x"}})


class _Scripted(llm.GeminiGenerator):
    """GeminiGenerator z podmienionym wywołaniem sieci — kolejne wyniki z listy."""

    def __init__(self, settings: Settings, outcomes: list[str | int]) -> None:
        super().__init__(settings)
        self.outcomes = outcomes
        self.models: list[str] = []

    async def _call(self, model: str, *_: Any) -> llm.GeneratedText:
        self.models.append(model)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, int):
            raise _api_error(outcome)
        return llm.GeneratedText(outcome, model)


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "RETRY_DELAY_S", 0)


async def _run(settings: Settings, outcomes: list[str | int]) -> tuple[Any, list[str]]:
    settings.gemini_model, settings.gemini_fallback_model = "lite", "flash"
    gen = _Scripted(settings, outcomes)
    try:
        return await gen.generate(system="s", prompt="p", schema={}), gen.models
    except AppError as exc:
        return exc, gen.models


async def test_success_first_try(settings: Settings) -> None:
    reply, models = await _run(settings, ["{}"])
    assert reply.model == "lite"
    assert models == ["lite"]


async def test_overloaded_model_is_retried_before_fallback(settings: Settings) -> None:
    reply, models = await _run(settings, [503, "{}"])
    assert reply.model == "lite"
    assert models == ["lite", "lite"]


async def test_falls_back_after_repeated_overload(settings: Settings) -> None:
    reply, models = await _run(settings, [503, 503, "{}"])
    assert reply.model == "flash"
    assert models == ["lite", "lite", "flash"]


async def test_rate_limit_goes_straight_to_fallback(settings: Settings) -> None:
    _, models = await _run(settings, [429, "{}"])
    assert models == ["lite", "flash"]


async def test_retired_model_goes_to_fallback(settings: Settings) -> None:
    reply, models = await _run(settings, [404, "{}"])
    assert reply.model == "flash"
    assert models == ["lite", "flash"]


async def test_bad_request_is_not_retried(settings: Settings) -> None:
    error, models = await _run(settings, [400])
    assert isinstance(error, AppError)
    assert error.code == "AI_UNAVAILABLE"
    assert models == ["lite"]


async def test_all_attempts_fail(settings: Settings) -> None:
    error, models = await _run(settings, [503, 503, 503])
    assert isinstance(error, AppError)
    assert models == ["lite", "lite", "flash"]
