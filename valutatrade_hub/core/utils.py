"""Вспомогательные функции: валидация, форматирование, время, курсы."""

from __future__ import annotations

import math
from datetime import UTC, datetime

from valutatrade_hub.core.currencies import CryptoCurrency, get_currency
from valutatrade_hub.core.exceptions import CurrencyNotFoundError, ValidationError

PIVOT_CURRENCY = "USD"
ISO_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DISPLAY_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
FIAT_DECIMALS = 2
CRYPTO_DECIMALS = 4
SMALL_RATE_DECIMALS = 8
AMOUNT_ERROR_MESSAGE = "'amount' должен быть положительным числом"

# Запасные курсы к USD (используются, если не передан источник курсов).
FALLBACK_RATES_TO_USD: dict[str, float] = {
    "USD": 1.0,
    "EUR": 1.0786,
    "GBP": 1.27,
    "RUB": 0.01016,
    "BTC": 59337.21,
    "ETH": 3720.0,
    "SOL": 145.12,
}


def normalize_currency_code(code: str) -> str:
    """Проверяет, что код непустая строка, и приводит его к верхнему регистру."""
    if not isinstance(code, str) or not code.strip():
        raise ValidationError("Код валюты должен быть непустой строкой")
    return code.strip().upper()


def validate_amount(value: object) -> float:
    """Преобразует значение в положительное конечное число."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(AMOUNT_ERROR_MESSAGE) from None
    if not math.isfinite(number) or number <= 0:
        raise ValidationError(AMOUNT_ERROR_MESSAGE)
    return number


def fallback_rate(from_code: str, to_code: str) -> float:
    """Курс from→to по запасной таблице (через USD)."""
    try:
        return FALLBACK_RATES_TO_USD[from_code] / FALLBACK_RATES_TO_USD[to_code]
    except KeyError as error:
        raise CurrencyNotFoundError(str(error.args[0])) from None


def utc_now_iso() -> str:
    """Текущее время UTC в формате 2025-10-10T12:00:00Z."""
    return datetime.now(UTC).strftime(ISO_UTC_FORMAT)


def parse_iso(value: str) -> datetime:
    """Разбирает ISO-строку; наивное время считается UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def is_fresh(updated_at: str, ttl_seconds: int) -> bool:
    """True, если с момента updated_at прошло не больше ttl_seconds."""
    age = datetime.now(UTC) - parse_iso(updated_at)
    return age.total_seconds() <= ttl_seconds


def format_timestamp(value: str) -> str:
    """Форматирует ISO-время для вывода пользователю."""
    return parse_iso(value).strftime(DISPLAY_TIME_FORMAT)


def format_amount(code: str, value: float) -> str:
    """Форматирует сумму: 4 знака для крипто, 2 для фиата."""
    try:
        is_crypto = isinstance(get_currency(code), CryptoCurrency)
    except CurrencyNotFoundError:
        is_crypto = False
    decimals = CRYPTO_DECIMALS if is_crypto else FIAT_DECIMALS
    return f"{value:.{decimals}f}"


def format_rate(rate: float) -> str:
    """Форматирует курс: малые значения с точностью до 8 знаков."""
    if rate >= 1:
        return f"{rate:.2f}"
    return f"{rate:.{SMALL_RATE_DECIMALS}f}".rstrip("0")
