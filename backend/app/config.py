from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    # backend/.env — niezależnie od katalogu, z którego uruchomiono serwer.
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: SecretStr = SecretStr("")
    # flash-lite: ~6 s na 12-stronicową umowę; flash bywa 4× wolniejszy (limit DoD: 30 s).
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = "gemini-3.5-flash"
    gemini_thinking_level: str = "minimal"
    gemini_temperature: float = 0.2

    # Domeny, z których przeglądarka może wołać API (origin = schemat + host, bez ścieżki).
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    max_file_bytes: int = 10 * 1024 * 1024
    max_pages: int = 150
    max_text_chars: int = 200_000

    ocr_enabled: bool = True
    ocr_languages: str = "pol+eng"
    ocr_dpi: int = 300
    ocr_max_pages: int = 10
    ocr_time_budget_s: float = 12.0
    ocr_workers: int = 2
    ocr_min_page_chars: int = 30
    tesseract_cmd: str | None = None

    single_pass_max_chars: int = 60_000
    chunk_chars: int = 40_000
    max_parallel_chunks: int = 4

    # Wymóg briefu: wynik w < 30 s. total_timeout_s to termin dla całego żądania (odczyt, OCR i
    # wszystkie wywołania modelu); po jego przekroczeniu klient dostaje AI_TIMEOUT, a nie czeka.
    llm_call_timeout_s: float = 20.0
    total_timeout_s: float = 28.0
    # Map-reduce: tyle sekund z terminu zostaje na REDUCE; fragmenty, które nie zdążą wcześniej,
    # są pomijane z ostrzeżeniem (częściowy wynik zamiast AI_TIMEOUT).
    reduce_reserve_s: float = 8.0

    rate_limit_per_ip: str = "5/minute;30/day"
    global_daily_limit: int = 200

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
