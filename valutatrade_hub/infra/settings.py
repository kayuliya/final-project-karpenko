"""Singleton SettingsLoader: загрузка и кеширование конфигурации проекта."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

_MISSING = object()
PYPROJECT_PATH = Path("pyproject.toml")

DEFAULT_SETTINGS: dict[str, Any] = {
    "USERS_PATH": "data/users.json",
    "PORTFOLIOS_PATH": "data/portfolios.json",
    "RATES_PATH": "data/rates.json",
    "HISTORY_PATH": "data/exchange_rates.json",
    "RATES_TTL_SECONDS": 300,
    "DEFAULT_BASE_CURRENCY": "USD",
    "SETTLE_IN_USD": False,
    "LOGS_DIR": "logs",
    "ACTIONS_LOG_FILE": "actions.log",
    "PARSER_LOG_FILE": "parser.log",
    "LOG_LEVEL": "INFO",
    "LOG_FORMAT": "%(levelname)s %(asctime)s %(message)s",
    "LOG_DATE_FORMAT": "%Y-%m-%dT%H:%M:%S",
    "LOG_MAX_BYTES": 1_000_000,
    "LOG_BACKUP_COUNT": 3,
    "PARSER_INTERVAL_SECONDS": 300,
}


class SettingsLoader:
    """Единственный в приложении источник настроек.

    Singleton реализован через __new__: это самый простой и читаемый способ,
    не требующий метаклассов. Модуль импортируется один раз, поэтому
    повторные импорты не создают новых экземпляров.
    """

    _instance: SettingsLoader | None = None
    _config: dict[str, Any]

    def __new__(cls) -> SettingsLoader:
        if cls._instance is None:
            instance = super().__new__(cls)
            instance._config = {}
            instance.reload()
            cls._instance = instance
        return cls._instance

    def reload(self) -> None:
        """Перечитывает настройки: значения по умолчанию + [tool.valutatrade]."""
        config = dict(DEFAULT_SETTINGS)
        config.update(self._read_pyproject())
        self._config = config

    def get(self, key: str, default: Any = _MISSING) -> Any:
        """Возвращает значение настройки или default, если ключа нет."""
        if key in self._config:
            return self._config[key]
        if default is _MISSING:
            raise KeyError(f"Неизвестный ключ настройки: {key}")
        return default

    @staticmethod
    def _read_pyproject() -> dict[str, Any]:
        if not PYPROJECT_PATH.exists():
            return {}
        try:
            with PYPROJECT_PATH.open("rb") as file:
                data = tomllib.load(file)
        except tomllib.TOMLDecodeError:
            return {}
        return data.get("tool", {}).get("valutatrade", {})
