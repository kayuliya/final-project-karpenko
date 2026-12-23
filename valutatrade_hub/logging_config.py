"""Настройка логирования: формат, уровень, ротация файлов."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from valutatrade_hub.infra.settings import SettingsLoader

ACTIONS_LOGGER_NAME = "valutatrade.actions"
PARSER_LOGGER_NAME = "valutatrade.parser"
CONSOLE_FORMAT = "%(levelname)s: %(message)s"


def _configure_logger(
    name: str,
    file_path: Path,
    level: int,
    file_formatter: logging.Formatter,
    console: bool,
) -> None:
    logger = logging.getLogger(name)
    if logger.handlers:
        return
    logger.setLevel(level)
    logger.propagate = False

    settings = SettingsLoader()
    file_handler = RotatingFileHandler(
        file_path,
        maxBytes=int(settings.get("LOG_MAX_BYTES")),
        backupCount=int(settings.get("LOG_BACKUP_COUNT")),
        encoding="utf-8",
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    if console:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(logging.Formatter(CONSOLE_FORMAT))
        logger.addHandler(console_handler)


def setup_logging() -> None:
    """Настраивает логгеры действий и парсера (повторный вызов безопасен).

    Формат файла actions.log (строка):
    INFO 2025-10-09T12:05:22 BUY user='alice' currency='BTC' ...
    Ротация по размеру: LOG_MAX_BYTES, хранится LOG_BACKUP_COUNT архивов.
    """
    settings = SettingsLoader()
    logs_dir = Path(settings.get("LOGS_DIR"))
    logs_dir.mkdir(parents=True, exist_ok=True)

    level = getattr(logging, str(settings.get("LOG_LEVEL")).upper(), logging.INFO)
    formatter = logging.Formatter(
        settings.get("LOG_FORMAT"), settings.get("LOG_DATE_FORMAT")
    )
    _configure_logger(
        ACTIONS_LOGGER_NAME,
        logs_dir / settings.get("ACTIONS_LOG_FILE"),
        level,
        formatter,
        console=False,
    )
    _configure_logger(
        PARSER_LOGGER_NAME,
        logs_dir / settings.get("PARSER_LOG_FILE"),
        level,
        formatter,
        console=True,
    )
