"""Adapter Gemini: tłumaczy port JsonGenerator na wywołanie google-genai.

Jedna instancja = jeden model. Ponowienia i model zapasowy to osobna odpowiedzialność
(app.adapters.resilience), więc ten plik zna tylko SDK Google i jego błędy.
"""

import asyncio

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.domain.errors import AppError
from app.services.ports import GeneratedText, JsonSchema, LlmCallError


class GeminiGenerator:
    def __init__(
        self,
        client: genai.Client,
        model: str,
        *,
        temperature: float,
        thinking_level: str,
        timeout_s: float,
    ) -> None:
        self.model = model
        self._client = client
        self._temperature = temperature
        self._thinking_level = types.ThinkingLevel(thinking_level.upper())
        self._timeout_s = timeout_s

    async def generate(self, *, system: str, prompt: str, schema: JsonSchema) -> GeneratedText:
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=self._temperature,
            response_mime_type="application/json",
            response_json_schema=schema,
            thinking_config=types.ThinkingConfig(thinking_level=self._thinking_level),
        )
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=self.model, contents=prompt, config=config
                ),
                timeout=self._timeout_s,
            )
        except TimeoutError as exc:
            raise AppError("AI_TIMEOUT") from exc
        except genai_errors.APIError as exc:
            raise LlmCallError(exc.code, self.model) from exc
        return GeneratedText(response.text, self.model)
