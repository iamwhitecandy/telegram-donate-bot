import uuid
import logging
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import config
from database import db
from keyboards import (
    donate_packs_keyboard,
    confirm_custom_keyboard,
    payment_methods_keyboard,
    main_menu_keyboard,
    back_to_menu_keyboard
)
from handlers.crypto_donate import create_and_send_crypto_invoice

logger = logging.getLogger(__name__)
donate_router = Router()

class DonateFlow(StatesGroup):
    waiting_for_username = State()
    waiting_for_custom_amount = State()
    waiting_for_test_username = State()


@donate_router.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery):
    payload_parts = pre_checkout_query.invoice_payload.split(":")
    if len(payload_parts) >= 3:
        username = payload_parts[2]
        user = db.get_user_by_username(username)
        if user:
            await pre_checkout_query.answer(ok=True)
            return

    await pre_checkout_query.answer(ok=False, error_message="Игровой аккаунт не найден в базе проекта.")


@donate_router.message(F.successful_payment)
async def successful_payment_handler(message: Message, state: FSMContext):
    # Registered before FSM-scoped text handlers so Stars payments always complete
    await state.clear()
    sp = message.successful_payment
    payload = sp.invoice_payload
    parts = payload.split(":")

    promo_code = None
    orig_stars = None

    if len(parts) >= 7:
        # pack_id:tg_id:username:coins:discounted_stars:orig_stars:promo_code
        _, _, username, coins_str, stars_str, orig_stars_str, promo_code = parts[:7]
        try:
            coins = int(coins_str)
            stars = int(stars_str)
            orig_stars = float(orig_stars_str)
        except ValueError:
            coins = sp.total_amount
            stars = sp.total_amount
    elif len(parts) >= 5:
        _, _, username, coins_str, stars_str = parts[:5]
        try:
            coins = int(coins_str)
            stars = int(stars_str)
        except ValueError:
            coins = sp.total_amount
            stars = sp.total_amount
    else:
        coins = sp.total_amount
        stars = sp.total_amount
        username = "unknown"

    payment_id = sp.telegram_payment_charge_id
    success, new_balance, msg = db.add_donation(
        username=username,
        telegram_id=message.from_user.id,
        amount=coins,
        stars_amount=stars,
        payment_id=payment_id,
        payment_method="STARS",
        fiat_amount=0.0,
        currency="XTR",
        promocode=promo_code if promo_code else None,
        original_price=orig_stars
    )

    if success:
        promo_info = f"🎟 Применён промокод: <code>{promo_code}</code>\n" if promo_code else ""
        text = (
            f"🎉 <b>Оплата прошла успешно!</b>\n\n"
            f"👤 Игрок: <code>{username}</code>\n"
            f"➕ Зачислено: <b>+{coins} {config.CURRENCY_SYMBOL}</b>\n"
            f"⭐️ Оплачено: <b>{stars} Stars</b>\n"
            f"{promo_info}\n"
            f"Монеты уже поступили на счёт игрока и доступны на сервере в <b>/donate</b>!"
        )
        await message.answer(text, reply_markup=main_menu_keyboard(), parse_mode="HTML")
    else:
        logger.critical(f"Payment {payment_id} succeeded in TG but DB update failed for {username}: {msg}")
        await message.answer(
            f"⚠️ Платёж зафиксирован, но возникла ошибка обновления в базе: {msg}.\n"
            f"Номер транзакции: <code>{payment_id}</code>. Обратитесь к администрации.",
            reply_markup=main_menu_keyboard(),
            parse_mode="HTML"
        )


@donate_router.callback_query(F.data == "start_donate")
async def cb_start_donate(callback: CallbackQuery, state: FSMContext):
    linked_user = db.get_user_by_telegram_id(callback.from_user.id)
    if linked_user:
        await state.update_data(username=linked_user["username"])
        await show_method_selection(callback.message, linked_user["username"], state, is_edit=True)
        await callback.answer()
        return

    await state.set_state(DonateFlow.waiting_for_username)
    text = (
        "🍬 <b>Пополнение баланса</b>\n\n"
        "Отправьте в чат <b>никнейм игрока</b>, которому хотите зачислить монеты:\n\n"
        "<i>Например: Steve</i>"
    )
    await callback.message.edit_text(text, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")
    await callback.answer()


@donate_router.callback_query(F.data.startswith("select_user:"))
async def cb_select_user(callback: CallbackQuery, state: FSMContext):
    username = callback.data.split(":")[1]
    user = db.get_user_by_username(username)
    if not user:
        await callback.answer("Пользователь не найден!", show_alert=True)
        return

    await state.update_data(username=user["username"])
    await show_method_selection(callback.message, user["username"], state, is_edit=True)
    await callback.answer()


@donate_router.message(DonateFlow.waiting_for_username, F.text)
async def process_donate_username(message: Message, state: FSMContext):
    raw_username = message.text.strip()
    user = db.get_user_by_username(raw_username)

    if not user:
        await message.answer(
            f"❌ Игрок <code>{raw_username}</code> не найден в базе проекта.\n"
            f"Проверьте правильность ника (с учётом регистра) и попробуйте снова:",
            reply_markup=back_to_menu_keyboard(),
            parse_mode="HTML"
        )
        return

    await state.update_data(username=user["username"])
    await show_method_selection(message, user["username"], state, is_edit=False)


@donate_router.message(DonateFlow.waiting_for_username)
async def process_donate_username_fallback(message: Message):
    await message.answer("⚠️ Пожалуйста, введите никнейм игрока текстовым сообщением:")


async def show_method_selection(target, username: str, state: FSMContext, is_edit: bool = False):
    data = await state.get_data()
    promo_code = data.get("active_promo")
    promo = None
    if promo_code:
        valid, _, p = db.validate_promocode(promo_code)
        if valid:
            promo = p

    promo_text = ""
    if promo:
        promo_text = f"\n🎟 <b>Активен промокод:</b> <code>{promo['code']}</code> (Скидка <b>{promo['discount_percent']}%</b>)\n"

    text = (
        f"🍬 <b>Пополнение для игрока:</b> <code>{username}</code>\n"
        f"{promo_text}\n"
        f"Выберите удобный способ оплаты:\n\n"
        f"• <b>⭐️ Telegram Stars</b> — быстрая оплата в 1 клик с баланса Telegram\n"
        f"• <b>💎 Криптовалюта (@CryptoBot)</b> — USDT, TON, BTC, TRX, NOT с Telegram кошелька или биржи"
    )
    kb = payment_methods_keyboard(username, promo)
    if is_edit:
        await target.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")


@donate_router.callback_query(F.data.startswith("method:"))
async def cb_choose_method(callback: CallbackQuery, state: FSMContext):
    _, method, username = callback.data.split(":")
    await state.update_data(payment_method=method, username=username)

    data = await state.get_data()
    promo_code = data.get("active_promo")
    promo = None
    if promo_code:
        valid, _, p = db.validate_promocode(promo_code)
        if valid:
            promo = p

    method_name = "Telegram Stars ⭐️" if method == "STARS" else "Криптовалюта 💎 (@CryptoBot)"
    promo_info = f"\n🔥 Применена скидка <b>{promo['discount_percent']}%</b> по промокоду <code>{promo['code']}</code>!\n" if promo else ""

    text = (
        f"💳 Способ оплаты: <b>{method_name}</b>\n"
        f"👤 Игрок: <code>{username}</code>\n"
        f"{promo_info}\n"
        f"Выберите пакет монет или введите произвольную сумму:"
    )
    kb = donate_packs_keyboard(username, method=method, promo=promo)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@donate_router.callback_query(F.data.startswith("choose_method:"))
async def cb_back_to_packs(callback: CallbackQuery, state: FSMContext):
    _, method, username = callback.data.split(":")
    await cb_choose_method(callback, state)


@donate_router.callback_query(F.data.startswith("buy_pack:"))
async def cb_buy_pack(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split(":")
    if len(parts) < 4:
        await callback.answer("Ошибка формата!", show_alert=True)
        return

    _, method, pack_id, username = parts
    user = db.get_user_by_username(username)
    if not user:
        await callback.answer("Пользователь не найден в базе!", show_alert=True)
        return

    pack = next((p for p in config.PACKS if p.id == pack_id), None)
    if not pack:
        await callback.answer("Пакет не найден!", show_alert=True)
        return

    data = await state.get_data()
    promo_code = data.get("active_promo")
    promo = None
    if promo_code:
        valid, _, p = db.validate_promocode(promo_code)
        if valid:
            promo = p

    discount_pct = promo["discount_percent"] if promo else 0

    if method == "STARS":
        discounted_stars = max(1, int(round(pack.stars * (100 - discount_pct) / 100))) if discount_pct > 0 else pack.stars
        payload = f"{pack.id}:{callback.from_user.id}:{user['username']}:{pack.coins}:{discounted_stars}:{pack.stars}:{promo_code or ''}"

        try:
            await callback.message.answer_invoice(
                title=f"Пополнение: {pack.title}",
                description=f"Начисление {pack.coins} {config.CURRENCY_SYMBOL} на аккаунт {user['username']} ({config.PROJECT_NAME})",
                payload=payload,
                currency="XTR",
                prices=[LabeledPrice(label=pack.title, amount=discounted_stars)],
                provider_token=""
            )
            await callback.answer()
        except Exception as e:
            logger.error(f"Error creating Stars invoice: {e}")
            await callback.answer(f"Ошибка формирования счёта: {e}", show_alert=True)

    else:  # CRYPTO (@CryptoBot)
        discounted_usd = max(0.10, round(pack.usd_price * (100 - discount_pct) / 100, 2)) if discount_pct > 0 else pack.usd_price
        await create_and_send_crypto_invoice(
            target=callback.message,
            telegram_id=callback.from_user.id,
            username=user["username"],
            pack_id=pack.id,
            coins=pack.coins,
            original_price_usd=pack.usd_price,
            discounted_price_usd=discounted_usd,
            promo=promo,
            is_edit=False
        )
        await callback.answer()


@donate_router.callback_query(F.data.startswith("custom_amount:"))
async def cb_custom_amount(callback: CallbackQuery, state: FSMContext):
    _, method, username = callback.data.split(":")
    await state.set_state(DonateFlow.waiting_for_custom_amount)
    await state.update_data(username=username, payment_method=method)

    rate_text = "1 ⭐️ Stars = 1 🍬" if method == "STARS" else f"100 🍬 = ${(100 * config.COIN_PRICE_USD):.2f} USD"
    text = (
        f"✍️ <b>Произвольная сумма для {username}</b>\n\n"
        f"Способ оплаты: <b>{'Telegram Stars ⭐️' if method == 'STARS' else 'Криптовалюта 💎'}</b>\n"
        f"Базовый курс: <b>{rate_text}</b>\n\n"
        f"Введите желаемое количество монет (от 10 до 50 000):"
    )
    await callback.message.edit_text(text, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")
    await callback.answer()


@donate_router.message(DonateFlow.waiting_for_custom_amount, F.text)
async def process_custom_amount(message: Message, state: FSMContext):
    data = await state.get_data()
    username = data.get("username")
    method = data.get("payment_method", "STARS")

    if not username:
        await state.clear()
        await message.answer("Сессия истекла. Начните заново:", reply_markup=main_menu_keyboard())
        return

    text_input = (message.text or "").strip()
    if not text_input.isdigit():
        await message.answer("⚠️ Введите только целое положительное число (например: 150):")
        return

    amount_coins = int(text_input)
    if amount_coins < 10 or amount_coins > 50000:
        await message.answer("⚠️ Сумма должна быть от 10 до 50 000 монет:")
        return

    promo_code = data.get("active_promo")
    promo = None
    if promo_code:
        valid, _, p = db.validate_promocode(promo_code)
        if valid:
            promo = p

    discount_pct = promo["discount_percent"] if promo else 0

    if method == "STARS":
        orig_price = float(amount_coins)
        final_price = max(1.0, round(orig_price * (100 - discount_pct) / 100)) if discount_pct > 0 else orig_price
        price_display = f"{int(final_price)} Telegram Stars"
        if discount_pct > 0:
            price_display += f" (скидка {discount_pct}%, было {int(orig_price)})"
    else:
        orig_price = amount_coins * config.COIN_PRICE_USD
        final_price = max(0.10, round(orig_price * (100 - discount_pct) / 100, 2)) if discount_pct > 0 else orig_price
        price_display = f"${final_price:.2f} USD"
        if discount_pct > 0:
            price_display += f" (скидка {discount_pct}%, было ${orig_price:.2f})"

    promo_line = f"🎟 Промокод: <code>{promo['code']}</code>\n" if promo else ""

    msg = (
        f"💳 <b>Подтверждение заказа</b>\n\n"
        f"👤 Игрок: <code>{username}</code>\n"
        f"➕ Начисление: <b>{amount_coins} {config.CURRENCY_SYMBOL}</b>\n"
        f"{promo_line}"
        f"💵 Стоимость: <b>{price_display}</b>\n\n"
        f"Нажмите кнопку ниже для перехода к оплате:"
    )
    await message.answer(
        msg,
        reply_markup=confirm_custom_keyboard(username, method, amount_coins, final_price, promo),
        parse_mode="HTML"
    )


@donate_router.callback_query(F.data.startswith("buy_custom_confirm:"))
async def cb_buy_custom_confirm(callback: CallbackQuery, state: FSMContext):
    _, method, username, coins_str = callback.data.split(":")
    coins = int(coins_str)

    user = db.get_user_by_username(username)
    if not user:
        await callback.answer("Игрок не найден!", show_alert=True)
        return

    data = await state.get_data()
    promo_code = data.get("active_promo")
    promo = None
    if promo_code:
        valid, _, p = db.validate_promocode(promo_code)
        if valid:
            promo = p

    discount_pct = promo["discount_percent"] if promo else 0

    if method == "STARS":
        orig_stars = coins
        discounted_stars = max(1, int(round(coins * (100 - discount_pct) / 100))) if discount_pct > 0 else coins
        payload = f"custom:{callback.from_user.id}:{user['username']}:{coins}:{discounted_stars}:{orig_stars}:{promo_code or ''}"

        try:
            await callback.message.answer_invoice(
                title=f"Пополнение: {coins} {config.CURRENCY_SYMBOL}",
                description=f"Начисление {coins} {config.CURRENCY_SYMBOL} на аккаунт {user['username']}",
                payload=payload,
                currency="XTR",
                prices=[LabeledPrice(label=f"{coins} {config.CURRENCY_SYMBOL}", amount=discounted_stars)],
                provider_token=""
            )
            await callback.answer()
        except Exception as e:
            logger.error(f"Error creating custom Stars invoice: {e}")
            await callback.answer(f"Ошибка счёта: {e}", show_alert=True)

    else:  # CRYPTO
        orig_usd = coins * config.COIN_PRICE_USD
        discounted_usd = max(0.10, round(orig_usd * (100 - discount_pct) / 100, 2)) if discount_pct > 0 else orig_usd
        await create_and_send_crypto_invoice(
            target=callback.message,
            telegram_id=callback.from_user.id,
            username=user["username"],
            pack_id=f"custom_{coins}",
            coins=coins,
            original_price_usd=orig_usd,
            discounted_price_usd=discounted_usd,
            promo=promo,
            is_edit=False
        )
        await callback.answer()


async def sync_star_transactions(bot):
    try:
        tx_data = await bot.get_star_transactions()
        if not tx_data or not tx_data.transactions:
            return 0
        credited = 0
        for tx in tx_data.transactions:
            if hasattr(tx, "source") and tx.source:
                payload = getattr(tx.source, "invoice_payload", "")
                if not payload:
                    continue
                parts = payload.split(":")
                promo_code = parts[6] if len(parts) >= 7 else None
                orig_stars = float(parts[5]) if len(parts) >= 7 else None
                
                if len(parts) >= 5:
                    _, tg_id_str, username, coins_str, stars_str = parts[:5]
                    try:
                        coins = int(coins_str)
                        stars = int(stars_str)
                        tg_id = int(tg_id_str)
                    except ValueError:
                        continue
                else:
                    continue

                payment_id = tx.id
                success, new_balance, msg = db.add_donation(
                    username=username,
                    telegram_id=tg_id,
                    amount=coins,
                    stars_amount=stars,
                    payment_id=payment_id,
                    payment_method="STARS",
                    fiat_amount=0.0,
                    currency="XTR",
                    promocode=promo_code,
                    original_price=orig_stars
                )
                if success:
                    credited += 1
                    logger.info(f"Auto-synced Star payment {payment_id} for {username} (+{coins} coins).")
                    try:
                        await bot.send_message(
                            chat_id=tg_id,
                            text=(
                                f"🎉 <b>Платёж успешно зачислен!</b>\n\n"
                                f"👤 Игрок: <code>{username}</code>\n"
                                f"➕ Зачислено: <b>+{coins} {config.CURRENCY_SYMBOL}</b>\n"
                                f"⭐️ Оплачено: <b>{stars} Stars</b>\n"
                                f"🆔 Чек: <code>{payment_id}</code>\n\n"
                                f"Монеты поступили на счёт и доступны в игре в <b>/donate</b>!"
                            ),
                            reply_markup=main_menu_keyboard(),
                            parse_mode="HTML"
                        )
                    except Exception as e:
                        logger.warning(f"Could not notify user {tg_id}: {e}")
        return credited
    except Exception as e:
        logger.error(f"Error syncing star transactions: {e}")
        return 0


@donate_router.message(Command("sync_stars"))
async def cmd_sync_stars(message: Message, bot):
    await message.answer("🔄 Проверяю историю платежей Telegram Stars...")
    count = await sync_star_transactions(bot)
    if count > 0:
        await message.answer(f"✅ Успешно синхронизировано и зачислено платежей: {count}")
    else:
        await message.answer("ℹ️ Все платежи Telegram Stars уже обработаны и начислены.")


@donate_router.message(Command("myid"))
async def cmd_myid(message: Message):
    uid = message.from_user.id
    is_adm = config.is_admin(uid)
    status_text = "👑 Администратор" if is_adm else "👤 Пользователь"
    await message.answer(
        f"🆔 Ваш Telegram ID: <code>{uid}</code>\n"
        f"Статус: <b>{status_text}</b>\n\n"
        f"<i>Чтобы назначить администратора, добавьте этот ID в .env бота: <code>ADMIN_IDS={uid}</code></i>",
        parse_mode="HTML"
    )


@donate_router.message(Command("refund"))
async def cmd_refund(message: Message, bot):
    if not config.is_admin(message.from_user.id):
        await message.answer("❌ Доступ запрещён. Команда доступна только администраторам проекта.")
        return

    parts = message.text.strip().split()
    if len(parts) < 2:
        await message.answer(
            "ℹ️ <b>Формат команды:</b> <code>/refund &lt;ID_чека&gt;</code>\n\n"
            "<i>Пример: /refund ch_1234567890ABCDEF</i>",
            parse_mode="HTML"
        )
        return

    charge_id = parts[1].strip()
    tx = db.get_transaction_by_payment_id(charge_id)
    if not tx:
        await message.answer(f"❌ Транзакция с чеком <code>{charge_id}</code> не найдена в базе данных.", parse_mode="HTML")
        return

    if tx.get("status") == "REFUNDED":
        await message.answer(f"⚠️ Платёж <code>{charge_id}</code> уже был возвращён ранее.", parse_mode="HTML")
        return

    tg_id = tx.get("telegram_id")
    stars = tx.get("stars_amount", 0)
    username = tx.get("username")

    try:
        if charge_id.startswith("CRYPTO_"):
            db.refund_donation(charge_id)
            await message.answer(f"✅ Крипто-транзакция {charge_id} отмечена как REFUNDED в базе.")
            return

        res = await bot.refund_star_payment(user_id=tg_id, telegram_payment_charge_id=charge_id)
        if res:
            db.refund_donation(charge_id)
            await message.answer(
                f"✅ <b>Возврат Stars успешно выполнен администратором!</b>\n\n"
                f"👤 Игрок: <code>{username}</code>\n"
                f"⭐️ Возвращено: <b>{stars} Stars</b>\n"
                f"🆔 Чек: <code>{charge_id}</code>\n\n"
                f"Звёзды возвращены на Telegram-аккаунт игрока, монеты списаны.",
                parse_mode="HTML"
            )
        else:
            await message.answer("❌ Telegram API отклонил запрос на возврат.")
    except Exception as e:
        logger.error(f"Admin refund error for {charge_id}: {e}")
        await message.answer(f"❌ Ошибка возврата: {e}")


@donate_router.message(Command("test_donate"))
async def cmd_test_donate(message: Message, state: FSMContext):
    if not config.TEST_MODE:
        await message.answer("Тестовый режим отключен.")
        return

    await state.set_state(DonateFlow.waiting_for_test_username)
    text = (
        "🧪 <b>Тестовое пополнение (+50 🍬)</b>\n\n"
        "Отправьте в чат <b>никнейм игрока</b>, которому начислить тестовые монеты:\n\n"
        "<i>Например: Steve</i>"
    )
    await message.answer(text, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")


@donate_router.message(DonateFlow.waiting_for_test_username, F.text)
async def process_test_username(message: Message, state: FSMContext):
    if not config.TEST_MODE:
        await state.clear()
        await message.answer("Тестовый режим отключен.")
        return

    raw_username = message.text.strip()
    user = db.get_user_by_username(raw_username)

    if not user:
        await message.answer(
            f"❌ Игрок <code>{raw_username}</code> не найден в базе проекта.\n"
            f"Проверьте ник и попробуйте снова:",
            reply_markup=back_to_menu_keyboard(),
            parse_mode="HTML"
        )
        return

    await state.clear()
    test_payment_id = f"TEST_{uuid.uuid4().hex[:12].upper()}"
    test_amount = 50

    success, new_balance, msg = db.add_donation(
        username=user["username"],
        telegram_id=message.from_user.id,
        amount=test_amount,
        stars_amount=0,
        payment_id=test_payment_id,
        payment_method="TEST"
    )

    if success:
        text = (
            f"🧪 <b>ТЕСТОВЫЙ ПЛАТЕЖ ВЫПОЛНЕН!</b>\n\n"
            f"👤 Игрок: <code>{user['username']}</code>\n"
            f"➕ Зачислено: <b>+{test_amount} {config.CURRENCY_SYMBOL}</b>\n"
            f"🆔 Чек: <code>{test_payment_id}</code>\n\n"
            f"<i>Монеты сразу доступны в игре через /donate и /balance.</i>"
        )
        await message.answer(text, reply_markup=main_menu_keyboard(), parse_mode="HTML")
    else:
        await message.answer(f"❌ Ошибка начисления: {msg}", reply_markup=back_to_menu_keyboard())
