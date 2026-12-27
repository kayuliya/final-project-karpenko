"""Координатор обновления курсов."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from valutatrade_hub.core.exceptions import ApiRequestError
from valutatrade_hub.core.utils import utc_now_iso
from valutatrade_hub.logging_config import PARSER_LOGGER_NAME
from valutatrade_hub.parser_service.api_clients import (
    BaseApiClient,
    CoinGeckoClient,
    ExchangeRateApiClient,
)
from valutatrade_hub.parser_service.config import ParserConfig
from valutatrade_hub.parser_service.storage import RatesStorage

logger = logging.getLogger(PARSER_LOGGER_NAME)

SOURCES: dict[str, type[BaseApiClient]] = {
    CoinGeckoClient.key: CoinGeckoClient,
    ExchangeRateApiClient.key: ExchangeRateApiClient,
}


@dataclass
class UpdateResult:
    """Итог одного запуска обновления."""

    updated: int = 0
    last_refresh: str | None = None
    errors: list[str] = field(default_factory=list)


class RatesUpdater:
    """Опрашивает клиентов, объединяет курсы и сохраняет их."""

    def __init__(self, clients: list[BaseApiClient], storage: RatesStorage) -> None:
        self._clients = clients
        self._storage = storage

    def run_update(self) -> UpdateResult:
        """Выполняет обновление; сбой одного клиента не останавливает остальных."""
        logger.info("Starting rates update...")
        result = UpdateResult()
        records: list[dict[str, Any]] = []

        for client in self._clients:
            try:
                rates = client.fetch_rates()
            except ApiRequestError as error:
                logger.error(
                    "Failed to fetch from %s: %s", client.source_name, error.reason
                )
                result.errors.append(error.reason)
                continue
            records.extend(self._build_records(client, rates))
            logger.info(
                "Fetching from %s... OK (%d rates)", client.source_name, len(rates)
            )

        if not records:
            raise ApiRequestError("не удалось получить курсы ни из одного источника")

        logger.info("Writing %d rates to %s...", len(records), self._storage.rates_path)
        self._storage.append_history(records)
        result.updated, result.last_refresh = self._storage.update_snapshot(records)
        return result

    @staticmethod
    def _build_records(
        client: BaseApiClient, rates: dict[str, float]
    ) -> list[dict[str, Any]]:
        timestamp = utc_now_iso()
        records = []
        for pair, rate in rates.items():
            from_code, to_code = pair.split("_")
            records.append(
                {
                    "id": f"{pair}_{timestamp}",
                    "from_currency": from_code,
                    "to_currency": to_code,
                    "rate": rate,
                    "timestamp": timestamp,
                    "source": client.source_name,
                    "meta": client.meta_for(pair),
                }
            )
        return records


def create_updater(
    source: str | None = None, config: ParserConfig | None = None
) -> RatesUpdater:
    """Собирает RatesUpdater для всех источников или одного (по ключу)."""
    config = config or ParserConfig()
    keys = [source] if source else list(SOURCES)
    clients = [SOURCES[key](config) for key in keys]
    return RatesUpdater(clients, RatesStorage(config))
