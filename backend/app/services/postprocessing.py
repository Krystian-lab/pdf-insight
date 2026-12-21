"""Deterministyczne porządkowanie odpowiedzi modelu — potok niezależnych kroków (Pipeline).

Każdy krok to funkcja (analiza, kontekst) → nowa analiza; jedynym efektem ubocznym jest
dopisanie ostrzeżenia do kontekstu. Kolejność jest jawna w PIPELINE, a każdy krok ma osobny
test. Model językowy bywa niedokładny; ten potok to miejsce, w którym kod — nie model — ma
ostatnie słowo.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from app.domain.grounding import (
    date_in_text,
    dedupe_amounts,
    dedupe_dates,
    dedupe_strings,
    format_amount,
    ungrounded_amounts,
)
from app.domain.schema import Entities, LlmAnalysis

log = logging.getLogger(__name__)

MAX_ITEMS = 25


@dataclass
class Context:
    # Tekst stron bez znaczników [[STRONA n]] — numery stron nie mogą „potwierdzać" kwot.
    source_text: str
    warnings: list[str] = field(default_factory=list)


Step = Callable[[LlmAnalysis, Context], LlmAnalysis]


def dedupe_lists(analysis: LlmAnalysis, _: Context) -> LlmAnalysis:
    return analysis.model_copy(
        update={
            "entities": Entities(
                organizations=dedupe_strings(analysis.entities.organizations),
                people=dedupe_strings(analysis.entities.people),
            ),
            "keywords": dedupe_strings(analysis.keywords),
            "amounts": dedupe_amounts(analysis.amounts)[:MAX_ITEMS],
        }
    )


def flag_ungrounded_amounts(analysis: LlmAnalysis, ctx: Context) -> LlmAnalysis:
    """Kwota, której nie ma w tekście, zostaje — ale z ostrzeżeniem dla użytkownika."""
    for amount in ungrounded_amounts(analysis.amounts, ctx.source_text):
        ctx.warnings.append(
            f"Kwoty {format_amount(amount)} ({amount.context}) nie znaleziono dosłownie w "
            "tekście — mogła zostać wyliczona przez model. Sprawdź ją w dokumencie."
        )
    return analysis


def drop_ungrounded_dates(analysis: LlmAnalysis, ctx: Context) -> LlmAnalysis:
    """Data bez dnia w tekście („wrzesień 2025") to wymysł modelu, nie fakt — odrzucamy ją,
    zanim zajmie miejsce na liście ograniczonej do MAX_ITEMS pozycji."""
    dates = [d for d in analysis.dates if date_in_text(d.date, ctx.source_text)]
    if len(dates) < len(analysis.dates):
        log.info("Odrzucono %s dat bez pokrycia w tekście", len(analysis.dates) - len(dates))
    return analysis.model_copy(update={"dates": dedupe_dates(dates, limit=MAX_ITEMS)})


PIPELINE: Sequence[Step] = (dedupe_lists, flag_ungrounded_amounts, drop_ungrounded_dates)


def postprocess(
    analysis: LlmAnalysis, ctx: Context, steps: Sequence[Step] = PIPELINE
) -> LlmAnalysis:
    for step in steps:
        analysis = step(analysis, ctx)
    return analysis
