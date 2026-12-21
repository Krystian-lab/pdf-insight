"""Potok post-processingu — testowany bez LLM."""

from app.domain.schema import Amount, DateItem, LlmAnalysis
from app.services.postprocessing import MAX_ITEMS, Context, postprocess
from tests.conftest import llm_payload


def _analysis(**update: object) -> LlmAnalysis:
    return LlmAnalysis.model_validate(llm_payload()).model_copy(update=update)


def test_pipeline_flags_amounts_and_drops_invented_dates() -> None:
    analysis = _analysis(
        amounts=[
            Amount(value=12500, currency="PLN", context="wynagrodzenie"),
            Amount(value=12500, currency="PLN", context="Wynagrodzenie"),
            Amount(value=99999, currency="PLN", context="wyliczona"),
        ],
        dates=[
            DateItem(date="2026-10-01", context="płatność"),
            DateItem(date="2025-09-01", context="z tabeli miesięcznej"),
        ],
    )
    ctx = Context(source_text="Wynagrodzenie 12 500,00 zł. Płatność 01.10.2026. Wrzesień 2025.")
    result = postprocess(analysis, ctx)

    assert [a.value for a in result.amounts] == [12500, 99999]
    assert [d.date for d in result.dates] == ["2026-10-01"]
    assert len(ctx.warnings) == 1 and "99 999,00 PLN" in ctx.warnings[0]


def test_pipeline_caps_lists() -> None:
    amounts = [Amount(value=i, currency="PLN", context=f"k{i}") for i in range(1, 40)]
    result = postprocess(_analysis(amounts=amounts), Context(source_text=""))
    assert len(result.amounts) == MAX_ITEMS

