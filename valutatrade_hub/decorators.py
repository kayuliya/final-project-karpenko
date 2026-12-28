"""Декораторы приложения."""

from __future__ import annotations

import functools
import inspect
import logging
from collections.abc import Callable
from typing import Any

from valutatrade_hub.infra.database import DatabaseManager
from valutatrade_hub.logging_config import ACTIONS_LOGGER_NAME

logger = logging.getLogger(ACTIONS_LOGGER_NAME)


def _bind_arguments(
    signature: inspect.Signature, args: tuple[Any, ...], kwargs: dict[str, Any]
) -> dict[str, Any]:
    try:
        bound = signature.bind(*args, **kwargs)
    except TypeError:
        return {}
    bound.apply_defaults()
    return dict(bound.arguments)


def _resolve_user(arguments: dict[str, Any]) -> Any:
    """Имя пользователя из аргументов; для user_id ищем имя в users.json."""
    if "username" in arguments:
        return arguments["username"]
    user_id = arguments.get("user_id")
    for item in DatabaseManager().load_users():
        if item.get("user_id") == user_id:
            return item.get("username", user_id)
    return user_id


def _format_amount(value: Any) -> str:
    try:
        return f"{float(value):.4f}"
    except (TypeError, ValueError):
        return repr(value)


def _build_message(
    action: str,
    arguments: dict[str, Any],
    result: Any,
    error: Exception | None,
    verbose: bool,
) -> str:
    parts = [action, f"user={_resolve_user(arguments)!r}"]
    if "currency_code" in arguments:
        parts.append(f"currency={arguments['currency_code']!r}")
    if "amount" in arguments:
        parts.append(f"amount={_format_amount(arguments['amount'])}")
    if isinstance(result, dict):
        if "rate" in result:
            parts.append(f"rate={result['rate']:.2f}")
        if "base" in result:
            parts.append(f"base={result['base']!r}")
        if verbose and "before" in result and "after" in result:
            parts.append(f"wallet={result['before']:.4f}->{result['after']:.4f}")
    if error is None:
        parts.append("result=OK")
    else:
        parts.append("result=ERROR")
        parts.append(f"error_type={type(error).__name__}")
        parts.append(f"error_message={str(error)!r}")
    return " ".join(parts)


def log_action(action: str, verbose: bool = False) -> Callable:
    """Логирует вызов доменной операции на уровне INFO.

    Исключения не подавляются: они записываются в лог и пробрасываются дальше.
    При verbose=True добавляется состояние кошелька «было->стало».
    """

    def decorator(func: Callable) -> Callable:
        signature = inspect.signature(func)

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            arguments = _bind_arguments(signature, args, kwargs)
            try:
                result = func(*args, **kwargs)
            except Exception as error:
                message = _build_message(action, arguments, None, error, verbose)
                logger.info("%s", message)
                raise
            logger.info("%s", _build_message(action, arguments, result, None, verbose))
            return result

        return wrapper

    return decorator
