"""Бизнес-логика: регистрация, вход, портфель, buy/sell, курсы."""

from __future__ import annotations

from typing import Any

from valutatrade_hub.core.currencies import CryptoCurrency, get_currency
from valutatrade_hub.core.exceptions import (
    ApiRequestError,
    AuthenticationError,
    CurrencyNotFoundError,
    RateNotFoundError,
    RatesCacheEmptyError,
    UserAlreadyExistsError,
    UserNotFoundError,
    ValidationError,
)
from valutatrade_hub.core.models import Portfolio, User, Wallet
from valutatrade_hub.core.utils import (
    PIVOT_CURRENCY,
    is_fresh,
    normalize_currency_code,
    parse_iso,
    utc_now_iso,
    validate_amount,
)
from valutatrade_hub.decorators import log_action
from valutatrade_hub.infra.database import DatabaseManager
from valutatrade_hub.infra.settings import SettingsLoader
from valutatrade_hub.parser_service.updater import UpdateResult, create_updater

_settings = SettingsLoader()
_db = DatabaseManager()


def base_currency() -> str:
    """Базовая валюта по умолчанию из настроек."""
    return str(_settings.get("DEFAULT_BASE_CURRENCY"))


# ---------- пользователи ----------


@log_action("REGISTER")
def register(username: str, password: str) -> dict[str, Any]:
    """Регистрирует пользователя и создаёт ему пустой портфель."""
    name = User.validate_username(username)
    users = _db.load_users()
    if any(item["username"] == name for item in users):
        raise UserAlreadyExistsError(name)
    User.validate_password(password)

    user_id = max((item["user_id"] for item in users), default=0) + 1
    user = User.create(user_id, name, password)
    users.append(user.to_dict())
    _db.save_users(users)

    portfolios = _db.load_portfolios()
    portfolios.append(Portfolio(user_id).to_dict())
    _db.save_portfolios(portfolios)
    return {"user_id": user_id, "username": name}


@log_action("LOGIN")
def login(username: str, password: str) -> dict[str, Any]:
    """Проверяет имя и пароль, возвращает данные пользователя."""
    for item in _db.load_users():
        if item["username"] == username:
            user = User.from_dict(item)
            if not user.verify_password(password):
                raise AuthenticationError()
            return {"user_id": user.user_id, "username": user.username}
    raise UserNotFoundError(username)


# ---------- портфель ----------


def _load_portfolio(user_id: int) -> Portfolio:
    for item in _db.load_portfolios():
        if item["user_id"] == user_id:
            return Portfolio.from_dict(item)
    return Portfolio(user_id)


def _save_portfolio(portfolio: Portfolio) -> None:
    portfolios = _db.load_portfolios()
    payload = portfolio.to_dict()
    for index, item in enumerate(portfolios):
        if item["user_id"] == portfolio.user_id:
            portfolios[index] = payload
            break
    else:
        portfolios.append(payload)
    _db.save_portfolios(portfolios)


def _get_or_create_wallet(portfolio: Portfolio, code: str) -> Wallet:
    if code in portfolio.wallets:
        return portfolio.get_wallet(code)
    return portfolio.add_currency(code)


def show_portfolio(user_id: int, base: str | None = None) -> dict[str, Any]:
    """Кошельки пользователя и их стоимость в базовой валюте."""
    base_code = get_currency(normalize_currency_code(base or base_currency())).code
    portfolio = _load_portfolio(user_id)

    def rate_getter(from_code: str, to_code: str) -> float:
        return get_rate(from_code, to_code)["rate"]

    values = portfolio.get_values(base_code, rate_getter)
    rows = [
        {"code": code, "balance": wallet.balance, "value": values[code]}
        for code, wallet in sorted(portfolio.wallets.items())
    ]
    return {"base": base_code, "rows": rows, "total": sum(values.values())}


# ---------- курсы ----------


def _usd_quote(pairs: dict[str, Any], code: str) -> tuple[float, str | None] | None:
    """Курс валюты к USD и время обновления (из кеша)."""
    if code == PIVOT_CURRENCY:
        return 1.0, None
    entry = pairs.get(f"{code}_{PIVOT_CURRENCY}")
    if not entry or float(entry["rate"]) <= 0:
        return None
    return float(entry["rate"]), entry["updated_at"]


def _resolve_rate(
    pairs: dict[str, Any], source: str, target: str
) -> tuple[float, str] | None:
    """Курс source→target через USD и самое старое время обновления."""
    left = _usd_quote(pairs, source)
    right = _usd_quote(pairs, target)
    if left is None or right is None:
        return None
    stamps = [stamp for stamp in (left[1], right[1]) if stamp]
    updated_at = min(stamps, key=parse_iso) if stamps else utc_now_iso()
    return left[0] / right[0], updated_at


def _refresh_cache() -> str | None:
    """Пытается обновить кеш; возвращает описание проблемы или None."""
    try:
        result = update_rates()
    except ApiRequestError as error:
        return error.reason
    return "; ".join(result.errors) or None


def get_rate(from_code: str, to_code: str) -> dict[str, Any]:
    """Курс from→to с учётом TTL кеша.

    Если кеш устарел или пары нет, пробуем обновить его через Parser Service;
    при неудаче бросаем ApiRequestError.
    """
    source = get_currency(normalize_currency_code(from_code)).code
    target = get_currency(normalize_currency_code(to_code)).code
    if source == target:
        return {
            "from_code": source,
            "to_code": target,
            "rate": 1.0,
            "reverse_rate": 1.0,
            "updated_at": utc_now_iso(),
        }

    ttl = int(_settings.get("RATES_TTL_SECONDS"))
    resolved = _resolve_rate(_db.load_rates()["pairs"], source, target)
    if resolved is None or not is_fresh(resolved[1], ttl):
        problem = _refresh_cache()
        resolved = _resolve_rate(_db.load_rates()["pairs"], source, target)
        if resolved is None or not is_fresh(resolved[1], ttl):
            raise ApiRequestError(
                problem or f"курс {source}→{target} отсутствует или устарел"
            )
    rate, updated_at = resolved
    return {
        "from_code": source,
        "to_code": target,
        "rate": rate,
        "reverse_rate": 1 / rate,
        "updated_at": updated_at,
    }


def update_rates(source: str | None = None) -> UpdateResult:
    """Запускает Parser Service (все источники или один)."""
    return create_updater(source).run_update()


def _is_crypto(code: str) -> bool:
    try:
        return isinstance(get_currency(code), CryptoCurrency)
    except CurrencyNotFoundError:
        return False


def show_rates(
    currency: str | None = None,
    top: int | None = None,
    base: str | None = None,
) -> dict[str, Any]:
    """Курсы из локального кеша с фильтрами --currency, --top, --base."""
    if top is not None and top <= 0:
        raise ValidationError("'top' должен быть положительным целым числом")
    cache = _db.load_rates()
    pairs = cache["pairs"]
    if not pairs:
        raise RatesCacheEmptyError()

    base_code = normalize_currency_code(base) if base else PIVOT_CURRENCY
    if _usd_quote(pairs, base_code) is None:
        raise RateNotFoundError(base_code)

    codes = {key.split("_")[0] for key in pairs} | {PIVOT_CURRENCY}
    codes.discard(base_code)
    if currency:
        wanted = normalize_currency_code(currency)
        if wanted not in codes:
            raise RateNotFoundError(wanted)
        codes = {wanted}

    rows: list[tuple[str, str, float, str]] = []
    for code in sorted(codes):
        resolved = _resolve_rate(pairs, code, base_code)
        if resolved:
            rows.append((f"{code}_{base_code}", code, resolved[0], resolved[1]))
    if top is not None:
        crypto_rows = [row for row in rows if _is_crypto(row[1])]
        rows = sorted(crypto_rows, key=lambda row: row[2], reverse=True)[:top]
    if not rows:
        raise RateNotFoundError(currency or base_code)
    return {"rows": rows, "last_refresh": cache["last_refresh"]}


# ---------- торговые операции ----------


def _settle_in_usd() -> bool:
    return bool(_settings.get("SETTLE_IN_USD"))


@log_action("BUY", verbose=True)
def buy(user_id: int, currency_code: str, amount: float) -> dict[str, Any]:
    """Покупка валюты: увеличивает баланс кошелька (автосоздание кошелька)."""
    code = get_currency(normalize_currency_code(currency_code)).code
    value = validate_amount(amount)
    base = base_currency()
    rate = get_rate(code, base)["rate"]

    portfolio = _load_portfolio(user_id)
    wallet = _get_or_create_wallet(portfolio, code)
    before = wallet.balance
    cost = value * rate
    if _settle_in_usd() and code != base:
        _get_or_create_wallet(portfolio, base).withdraw(cost)
    wallet.deposit(value)
    _save_portfolio(portfolio)
    return {
        "currency": code,
        "amount": value,
        "rate": rate,
        "base": base,
        "before": before,
        "after": wallet.balance,
        "cost": cost,
    }


@log_action("SELL", verbose=True)
def sell(user_id: int, currency_code: str, amount: float) -> dict[str, Any]:
    """Продажа валюты: уменьшает баланс кошелька."""
    code = get_currency(normalize_currency_code(currency_code)).code
    value = validate_amount(amount)
    base = base_currency()

    portfolio = _load_portfolio(user_id)
    wallet = portfolio.get_wallet(code)
    before = wallet.balance
    wallet.withdraw(value)
    rate = get_rate(code, base)["rate"]
    revenue = value * rate
    if _settle_in_usd() and code != base:
        _get_or_create_wallet(portfolio, base).deposit(revenue)
    _save_portfolio(portfolio)
    return {
        "currency": code,
        "amount": value,
        "rate": rate,
        "base": base,
        "before": before,
        "after": wallet.balance,
        "revenue": revenue,
    }
