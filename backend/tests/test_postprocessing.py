"""Potok post-processingu — testowany bez LLM."""

from app.domain.schema import Amount, DateItem, LlmAnalysis
from app.services.postprocessing import (
    MAX_ITEMS,
    Context,
    dedupe_lists,
    drop_ungrounded_dates,
    flag_ungrounded_amounts,
    postprocess,
)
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


# ---- Każdy krok osobno -------------------------------------------------------------------


def test_dedupe_lists_merges_case_variants_and_caps_amounts() -> None:
    analysis = _analysis(
        keywords=["CRM", "crm", "SLA"],
        amounts=[Amount(value=i, currency="PLN", context="rata") for i in range(1, 40)],
    )
    result = dedupe_lists(analysis, Context(source_text=""))
    assert result.keywords == ["CRM", "SLA"]
    assert len(result.amounts) == MAX_ITEMS


def test_flag_ungrounded_amounts_warns_but_keeps_amount() -> None:
    analysis = _analysis(amounts=[Amount(value=310000, currency="PLN", context="budżet")])
    ctx = Context(source_text="Budżet projektu: 130 000 zł.")
    result = flag_ungrounded_amounts(analysis, ctx)
    assert result.amounts == analysis.amounts
    assert len(ctx.warnings) == 1 and "310 000,00 PLN" in ctx.warnings[0]


def test_drop_ungrounded_dates_keeps_key_dates_before_sorting() -> None:
    dates = [DateItem(date="2028-03-31", context="koniec umowy")] + [
        DateItem(date=f"2025-01-{d:02d}", context=f"drobna {d}") for d in range(1, 30)
    ]
    text = "do 31.03.2028 " + " ".join(f"{d:02d}.01.2025" for d in range(1, 30))
    result = drop_ungrounded_dates(_analysis(dates=dates), Context(source_text=text))
    assert len(result.dates) == MAX_ITEMS
    assert result.dates[-1].date == "2028-03-31"
