"""Singleton DatabaseManager: абстракция над JSON-хранилищем."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from valutatrade_hub.infra.settings import SettingsLoader


def read_json(path: str | Path, default: Any) -> Any:
    """Читает JSON-файл; при отсутствии или порче файла возвращает default."""
    try:
        with Path(path).open("r", encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json_atomic(path: str | Path, data: Any) -> None:
    """Атомарно записывает JSON: временный файл, затем переименование."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".tmp")
    with temp.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    os.replace(temp, target)


class DatabaseManager:
    """Единая точка доступа к JSON-файлам пользователей, портфелей и курсов."""

    _instance: DatabaseManager | None = None
    _settings: SettingsLoader

    def __new__(cls) -> DatabaseManager:
        if cls._instance is None:
            instance = super().__new__(cls)
            instance._settings = SettingsLoader()
            cls._instance = instance
        return cls._instance

    def _path(self, key: str) -> Path:
        return Path(self._settings.get(key))

    def ensure_storage(self) -> None:
        """Создаёт отсутствующие файлы данных с пустым содержимым."""
        defaults: dict[str, Any] = {
            "USERS_PATH": [],
            "PORTFOLIOS_PATH": [],
            "HISTORY_PATH": [],
            "RATES_PATH": {"pairs": {}, "last_refresh": None},
        }
        for key, content in defaults.items():
            if not self._path(key).exists():
                write_json_atomic(self._path(key), content)

    def load_users(self) -> list[dict[str, Any]]:
        """Список пользователей из users.json."""
        data = read_json(self._path("USERS_PATH"), [])
        return data if isinstance(data, list) else []

    def save_users(self, users: list[dict[str, Any]]) -> None:
        """Сохраняет список пользователей."""
        write_json_atomic(self._path("USERS_PATH"), users)

    def load_portfolios(self) -> list[dict[str, Any]]:
        """Список портфелей из portfolios.json."""
        data = read_json(self._path("PORTFOLIOS_PATH"), [])
        return data if isinstance(data, list) else []

    def save_portfolios(self, portfolios: list[dict[str, Any]]) -> None:
        """Сохраняет список портфелей."""
        write_json_atomic(self._path("PORTFOLIOS_PATH"), portfolios)

    def load_rates(self) -> dict[str, Any]:
        """Возвращает кеш курсов в виде {'pairs': {...}, 'last_refresh': ...}."""
        data = read_json(self._path("RATES_PATH"), {})
        if not isinstance(data, dict):
            data = {}
        return {
            "pairs": data.get("pairs") or {},
            "last_refresh": data.get("last_refresh"),
        }
