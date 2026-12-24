"""Конфигурация Parser Service."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from valutatrade_hub.infra.settings import SettingsLoader


def _default_crypto_map() -> dict[str, str]:
    return {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana"}


@dataclass
class ParserConfig:
    """Параметры внешних API, списки валют, пути и сетевые настройки."""

    # Ключ берётся из переменной окружения, в коде и в git его нет.
    EXCHANGERATE_API_KEY: str | None = field(
        default_factory=lambda: os.getenv("EXCHANGERATE_API_KEY")
    )

    COINGECKO_URL: str = "https://api.coingecko.com/api/v3/simple/price"
    EXCHANGERATE_API_URL: str = "https://v6.exchangerate-api.com/v6"

    BASE_CURRENCY: str = "USD"
    FIAT_CURRENCIES: tuple[str, ...] = ("EUR", "GBP", "RUB")
    CRYPTO_CURRENCIES: tuple[str, ...] = ("BTC", "ETH", "SOL")
    CRYPTO_ID_MAP: dict[str, str] = field(default_factory=_default_crypto_map)

    RATES_FILE_PATH: str = field(
        default_factory=lambda: SettingsLoader().get("RATES_PATH")
    )
    HISTORY_FILE_PATH: str = field(
        default_factory=lambda: SettingsLoader().get("HISTORY_PATH")
    )

    REQUEST_TIMEOUT: int = 10
