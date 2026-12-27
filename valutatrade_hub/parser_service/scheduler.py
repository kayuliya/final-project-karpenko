"""Планировщик периодического обновления курсов."""

from __future__ import annotations

import logging
import threading
import time

from valutatrade_hub.core.exceptions import ApiRequestError
from valutatrade_hub.infra.settings import SettingsLoader
from valutatrade_hub.logging_config import PARSER_LOGGER_NAME, setup_logging
from valutatrade_hub.parser_service.updater import RatesUpdater, create_updater

logger = logging.getLogger(PARSER_LOGGER_NAME)


class RatesScheduler:
    """Запускает RatesUpdater по таймеру в фоновом потоке."""

    def __init__(self, updater: RatesUpdater, interval_seconds: int) -> None:
        self._updater = updater
        self._interval = interval_seconds
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Запускает фоновый поток обновления."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Останавливает планировщик и ждёт завершения потока."""
        self._stop_event.set()
        if self._thread:
            self._thread.join()

    def _loop(self) -> None:
        while True:
            try:
                self._updater.run_update()
            except ApiRequestError as error:
                logger.error("Scheduled update failed: %s", error.reason)
            if self._stop_event.wait(self._interval):
                break


def main() -> None:
    """Запуск: uv run python -m valutatrade_hub.parser_service.scheduler"""
    setup_logging()
    interval = int(SettingsLoader().get("PARSER_INTERVAL_SECONDS"))
    scheduler = RatesScheduler(create_updater(), interval)
    scheduler.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        scheduler.stop()


if __name__ == "__main__":
    main()
