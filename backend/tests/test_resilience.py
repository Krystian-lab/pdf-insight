"""Kolejność prób w ResilientGenerator: ponowienie przy przeciążeniu i model zapasowy."""

from app.adapters.resilience import ResilientGenerator, UnavailableGenerator
from app.domain.errors import AppError
from app.services.ports import GeneratedText, JsonSchema, LlmCallError


class _Model:
    """Atrapa jednego modelu: wynik z kolejki wspólnej dla wszystkich modeli (int = błąd HTTP)."""

    def __init__(self, name: str, outcomes: list[str | int], log: list[str]) -> None:
        self.name, self.outcomes, self.log = name, outcomes, log

    async def generate(self, *, system: str, prompt: str, schema: JsonSchema) -> GeneratedText:
        self.log.append(self.name)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, int):
            raise LlmCallError(outcome, self.name)
        return GeneratedText(outcome, self.name)


async def _run(outcomes: list[str | int]) -> tuple[GeneratedText | AppError, list[str]]:
    log: list[str] = []
    gen = ResilientGenerator(
        _Model("lite", outcomes, log), _Model("flash", outcomes, log), retry_delay_s=0
    )
    try:
        return await gen.generate(system="s", prompt="p", schema={}), log
    except AppError as exc:
        return exc, log


async def test_without_api_key_every_call_is_unavailable() -> None:
    try:
        await UnavailableGenerator().generate(system="s", prompt="p", schema={})
    except AppError as exc:
        assert exc.code == "AI_UNAVAILABLE"
    else:
        raise AssertionError("powinien rzucić AppError")


async def test_success_first_try() -> None:
    reply, models = await _run(["{}"])
    assert isinstance(reply, GeneratedText)
    assert reply.model == "lite"
    assert models == ["lite"]


async def test_overloaded_model_is_retried_before_fallback() -> None:
    reply, models = await _run([503, "{}"])
    assert isinstance(reply, GeneratedText)
    assert reply.model == "lite"
    assert models == ["lite", "lite"]


async def test_falls_back_after_repeated_overload() -> None:
    reply, models = await _run([503, 503, "{}"])
    assert isinstance(reply, GeneratedText)
    assert reply.model == "flash"
    assert models == ["lite", "lite", "flash"]


async def test_rate_limit_goes_straight_to_fallback() -> None:
    _, models = await _run([429, "{}"])
    assert models == ["lite", "flash"]


async def test_retired_model_goes_to_fallback() -> None:
    reply, models = await _run([404, "{}"])
    assert isinstance(reply, GeneratedText)
    assert reply.model == "flash"
    assert models == ["lite", "flash"]


async def test_bad_request_is_not_retried() -> None:
    error, models = await _run([400])
    assert isinstance(error, AppError)
    assert error.code == "AI_UNAVAILABLE"
    assert models == ["lite"]


async def test_all_attempts_fail() -> None:
    error, models = await _run([503, 503, 503])
    assert isinstance(error, AppError)
    assert models == ["lite", "lite", "flash"]


async def test_timeout_does_not_fall_back_to_the_slower_model() -> None:
    log: list[str] = []

    class _Slow:
        name = "lite"

        async def generate(self, *, system: str, prompt: str, schema: JsonSchema) -> GeneratedText:
            log.append("lite")
            raise AppError("AI_TIMEOUT")

    gen = ResilientGenerator(_Slow(), _Model("flash", ["{}"], log), retry_delay_s=0)
    try:
        await gen.generate(system="s", prompt="p", schema={})
    except AppError as exc:
        assert exc.code == "AI_TIMEOUT"
    else:
        raise AssertionError("powinien rzucić AI_TIMEOUT")
    assert log == ["lite"]  # bez ponowienia i bez modelu zapasowego
