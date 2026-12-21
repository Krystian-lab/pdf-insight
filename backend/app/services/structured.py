"""Wywołanie LLM z gwarancją typu: JSON → model Pydantic, z jedną ponowną próbą."""

import json
import logging
from collections.abc import Callable

from pydantic import BaseModel, ValidationError

from app.domain.errors import AppError
from app.services import prompts
from app.services.ports import JsonGenerator, JsonSchema

log = logging.getLogger(__name__)


def _format_errors(exc: ValidationError) -> str:
    lines = []
    for err in exc.errors()[:10]:
        location = ".".join(str(p) for p in err["loc"]) or "(root)"
        lines.append(f"- {location}: {err['msg']}")
    return "\n".join(lines)


class StructuredLlm:
    """Zamienia „tekst od modelu" w obiekt domenowy. Zła odpowiedź → jedna ponowna próba
    z listą błędów w prompcie → AI_INVALID_RESPONSE.

    soft_check zgłasza problemy jakościowe (np. zły język): wymuszają ponowną próbę, ale gdy
    druga odpowiedź też ich nie usunie, zostaje przyjęta — lepszy wynik niedoskonały niż błąd.
    """

    def __init__(self, generator: JsonGenerator) -> None:
        self._generator = generator

    async def generate[M: BaseModel](
        self,
        model_cls: type[M],
        *,
        system: str,
        prompt: str,
        schema: JsonSchema,
        soft_check: Callable[[M], str | None] | None = None,
    ) -> tuple[M, str]:
        attempt_prompt = prompt
        for attempt in (1, 2):
            reply = await self._generator.generate(
                system=system, prompt=attempt_prompt, schema=schema
            )
            try:
                if not reply.text:
                    raise ValueError("pusta odpowiedź modelu")
                result = model_cls.model_validate(json.loads(reply.text))
                problems = soft_check(result) if soft_check else None
                if problems is None or attempt == 2:
                    if problems:
                        log.warning("Odpowiedź AI przyjęta mimo uwag: %s", problems)
                    return result, reply.model
                errors = problems
            except ValidationError as exc:
                errors = _format_errors(exc)
            except ValueError as exc:  # json.JSONDecodeError dziedziczy po ValueError
                errors = f"- (root): odpowiedź nie jest poprawnym JSON-em ({exc})"
            log.warning("Niepoprawna odpowiedź AI (próba %s): %s", attempt, errors)
            attempt_prompt = prompt + prompts.retry_suffix(errors)
        raise AppError("AI_INVALID_RESPONSE")
