"""Интерактивный командный интерфейс ValutaTrade Hub."""

from __future__ import annotations

import argparse
import shlex
from dataclasses import dataclass
from typing import NoReturn

from prettytable import PrettyTable

from valutatrade_hub.core import usecases
from valutatrade_hub.core.currencies import supported_codes
from valutatrade_hub.core.exceptions import (
    ApiRequestError,
    CurrencyNotFoundError,
    InsufficientFundsError,
    NotLoggedInError,
    ValutaTradeError,
)
from valutatrade_hub.core.utils import format_amount, format_rate, format_timestamp
from valutatrade_hub.infra.database import DatabaseManager
from valutatrade_hub.infra.settings import SettingsLoader
from valutatrade_hub.logging_config import setup_logging

PROMPT = "> "
EXIT_COMMANDS = {"exit", "quit"}
SEPARATOR = "-" * 33

# Тексты сообщений для buy/sell: (успех, итоговая строка, ключ результата).
TRADE_TEXTS = {
    "buy": ("Покупка выполнена", "Оценочная стоимость покупки", "cost"),
    "sell": ("Продажа выполнена", "Оценочная выручка", "revenue"),
}


class CommandLineError(Exception):
    """Ошибка разбора аргументов команды."""


class _CliParser(argparse.ArgumentParser):
    """Парсер, который не завершает программу при ошибке."""

    def error(self, message: str) -> NoReturn:
        raise CommandLineError(message)


@dataclass
class Session:
    """Текущая сессия пользователя."""

    user_id: int | None = None
    username: str | None = None


def _build_parser() -> tuple[_CliParser, dict[str, argparse.ArgumentParser]]:
    """Создаёт парсер команд и возвращает его вместе со словарём подпарсеров."""
    parser = _CliParser(prog="valutatrade", add_help=False)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, text: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=text, description=text)

    register = add("register", "создать пользователя")
    register.add_argument("--username", required=True)
    register.add_argument("--password", required=True)

    login = add("login", "войти в систему")
    login.add_argument("--username", required=True)
    login.add_argument("--password", required=True)

    portfolio = add("show-portfolio", "показать портфель и его стоимость")
    portfolio.add_argument("--base", default=None)

    for name, text in (("buy", "купить валюту"), ("sell", "продать валюту")):
        trade = add(name, text)
        trade.add_argument("--currency", required=True)
        trade.add_argument("--amount", required=True)

    rate = add("get-rate", "получить курс одной валюты к другой")
    rate.add_argument("--from", dest="from_code", required=True)
    rate.add_argument("--to", dest="to_code", required=True)

    update = add("update-rates", "обновить курсы из внешних API")
    update.add_argument("--source", choices=("coingecko", "exchangerate"))

    show = add("show-rates", "показать курсы из локального кеша")
    show.add_argument("--currency", default=None)
    show.add_argument("--top", type=int, default=None)
    show.add_argument("--base", default=None)
    return parser, sub.choices


class CliApp:
    """Оркестрирует ввод и вывод; бизнес-логика живёт в core.usecases."""

    def __init__(self) -> None:
        self._session = Session()
        self._parser, self._commands = _build_parser()
        self._handlers = {
            "register": self._cmd_register,
            "login": self._cmd_login,
            "show-portfolio": self._cmd_show_portfolio,
            "buy": lambda args: self._cmd_trade(args, "buy"),
            "sell": lambda args: self._cmd_trade(args, "sell"),
            "get-rate": self._cmd_get_rate,
            "update-rates": self._cmd_update_rates,
            "show-rates": self._cmd_show_rates,
        }

    # ---------- главный цикл ----------

    def run(self) -> None:
        """Читает команды, пока пользователь не выйдет."""
        print("ValutaTrade Hub. Введите 'help' для списка команд, 'exit' для выхода.")
        while True:
            try:
                line = input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not self.execute(line):
                break

    def execute(self, line: str) -> bool:
        """Выполняет одну строку ввода; False означает выход."""
        try:
            tokens = shlex.split(line)
        except ValueError as error:
            print(f"Ошибка разбора команды: {error}")
            return True
        if not tokens:
            return True
        if tokens[0] in EXIT_COMMANDS:
            return False
        if tokens[0] == "help":
            self._print_help(tokens[1:])
            return True

        try:
            args = self._parser.parse_args(tokens)
        except CommandLineError as error:
            print(f"Ошибка: {error}. Введите 'help' для справки.")
            return True
        except SystemExit:
            return True
        self._dispatch(args)
        return True

    def _print_help(self, topics: list[str]) -> None:
        if topics and topics[0] in self._commands:
            self._commands[topics[0]].print_help()
            return
        print("Доступные команды:")
        for name, command in self._commands.items():
            print(f"  {name:<15} {command.description or ''}")
        print("  help <команда>  справка по команде")
        print("  exit            выход")

    def _dispatch(self, args: argparse.Namespace) -> None:
        """Вызывает обработчик и превращает исключения в понятные сообщения."""
        try:
            self._handlers[args.command](args)
        except InsufficientFundsError as error:
            print(error)
        except CurrencyNotFoundError as error:
            print(error)
            print(
                "Подсказка: help get-rate. Поддерживаемые коды: "
                + ", ".join(supported_codes())
            )
        except ApiRequestError as error:
            print(error)
            print("Повторите попытку позже и проверьте подключение к сети.")
        except ValutaTradeError as error:
            print(error)

    def _require_login(self) -> tuple[int, str]:
        if self._session.user_id is None or self._session.username is None:
            raise NotLoggedInError()
        return self._session.user_id, self._session.username

    # ---------- команды ----------

    def _cmd_register(self, args: argparse.Namespace) -> None:
        result = usecases.register(args.username, args.password)
        name = result["username"]
        print(
            f"Пользователь '{name}' зарегистрирован (id={result['user_id']}). "
            f"Войдите: login --username {name} --password ****"
        )

    def _cmd_login(self, args: argparse.Namespace) -> None:
        result = usecases.login(args.username, args.password)
        self._session = Session(result["user_id"], result["username"])
        print(f"Вы вошли как '{result['username']}'")

    def _cmd_show_portfolio(self, args: argparse.Namespace) -> None:
        user_id, username = self._require_login()
        try:
            report = usecases.show_portfolio(user_id, args.base)
        except CurrencyNotFoundError as error:
            print(f"Неизвестная базовая валюта '{error.code}'")
            return
        if not report["rows"]:
            print("У вас пока нет кошельков. Они создаются при первой покупке.")
            return
        base = report["base"]
        print(f"Портфель пользователя '{username}' (база: {base}):")
        for row in report["rows"]:
            balance = format_amount(row["code"], row["balance"])
            value = format_amount(base, row["value"])
            print(f"- {row['code']}: {balance}  → {value} {base}")
        print(SEPARATOR)
        print(f"ИТОГО: {report['total']:,.2f} {base}")

    def _cmd_trade(self, args: argparse.Namespace, action: str) -> None:
        user_id, _ = self._require_login()
        operation = usecases.buy if action == "buy" else usecases.sell
        title, total_label, total_key = TRADE_TEXTS[action]
        try:
            result = operation(user_id, args.currency, args.amount)
        except ApiRequestError as error:
            base = usecases.base_currency()
            print(f"Не удалось получить курс для {args.currency.upper()}→{base}")
            print(error)
            return
        code, base = result["currency"], result["base"]
        print(
            f"{title}: {format_amount(code, result['amount'])} {code} "
            f"по курсу {format_rate(result['rate'])} {base}/{code}"
        )
        print("Изменения в портфеле:")
        print(
            f"- {code}: было {format_amount(code, result['before'])} "
            f"→ стало {format_amount(code, result['after'])}"
        )
        print(f"{total_label}: {result[total_key]:,.2f} {base}")

    def _cmd_get_rate(self, args: argparse.Namespace) -> None:
        source, target = args.from_code.upper(), args.to_code.upper()
        try:
            info = usecases.get_rate(args.from_code, args.to_code)
        except ApiRequestError:
            print(f"Курс {source}→{target} недоступен. Повторите попытку позже.")
            return
        print(
            f"Курс {info['from_code']}→{info['to_code']}: "
            f"{format_rate(info['rate'])} "
            f"(обновлено: {format_timestamp(info['updated_at'])})"
        )
        print(
            f"Обратный курс {info['to_code']}→{info['from_code']}: "
            f"{format_rate(info['reverse_rate'])}"
        )

    def _cmd_update_rates(self, args: argparse.Namespace) -> None:
        settings = SettingsLoader()
        log_path = f"{settings.get('LOGS_DIR')}/{settings.get('PARSER_LOG_FILE')}"
        try:
            result = usecases.update_rates(args.source)
        except ApiRequestError as error:
            print(f"Не удалось обновить курсы: {error.reason}")
            print(f"Update failed. Check {log_path} for details.")
            return
        if result.errors:
            print(f"Update completed with errors. Check {log_path} for details.")
            return
        print(
            f"Update successful. Total rates updated: {result.updated}. "
            f"Last refresh: {result.last_refresh}"
        )

    def _cmd_show_rates(self, args: argparse.Namespace) -> None:
        report = usecases.show_rates(args.currency, args.top, args.base)
        print(f"Rates from cache (updated at {report['last_refresh']}):")
        table = PrettyTable(["Пара", "Курс", "Обновлено"])
        table.align["Пара"] = "l"
        table.align["Курс"] = "r"
        for pair, _, rate, updated_at in report["rows"]:
            table.add_row([pair, format_rate(rate), format_timestamp(updated_at)])
        print(table)


def main() -> None:
    """Точка входа: логирование, хранилище и интерактивный цикл."""
    setup_logging()
    DatabaseManager().ensure_storage()
    CliApp().run()
