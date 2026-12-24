"""Доменные модели: User, Wallet, Portfolio."""

from __future__ import annotations

import hashlib
import hmac
import math
import secrets
from collections.abc import Callable
from datetime import datetime
from typing import Any

from valutatrade_hub.core.currencies import get_currency
from valutatrade_hub.core.exceptions import (
    InsufficientFundsError,
    ValidationError,
    WalletNotFoundError,
)
from valutatrade_hub.core.utils import (
    PIVOT_CURRENCY,
    fallback_rate,
    format_amount,
    normalize_currency_code,
    validate_amount,
)

MIN_PASSWORD_LENGTH = 4
SALT_BYTES = 4

RateGetter = Callable[[str, str], float]


class User:
    """Пользователь системы. Пароль хранится только в виде хеша с солью."""

    def __init__(
        self,
        user_id: int,
        username: str,
        hashed_password: str,
        salt: str,
        registration_date: datetime,
    ) -> None:
        self._user_id = user_id
        self._username = self.validate_username(username)
        self._hashed_password = hashed_password
        self._salt = salt
        self._registration_date = registration_date

    @staticmethod
    def validate_username(username: str) -> str:
        """Имя не может быть пустым."""
        if not isinstance(username, str) or not username.strip():
            raise ValidationError("Имя пользователя не может быть пустым")
        return username.strip()

    @staticmethod
    def validate_password(password: str) -> str:
        """Пароль должен быть не короче MIN_PASSWORD_LENGTH символов."""
        if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
            raise ValidationError(
                f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов"
            )
        return password

    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        return hashlib.sha256((password + salt).encode("utf-8")).hexdigest()

    @classmethod
    def create(cls, user_id: int, username: str, password: str) -> User:
        """Создаёт нового пользователя: генерирует соль и хеширует пароль."""
        cls.validate_password(password)
        salt = secrets.token_hex(SALT_BYTES)
        return cls(
            user_id=user_id,
            username=username,
            hashed_password=cls._hash_password(password, salt),
            salt=salt,
            registration_date=datetime.now().replace(microsecond=0),
        )

    @property
    def user_id(self) -> int:
        return self._user_id

    @property
    def username(self) -> str:
        return self._username

    @username.setter
    def username(self, value: str) -> None:
        self._username = self.validate_username(value)

    @property
    def hashed_password(self) -> str:
        return self._hashed_password

    @property
    def salt(self) -> str:
        return self._salt

    @property
    def registration_date(self) -> datetime:
        return self._registration_date

    def get_user_info(self) -> dict[str, Any]:
        """Информация о пользователе без пароля."""
        return {
            "user_id": self._user_id,
            "username": self._username,
            "registration_date": self._registration_date.isoformat(),
        }

    def change_password(self, new_password: str) -> None:
        """Меняет пароль: новая соль и новый хеш."""
        self.validate_password(new_password)
        self._salt = secrets.token_hex(SALT_BYTES)
        self._hashed_password = self._hash_password(new_password, self._salt)

    def verify_password(self, password: str) -> bool:
        """Сравнивает хеш введённого пароля с сохранённым."""
        candidate = self._hash_password(password, self._salt)
        return hmac.compare_digest(candidate, self._hashed_password)

    def to_dict(self) -> dict[str, Any]:
        """Представление для users.json (дата в ISO-формате)."""
        return {
            "user_id": self._user_id,
            "username": self._username,
            "hashed_password": self._hashed_password,
            "salt": self._salt,
            "registration_date": self._registration_date.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> User:
        """Создаёт пользователя из записи users.json."""
        return cls(
            user_id=int(data["user_id"]),
            username=data["username"],
            hashed_password=data["hashed_password"],
            salt=data["salt"],
            registration_date=datetime.fromisoformat(data["registration_date"]),
        )


class Wallet:
    """Кошелёк пользователя для одной валюты."""

    def __init__(self, currency_code: str, balance: float = 0.0) -> None:
        self.currency_code = normalize_currency_code(currency_code)
        self._balance = 0.0
        self.balance = balance

    @property
    def balance(self) -> float:
        return self._balance

    @balance.setter
    def balance(self, value: float) -> None:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValidationError("Баланс должен быть числом")
        if not math.isfinite(value) or value < 0:
            raise ValidationError("Баланс не может быть отрицательным")
        self._balance = float(value)

    def deposit(self, amount: float) -> None:
        """Пополняет баланс на положительную сумму."""
        self.balance = self._balance + validate_amount(amount)

    def withdraw(self, amount: float) -> None:
        """Снимает средства, если их достаточно."""
        value = validate_amount(amount)
        if value > self._balance:
            raise InsufficientFundsError(self._balance, value, self.currency_code)
        self.balance = self._balance - value

    def get_balance_info(self) -> str:
        """Текстовое описание текущего баланса."""
        amount = format_amount(self.currency_code, self._balance)
        return f"{self.currency_code}: {amount}"

    def to_dict(self) -> dict[str, Any]:
        """Представление для portfolios.json."""
        return {"currency_code": self.currency_code, "balance": self._balance}

    @classmethod
    def from_dict(cls, code: str, data: dict[str, Any]) -> Wallet:
        """Создаёт кошелёк из записи портфеля."""
        return cls(data.get("currency_code", code), float(data.get("balance", 0.0)))


class Portfolio:
    """Все кошельки одного пользователя."""

    def __init__(
        self,
        user_id: int,
        wallets: dict[str, Wallet] | None = None,
        user: User | None = None,
    ) -> None:
        self._user_id = user_id
        self._user = user
        self._wallets: dict[str, Wallet] = dict(wallets or {})

    @property
    def user_id(self) -> int:
        return self._user_id

    @property
    def user(self) -> User | None:
        """Объект пользователя (только чтение)."""
        return self._user

    @property
    def wallets(self) -> dict[str, Wallet]:
        """Копия словаря кошельков."""
        return dict(self._wallets)

    def add_currency(self, currency_code: str) -> Wallet:
        """Создаёт новый кошелёк; код валюты должен быть уникален."""
        code = get_currency(normalize_currency_code(currency_code)).code
        if code in self._wallets:
            raise ValidationError(f"Кошелёк '{code}' уже есть в портфеле")
        wallet = Wallet(code)
        self._wallets[code] = wallet
        return wallet

    def get_wallet(self, currency_code: str) -> Wallet:
        """Возвращает кошелёк по коду валюты."""
        code = normalize_currency_code(currency_code)
        try:
            return self._wallets[code]
        except KeyError:
            raise WalletNotFoundError(code) from None

    def get_values(
        self,
        base_currency: str = PIVOT_CURRENCY,
        rate_getter: RateGetter | None = None,
    ) -> dict[str, float]:
        """Стоимость каждого кошелька в базовой валюте."""
        base = get_currency(normalize_currency_code(base_currency)).code
        get_rate = rate_getter or fallback_rate
        values: dict[str, float] = {}
        for code, wallet in self._wallets.items():
            rate = 1.0 if code == base else get_rate(code, base)
            values[code] = wallet.balance * rate
        return values

    def get_total_value(
        self,
        base_currency: str = PIVOT_CURRENCY,
        rate_getter: RateGetter | None = None,
    ) -> float:
        """Общая стоимость портфеля в базовой валюте."""
        return sum(self.get_values(base_currency, rate_getter).values())

    def to_dict(self) -> dict[str, Any]:
        """Представление для portfolios.json."""
        return {
            "user_id": self._user_id,
            "wallets": {code: w.to_dict() for code, w in self._wallets.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Portfolio:
        """Создаёт портфель из записи portfolios.json."""
        wallets = {
            code: Wallet.from_dict(code, item)
            for code, item in data.get("wallets", {}).items()
        }
        return cls(int(data["user_id"]), wallets)
