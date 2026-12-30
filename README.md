# ValutaTrade Hub

Консольная платформа для симуляции торговли валютами: виртуальный портфель
фиатных и криптовалют, покупка и продажа, актуальные курсы. Состоит из двух
частей: Core Service (CLI, пользователи, портфели) и Parser Service
(получение курсов из CoinGecko и ExchangeRate-API).

## Структура проекта
```
data/             users.json, portfolios.json, rates.json, exchange_rates.json
valutatrade_hub/
  core/           currencies, exceptions, models, usecases, utils
  infra/          settings (Singleton), database (Singleton)
  parser_service/ config, api_clients, updater, storage, scheduler
  cli/            interface
  decorators.py   logging_config.py
main.py
```

## Установка
Нужны Python 3.12 и uv.
```bash
uv sync
```

## Запуск
```bash
uv run python main.py      # или: make project / uv run project
```

## Команды CLI
register, login, show-portfolio, buy, sell, get-rate, update-rates, show-rates.

```
> register --username alice --password 1234
Пользователь 'alice' зарегистрирован (id=1). Войдите: login --username alice --password ****
> login --username alice --password 1234
Вы вошли как 'alice'
> buy --currency BTC --amount 0.05
> show-portfolio --base USD
> get-rate --from BTC --to USD
> update-rates --source coingecko
> show-rates --top 2
```

## Кеш курсов и TTL
Core читает курсы из `data/rates.json`. Срок актуальности задаётся параметром
`RATES_TTL_SECONDS` (по умолчанию 300 секунд) в секции `[tool.valutatrade]`
файла `pyproject.toml`. Если курс устарел, Core пытается обновить кеш через
Parser Service, а при неудаче выводит понятную ошибку.
История измерений хранится в `data/exchange_rates.json`.

## Parser Service и ключ API
1. Получите бесплатный ключ на https://www.exchangerate-api.com/.
2. Задайте переменную окружения `EXCHANGERATE_API_KEY` (в Git ключ не хранится):
   PowerShell: `$env:EXCHANGERATE_API_KEY="ключ"`.
3. Ручной запуск: команда `update-rates`.
   По таймеру: `uv run python -m valutatrade_hub.parser_service.scheduler`.

CoinGecko ключа не требует.

## Логи и настройки
Логи: `logs/actions.log` (операции) и `logs/parser.log` (парсер), ротация по
размеру. Все параметры лежат в `[tool.valutatrade]` файла `pyproject.toml`.
Параметр `SETTLE_IN_USD = true` включает списание и зачисление USD при buy и sell.

## Разработка
`make lint` (ruff), `make build` (сборка пакета).

## Демо
![demo](docs/demo.gif)