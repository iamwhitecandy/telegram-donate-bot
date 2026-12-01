# Telegram Donate Bot (Stars + CryptoBot + Affiliate Promocodes)

[English](#english) | [Русский](#русский)

## English

An `aiogram 3` Telegram bot for in-game balance top-ups backed by the shared GravitLauncher MariaDB/MySQL database. Supports payments via **Telegram Stars (XTR)**, cryptocurrency invoices via **Crypto Pay API (`@CryptoBot`)**, and an affiliate promo code system with commission accounting and payout tracking.

### Features

- **Telegram Stars (XTR)**: invoice creation, `pre_checkout_query`, `successful_payment` handling, startup reconciliation for missed payments, manual `/sync_stars`, and refunds via `/refund` or the standalone `refund_stars.py` utility.
- **CryptoBot (Crypto Pay API)**: fiat USD invoices payable in USDT, TON, BTC, TRX, or NOT; a background poller checking pending invoices every 15 seconds; manual status checks; HMAC-SHA256 webhook signature verification; and mock mode for local testing.
- **Affiliate promo codes**: applies a player discount while automatically crediting partner commission percentages (creators/streamers) on every settled payment, with expiry dates and usage caps.
- **Admin panel (`/admin`)**: restricted by `ADMIN_IDS`, featuring an FSM promo-code creation wizard, toggle/extension controls, partner balance and payout recording, and revenue summaries.
- **Database reliability**: atomic MariaDB/MySQL transactions, duplicate-credit protection keyed on unique `telegram_payment_id`, and automatic schema migration on startup.

### Stack

- Python 3.10+
- `aiogram 3`, `aiohttp`, `PyMySQL`, `python-dotenv`
- MariaDB / MySQL, Telegram Bot API, Crypto Pay API

### Repository Structure

- `main.py` — entry point, DB health check and auto-migration, Stars reconciliation, and CryptoBot background poller.
- `config.py` — environment variable loader (`.env`) and donation package catalog.
- `database.py` — MariaDB/MySQL layer, automatic schema migrations, transactions, promo codes, partner payouts, and analytics.
- `crypto_pay.py` — async Crypto Pay API client (`mainnet`/`testnet`, mock mode, and HMAC-SHA256 webhook signature verification).
- `keyboards.py` — inline keyboards for user flows and the admin panel.
- `handlers/common.py` — `/start` and main menu navigation.
- `handlers/donate.py` — package/custom amount selection, Stars checkout, `/sync_stars`, `/refund`, `/myid`, `/test_donate`.
- `handlers/crypto_donate.py` — CryptoBot invoice creation and payment verification.
- `handlers/promocodes.py` — promo code entry and validation (`/promo`).
- `handlers/admin.py` — admin panel handlers (`/admin`).
- `refund_stars.py` — standalone script to refund the latest Stars transaction.
- `test_flow.py`, `test_crypto_and_promos.py` — integration tests covering DB updates, promo accounting, and mock invoices.
- `run.sh`, `run.bat`, `install_service.sh`, `candy-donate-bot.service` — startup scripts and `systemd` service installer.

### Configuration & Running

1. Copy the environment template and fill in your credentials:
   ```bash
   cp .env.example .env
   ```
   Key `.env` variables:
   - `BOT_TOKEN` — bot token from `@BotFather`.
   - `BOT_USERNAME` — bot username (without `@`, used for CryptoBot return links).
   - `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASS`, `DB_NAME` — MariaDB/MySQL connection settings (expects an existing `users` table with a `username` column; missing columns and tables are created automatically).
   - `SITE_URL` — optional project website URL (if omitted, the website button is hidden).
   - `ADMIN_IDS` — comma-separated list of admin Telegram user IDs.
   - `CRYPTO_BOT_TOKEN`, `CRYPTO_BOT_NET` (`mainnet` or `testnet`), `COIN_PRICE_USD` — `@CryptoBot` settings.
   - `TEST_MODE` — when `True`, enables `/test_donate` and CryptoPay mock invoices.

2. Install dependencies and run the bot:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   python main.py
   ```
   To install and enable the `systemd` service on Linux, run `sudo ./install_service.sh`.

3. Run integration tests (requires a test database containing `TEST_USERNAME`, defaulting to `test_player`):
   ```bash
   TEST_USERNAME=test_player python test_flow.py
   TEST_USERNAME=test_player python test_crypto_and_promos.py
   ```

### Commands

- `/start` — open the main menu.
- `/promo [CODE]` — apply a promo code.
- `/myid` — display your Telegram user ID.
- `/admin` — open the admin panel.
- `/sync_stars` — synchronize Telegram Stars transaction history.
- `/refund <payment_id>` — issue a payment refund (admins only).
- `/test_donate` — credit a test top-up (only active when `TEST_MODE=True`).

### Related Ecosystem

- [minecraft-web-portal](https://github.com/iamwhitecandy/minecraft-web-portal) — registration web portal, 3D skin cabinet, and billing API (Node.js + MariaDB).
- [minecraft-fabric-mods](https://github.com/iamwhitecandy/minecraft-fabric-mods) — collection of 20 modular Fabric 1.21.1 mods.
- [minecraft-launcher-infra](https://github.com/iamwhitecandy/minecraft-launcher-infra) — GravitLauncher 5.7 infrastructure, standalone C# bootstrapper, and MariaDB SQL schemas.

---

## Русский

Telegram-бот на `aiogram 3` для пополнения внутриигрового баланса (интеграция с БД MariaDB/MySQL лаунчера GravitLauncher). Поддерживает оплату через **Telegram Stars (XTR)**, криптовалюту через **Crypto Pay API (`@CryptoBot`)** и партнёрскую систему промокодов с учётом комиссий и выплат.

### Возможности

- **Telegram Stars (XTR)**: выставление инвойсов, `pre_checkout_query`, обработка `successful_payment`, автоматическая сверка пропущенных платежей при старте и команда `/sync_stars`, возврат через `/refund` и утилиту `refund_stars.py`.
- **CryptoBot (Crypto Pay API)**: создание фиатных USD-инвойсов с оплатой в USDT/TON/BTC/TRX/NOT, фоновый poller активных счетов каждые 15 секунд, ручная проверка статуса и mock-режим для локального тестирования.
- **Партнёрские промокоды**: скидка игроку и автоматическое начисление процента комиссии партнёру (ютуберу/стримеру) при каждой оплате, контроль срока действия и лимита активаций.
- **Админ-панель (`/admin`)**: защита по `ADMIN_IDS`, пошаговый мастер создания промокодов (FSM), управление статусом и продлением срока, учёт балансов и фиксация выплат, финансовая сводка.
- **Надёжность БД**: атомарные транзакции в MariaDB/MySQL, защита от повторного зачисления по уникальному ID платежа (`telegram_payment_id`) и автоматическая миграция таблиц при запуске.

### Стек

- Python 3.10+
- `aiogram 3`, `aiohttp`, `PyMySQL`, `python-dotenv`
- MariaDB / MySQL, Telegram Bot API, Crypto Pay API

### Структура проекта

- `main.py` — точка входа, проверка БД и автомиграция, синхронизация Stars, фоновый poller CryptoBot.
- `config.py` — конфигурация из `.env` и список донат-пакетов.
- `database.py` — работа с MariaDB/MySQL, автомиграция схемы, транзакции, промокоды, выплаты и статистика.
- `crypto_pay.py` — асинхронный клиент Crypto Pay API (mainnet/testnet + mock-режим + проверка HMAC-SHA256 подписи webhook).
- `keyboards.py` — inline-клавиатуры пользовательского меню и админ-панели.
- `handlers/common.py` — `/start` и навигация главного меню.
- `handlers/donate.py` — выбор пакета или произвольной суммы, оплата Stars, `/sync_stars`, `/refund`, `/myid`, `/test_donate`.
- `handlers/crypto_donate.py` — создание и проверка инвойсов CryptoBot.
- `handlers/promocodes.py` — ввод и валидация промокода (`/promo`).
- `handlers/admin.py` — панель администратора (`/admin`).
- `refund_stars.py` — standalone-скрипт возврата последнего платежа Stars.
- `test_flow.py`, `test_crypto_and_promos.py` — интеграционные тесты БД, промокодов и mock-инвойсов.
- `run.sh`, `run.bat`, `install_service.sh`, `candy-donate-bot.service` — скрипты запуска и установки systemd-сервиса.

### Настройка и запуск

1. Скопируйте шаблон конфигурации и заполните переменные:
   ```bash
   cp .env.example .env
   ```
   Основные параметры в `.env`:
   - `BOT_TOKEN` — токен от `@BotFather`.
   - `BOT_USERNAME` — юзернейм бота (без `@`, для кнопки возврата из CryptoBot).
   - `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASS`, `DB_NAME` — доступ к MariaDB/MySQL (ожидается существующая таблица `users` с колонкой `username`; недостающие колонки и таблицы создаются автоматически).
   - `SITE_URL` — ссылка на сайт проекта (если не задана, кнопка сайта скрывается).
   - `ADMIN_IDS` — Telegram ID администраторов через запятую.
   - `CRYPTO_BOT_TOKEN`, `CRYPTO_BOT_NET` (`mainnet` или `testnet`), `COIN_PRICE_USD` — настройки `@CryptoBot`.
   - `TEST_MODE` — при `True` включает `/test_donate` и mock-инвойсы CryptoPay.

2. Установите зависимости и запустите бота:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   python main.py
   ```
   Для автозапуска на Linux-сервере можно использовать `sudo ./install_service.sh`.

3. Запуск интеграционных тестов (требуется тестовая БД с пользователем `TEST_USERNAME`, по умолчанию `test_player`):
   ```bash
   TEST_USERNAME=test_player python test_flow.py
   TEST_USERNAME=test_player python test_crypto_and_promos.py
   ```

### Команды

- `/start` — главное меню.
- `/promo [CODE]` — применить промокод.
- `/myid` — показать свой Telegram ID.
- `/admin` — панель администратора.
- `/sync_stars` — синхронизировать историю транзакций Telegram Stars.
- `/refund <payment_id>` — оформить возврат платежа (только для администраторов).
- `/test_donate` — тестовое начисление (только при `TEST_MODE=True`).

### Связанные проекты экосистемы

- [minecraft-web-portal](https://github.com/iamwhitecandy/minecraft-web-portal) — веб-портал регистрации, 3D-кабинет скинов и API биллинга (Node.js + MariaDB).
- [minecraft-fabric-mods](https://github.com/iamwhitecandy/minecraft-fabric-mods) — коллекция из 20 модульных Fabric 1.21.1 модов.
- [minecraft-launcher-infra](https://github.com/iamwhitecandy/minecraft-launcher-infra) — инфраструктура GravitLauncher 5.7, C#-бутстраппер и SQL-схемы MariaDB.
