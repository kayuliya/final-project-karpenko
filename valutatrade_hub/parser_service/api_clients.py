"""Клиенты внешних API курсов валют."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

import requests

from valutatrade_hub.core.exceptions import ApiRequestError
from valutatrade_hub.parser_service.config import ParserConfig

HTTP_OK = 200
HTTP_ERROR_HINTS: dict[int, str] = {
    401: "неверный или неактивный API-ключ (401)",
    403: "доступ запрещён, проверьте API-ключ (403)",
    404: "ресурс не найден (404)",
    429: "превышен лимит запросов, повторите позже (429)",
}


class BaseApiClient(ABC):
    """Единый интерфейс получения курсов из внешнего источника."""

    key: str = ""
    source_name: str = ""

    def __init__(self, config: ParserConfig) -> None:
        self._config = config
        self._last_meta: dict[str, Any] = {}

    @abstractmethod
    def fetch_rates(self) -> dict[str, float]:
        """Возвращает курсы в формате {'BTC_USD': 59337.21, ...}."""

    def meta_for(self, pair: str) -> dict[str, Any]:
        """Метаданные последнего запроса для записи в историю."""
        return dict(self._last_meta)

    def _request(self, url: str, params: dict[str, str] | None = None) -> Any:
        """Выполняет GET-запрос и возвращает разобранный JSON."""
        started = time.perf_counter()
        try:
            response = requests.get(
                url, params=params, timeout=self._config.REQUEST_TIMEOUT
            )
        except requests.exceptions.Timeout:
            raise ApiRequestError(
                f"{self.source_name}: превышено время ожидания ответа"
            ) from None
        except requests.exceptions.RequestException as error:
            # Указываем только тип ошибки: в тексте может быть URL с ключом.
            raise ApiRequestError(
                f"{self.source_name}: сетевая ошибка ({type(error).__name__})"
            ) from None

        self._last_meta = {
            "request_ms": round((time.perf_counter() - started) * 1000),
            "status_code": response.status_code,
            "etag": response.headers.get("ETag"),
        }
        if response.status_code != HTTP_OK:
            hint = HTTP_ERROR_HINTS.get(
                response.status_code, f"HTTP {response.status_code}"
            )
            raise ApiRequestError(f"{self.source_name}: {hint}")
        try:
            return response.json()
        except ValueError:
            raise ApiRequestError(
                f"{self.source_name}: ответ не является корректным JSON"
            ) from None


class CoinGeckoClient(BaseApiClient):
    """Курсы криптовалют из CoinGecko."""

    key = "coingecko"
    source_name = "CoinGecko"

    def __init__(self, config: ParserConfig) -> None:
        super().__init__(config)
        self._raw_ids: dict[str, str] = {}

    def fetch_rates(self) -> dict[str, float]:
        config = self._config
        id_map = {
            code: config.CRYPTO_ID_MAP[code]
            for code in config.CRYPTO_CURRENCIES
            if code in config.CRYPTO_ID_MAP
        }
        if not id_map:
            raise ApiRequestError(f"{self.source_name}: не задан список валют")

        vs_currency = config.BASE_CURRENCY.lower()
        payload = self._request(
            config.COINGECKO_URL,
            params={"ids": ",".join(id_map.values()), "vs_currencies": vs_currency},
        )
        rates: dict[str, float] = {}
        for code, coin_id in id_map.items():
            price = (payload.get(coin_id) or {}).get(vs_currency)
            if isinstance(price, int | float) and price > 0:
                pair = f"{code}_{config.BASE_CURRENCY}"
                rates[pair] = float(price)
                self._raw_ids[pair] = coin_id
        if not rates:
            raise ApiRequestError(f"{self.source_name}: нет данных в ответе")
        return rates

    def meta_for(self, pair: str) -> dict[str, Any]:
        meta = super().meta_for(pair)
        meta["raw_id"] = self._raw_ids.get(pair)
        return meta


class ExchangeRateApiClient(BaseApiClient):
    """Курсы фиатных валют из ExchangeRate-API."""

    key = "exchangerate"
    source_name = "ExchangeRate-API"

    def fetch_rates(self) -> dict[str, float]:
        config = self._config
        if not config.EXCHANGERATE_API_KEY:
            raise ApiRequestError(
                f"{self.source_name}: не задана переменная окружения "
                "EXCHANGERATE_API_KEY"
            )
        url = (
            f"{config.EXCHANGERATE_API_URL}/{config.EXCHANGERATE_API_KEY}"
            f"/latest/{config.BASE_CURRENCY}"
        )
        payload = self._request(url)
        if payload.get("result") != "success":
            reason = payload.get("error-type", "неизвестная ошибка")
            raise ApiRequestError(f"{self.source_name}: {reason}")

        raw_rates = payload.get("conversion_rates") or payload.get("rates") or {}
        rates: dict[str, float] = {}
        for code in config.FIAT_CURRENCIES:
            value = raw_rates.get(code)
            if isinstance(value, int | float) and value > 0:
                # API даёт «сколько CODE за 1 USD», нам нужно «USD за 1 CODE».
                rates[f"{code}_{config.BASE_CURRENCY}"] = round(1 / value, 8)
        if not rates:
            raise ApiRequestError(f"{self.source_name}: нет данных в ответе")
        return rates
