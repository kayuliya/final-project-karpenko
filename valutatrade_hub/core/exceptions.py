"""Пользовательские исключения ValutaTrade Hub."""


class ValutaTradeError(Exception):
    """Базовое исключение приложения."""


class ValidationError(ValutaTradeError, ValueError):
    """Некорректные входные данные."""


class InsufficientFundsError(ValutaTradeError):
    """На кошельке недостаточно средств."""

    def __init__(self, available: float, required: float, code: str) -> None:
        self.available = available
        self.required = required
        self.code = code
        super().__init__(
            f"Недостаточно средств: доступно {available:.4f} {code}, "
            f"требуется {required:.4f} {code}"
        )


class CurrencyNotFoundError(ValutaTradeError):
    """Валюта не найдена в реестре."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Неизвестная валюта '{code}'")


class ApiRequestError(ValutaTradeError):
    """Сбой обращения к внешнему API или недоступность курсов."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Ошибка при обращении к внешнему API: {reason}")


class UserAlreadyExistsError(ValutaTradeError):
    """Имя пользователя уже занято."""

    def __init__(self, username: str) -> None:
        super().__init__(f"Имя пользователя '{username}' уже занято")


class UserNotFoundError(ValutaTradeError):
    """Пользователь не найден."""

    def __init__(self, username: str) -> None:
        super().__init__(f"Пользователь '{username}' не найден")


class AuthenticationError(ValutaTradeError):
    """Неверный пароль."""

    def __init__(self) -> None:
        super().__init__("Неверный пароль")


class NotLoggedInError(ValutaTradeError):
    """Команда требует входа в систему."""

    def __init__(self) -> None:
        super().__init__("Сначала выполните login")


class WalletNotFoundError(ValutaTradeError):
    """У пользователя нет кошелька в этой валюте."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(
            f"У вас нет кошелька '{code}'. Добавьте валюту: "
            "она создаётся автоматически при первой покупке."
        )


class RatesCacheEmptyError(ValutaTradeError):
    """Локальный кеш курсов пуст."""

    def __init__(self) -> None:
        super().__init__(
            "Локальный кеш курсов пуст. "
            "Выполните 'update-rates', чтобы загрузить данные."
        )


class RateNotFoundError(ValutaTradeError):
    """Курс для валюты отсутствует в кеше."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Курс для '{code}' не найден в кеше.")
