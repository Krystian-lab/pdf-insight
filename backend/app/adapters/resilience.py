"""Dekoratory portu JsonGenerator: odporność na awarie dostawcy, bez wiedzy o konkretnym SDK."""

import asyncio
import logging

from app.domain.errors import AppError
from app.services.ports import GeneratedText, JsonGenerator, JsonSchema, LlmCallError

log = logging.getLogger(__name__)

# Błędy, po których warto spróbować dalej. 404: model wycofany dla nowych kont.
FALLBACK_STATUSES = frozenset({404, 429, 500, 503})
# Chwilowe przeciążenie („high demand") — ten sam model po krótkiej przerwie.
TRANSIENT_STATUSES = frozenset({500, 503})


class ResilientGenerator:
    """Decorator: główny model → jedno ponowienie przy przeciążeniu → model zapasowy.

    Ma ten sam interfejs co dekorowany generator, więc reszta aplikacji nie wie, że istnieje.

    Przekroczenie czasu (AppError AI_TIMEOUT z adaptera) celowo NIE przełącza na model zapasowy:
    po 20 s czekania wolniejszy model nie zmieści się w 28 s na całe żądanie, więc użytkownik
    dostaje szybki, czytelny błąd. Model zapasowy jest na błędy dostawcy (404, 429, 500, 503).
    """

    def __init__(
        self,
        primary: JsonGenerator,
        fallback: JsonGenerator | None = None,
        *,
        retry_delay_s: float = 1.5,
    ) -> None:
        # (generator, czy próbować tylko po błędzie chwilowym)
        self._plan: list[tuple[JsonGenerator, bool]] = [(primary, False), (primary, True)]
        if fallback is not None:
            self._plan.append((fallback, False))
        self._retry_delay_s = retry_delay_s

    async def generate(self, *, system: str, prompt: str, schema: JsonSchema) -> GeneratedText:
        last_error: LlmCallError | None = None
        for generator, only_if_transient in self._plan:
            if only_if_transient:
                if last_error is None or last_error.status not in TRANSIENT_STATUSES:
                    continue
                await asyncio.sleep(self._retry_delay_s)
            try:
                return await generator.generate(system=system, prompt=prompt, schema=schema)
            except LlmCallError as exc:
                last_error = exc
                log.warning("LLM %s: błąd %s", exc.model, exc.status)
                if exc.status not in FALLBACK_STATUSES:
                    break
        raise AppError("AI_UNAVAILABLE") from last_error


class UnavailableGenerator:
    """Null Object: używany, gdy brak klucza API. Aplikacja startuje (health, CORS, limity
    działają), a każda analiza kończy się czytelnym AI_UNAVAILABLE zamiast wyjątku."""

    async def generate(self, *, system: str, prompt: str, schema: JsonSchema) -> GeneratedText:
        raise AppError("AI_UNAVAILABLE")
