"""Хранилище Parser Service: снимок курсов и история измерений."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from valutatrade_hub.core.utils import parse_iso, utc_now_iso
from valutatrade_hub.infra.database import read_json, write_json_atomic
from valutatrade_hub.parser_service.config import ParserConfig


class RatesStorage:
    """Читает и атомарно записывает rates.json и exchange_rates.json."""

    def __init__(self, config: ParserConfig) -> None:
        self._rates_path = Path(config.RATES_FILE_PATH)
        self._history_path = Path(config.HISTORY_FILE_PATH)

    @property
    def rates_path(self) -> Path:
        return self._rates_path

    def append_history(self, records: list[dict[str, Any]]) -> int:
        """Добавляет в историю записи, которых там ещё нет (по id)."""
        history = read_json(self._history_path, [])
        if not isinstance(history, list):
            history = []
        known_ids = {item.get("id") for item in history}
        new_records = [item for item in records if item["id"] not in known_ids]
        history.extend(new_records)
        write_json_atomic(self._history_path, history)
        return len(new_records)

    def update_snapshot(self, records: list[dict[str, Any]]) -> tuple[int, str]:
        """Обновляет rates.json; более новое значение пары побеждает.

        Возвращает (сколько пар обновлено, время last_refresh).
        """
        snapshot = read_json(self._rates_path, {})
        if not isinstance(snapshot, dict):
            snapshot = {}
        pairs = snapshot.get("pairs") or {}
        updated = 0
        for record in records:
            pair = f"{record['from_currency']}_{record['to_currency']}"
            current = pairs.get(pair)
            if current and parse_iso(current["updated_at"]) >= parse_iso(
                record["timestamp"]
            ):
                continue
            pairs[pair] = {
                "rate": record["rate"],
                "updated_at": record["timestamp"],
                "source": record["source"],
            }
            updated += 1
        last_refresh = utc_now_iso()
        write_json_atomic(
            self._rates_path, {"pairs": pairs, "last_refresh": last_refresh}
        )
        return updated, last_refresh
