"""Иерархия валют и реестр поддерживаемых валют."""

from __future__ import annotations

from abc import ABC, abstractmethod

from valutatrade_hub.core.exceptions import CurrencyNotFoundError, ValidationError

MIN_CODE_LENGTH = 2
MAX_CODE_LENGTH = 5


class Currency(ABC):
    """Абстрактная валюта с именем и кодом."""

    def __init__(self, name: str, code: str) -> None:
        self.name = self._validate_name(name)
        self.code = self._validate_code(code)

    @staticmethod
    def _validate_name(name: str) -> str:
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("Название валюты не может быть пустым")
        return name.strip()

    @staticmethod
    def _validate_code(code: str) -> str:
        is_valid = (
            isinstance(code, str)
            and code == code.upper()
            and " " not in code
            and MIN_CODE_LENGTH <= len(code) <= MAX_CODE_LENGTH
        )
        if not is_valid:
            raise ValidationError(
                "Код валюты должен быть в верхнем регистре, "
                "длиной 2–5 символов, без пробелов"
            )
        return code

    @abstractmethod
    def get_display_info(self) -> str:
        """Возвращает строковое представление валюты для UI и логов."""


class FiatCurrency(Currency):
    """Фиатная валюта."""

    def __init__(self, name: str, code: str, issuing_country: str) -> None:
        super().__init__(name, code)
        self.issuing_country = issuing_country

    def get_display_info(self) -> str:
        return f"[FIAT] {self.code} — {self.name} (Issuing: {self.issuing_country})"


class CryptoCurrency(Currency):
    """Криптовалюта."""

    def __init__(self, name: str, code: str, algorithm: str, market_cap: float) -> None:
        super().__init__(name, code)
        if market_cap < 0:
            raise ValidationError("Капитализация не может быть отрицательной")
        self.algorithm = algorithm
        self.market_cap = float(market_cap)

    def get_display_info(self) -> str:
        mcap = f"{self.market_cap:.2e}".replace("e+", "e")
        return (
            f"[CRYPTO] {self.code} — {self.name} (Algo: {self.algorithm}, MCAP: {mcap})"
        )


_CURRENCIES: tuple[Currency, ...] = (
    FiatCurrency("US Dollar", "USD", "United States"),
    FiatCurrency("Euro", "EUR", "Eurozone"),
    FiatCurrency("British Pound", "GBP", "United Kingdom"),
    FiatCurrency("Russian Ruble", "RUB", "Russia"),
    CryptoCurrency("Bitcoin", "BTC", "SHA-256", 1.12e12),
    CryptoCurrency("Ethereum", "ETH", "Ethash", 4.5e11),
    CryptoCurrency("Solana", "SOL", "Proof of History", 8.0e10),
)

CURRENCY_REGISTRY: dict[str, Currency] = {item.code: item for item in _CURRENCIES}


def get_currency(code: str) -> Currency:
    """Возвращает валюту по коду или бросает CurrencyNotFoundError."""
    key = code.strip().upper() if isinstance(code, str) else ""
    try:
        return CURRENCY_REGISTRY[key]
    except KeyError:
        raise CurrencyNotFoundError(str(code)) from None


def supported_codes() -> list[str]:
    """Возвращает отсортированный список поддерживаемых кодов."""
    return sorted(CURRENCY_REGISTRY)
