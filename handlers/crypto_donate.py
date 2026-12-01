import logging
from aiogram import F, Router
from aiogram.types import CallbackQuery

from config import config
from crypto_pay import CryptoPayClient
from database import db
from keyboards import back_to_menu_keyboard, crypto_invoice_keyboard, main_menu_keyboard

logger = logging.getLogger(__name__)
crypto_router = Router()

crypto_client = CryptoPayClient(
    token=config.CRYPTO_BOT_TOKEN,
    testnet=(config.CRYPTO_BOT_NET == "testnet"),
    test_mode=config.TEST_MODE,
)


async def create_and_send_crypto_invoice(
    target,
    telegram_id: int,
    username: str,
    pack_id: str,
    coins: int,
    original_price_usd: float,
    discounted_price_usd: float,
    promo: dict | None = None,
    is_edit: bool = False,
):
    promo_code = promo["code"] if promo else ""
    discount_pct = promo["discount_percent"] if promo else 0

    desc = f"Пополнение {coins} {config.CURRENCY_SYMBOL} для игрока {username} ({config.PROJECT_NAME})"
    payload = f"crypto:{pack_id}:{telegram_id}:{username}:{coins}:{discounted_price_usd:.2f}:{promo_code}"

    try:
        invoice = await crypto_client.create_invoice(
            amount=discounted_price_usd,
            currency_type="fiat",
            fiat="USD",
            description=desc,
            hidden_message=f"Спасибо за поддержку {config.PROJECT_NAME}! Монеты зачислены на ваш баланс.",
            payload=payload,
            paid_btn_name="openBot" if config.bot_url else None,
            paid_btn_url=config.bot_url,
            expires_in=3600,
        )

        invoice_id = invoice["invoice_id"]
        pay_url = invoice.get("bot_invoice_url") or invoice.get("pay_url")

        db.save_crypto_invoice(
            invoice_id=invoice_id,
            hash_val=invoice.get("hash", str(invoice_id)),
            username=username,
            telegram_id=telegram_id,
            coins_amount=coins,
            price_fiat=discounted_price_usd,
            currency="USD",
            pay_url=pay_url,
            promocode=promo_code if promo_code else None,
        )

        promo_info = f"\n🎟 <b>Промокод:</b> <code>{promo_code}</code> (-{discount_pct}%)\n" if promo_code else ""

        text = (
            f"💎 <b>Счёт на оплату в криптовалюте (@CryptoBot)</b>\n\n"
            f"👤 Игрок: <code>{username}</code>\n"
            f"➕ Начисление: <b>+{coins} {config.CURRENCY_SYMBOL}</b>\n"
            f"{promo_info}"
            f"💵 К оплате: <b>${discounted_price_usd:.2f} USD</b>\n"
            f"🆔 Счёт: <code>#{invoice_id}</code>\n\n"
            f"<i>Вы можете оплатить в любой удобной валюте: <b>USDT, TON, BTC, NOT, TRX</b> "
            f"прямо в Telegram со своего кошелька или с любой криптобиржи!</i>\n\n"
            f"👉 Нажмите кнопку <b>«Оплатить в @CryptoBot»</b> ниже:"
        )

        kb = crypto_invoice_keyboard(pay_url=pay_url, invoice_id=invoice_id)
        if is_edit:
            await target.edit_text(text, reply_markup=kb, parse_mode="HTML")
        else:
            await target.answer(text, reply_markup=kb, parse_mode="HTML")

    except Exception as e:
        logger.error("Error creating crypto invoice: %s", e)
        err_msg = f"❌ Не удалось сформировать счёт CryptoBot: {e}\nПопробуйте позже или выберите оплату через Stars ⭐️."
        if is_edit:
            await target.edit_text(err_msg, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")
        else:
            await target.answer(err_msg, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")


@crypto_router.callback_query(F.data.startswith("check_crypto:"))
async def cb_check_crypto_payment(callback: CallbackQuery, bot):
    invoice_id = int(callback.data.split(":")[1])
    inv = db.get_crypto_invoice(invoice_id)

    if not inv:
        await callback.answer("Счёт не найден в базе данных!", show_alert=True)
        return

    if inv["status"] == "paid":
        await callback.answer("Этот счёт уже был успешно оплачен и зачислен!", show_alert=True)
        return

    is_paid, _ = await crypto_client.check_invoice_paid(invoice_id)
    if not is_paid:
        await callback.answer(
            "⏳ Оплата пока не зафиксирована.\n"
            "Если вы уже перевели средства в @CryptoBot, подождите 10-20 секунд и нажмите кнопку снова.",
            show_alert=True,
        )
        return

    success, msg = await process_paid_crypto_invoice(bot, invoice_id)
    if success:
        await callback.answer("🎉 Оплата подтверждена!")
    else:
        await callback.answer(f"⚠️ {msg}", show_alert=True)


async def process_paid_crypto_invoice(bot, invoice_id: int) -> tuple[bool, str]:
    inv = db.get_crypto_invoice(invoice_id)
    if not inv or inv["status"] == "paid":
        return False, "Счёт уже обработан."

    username = inv["username"]
    telegram_id = inv["telegram_id"]
    coins = inv["coins_amount"]
    price_fiat = float(inv["price_fiat"])
    promocode = inv["promocode"]
    payment_id = f"CRYPTO_{invoice_id}"

    success, _, msg = db.add_donation(
        username=username,
        telegram_id=telegram_id,
        amount=coins,
        stars_amount=0,
        payment_id=payment_id,
        payment_method="CRYPTO",
        fiat_amount=price_fiat,
        currency="USD",
        promocode=promocode,
    )

    if success:
        db.mark_crypto_invoice_paid(invoice_id)

        promo_info = f"🎟 Промокод: <code>{promocode}</code>\n" if promocode else ""
        text = (
            f"🎉 <b>Оплата криптовалютой успешно подтверждена!</b>\n\n"
            f"👤 Игрок: <code>{username}</code>\n"
            f"➕ Зачислено: <b>+{coins} {config.CURRENCY_SYMBOL}</b>\n"
            f"💎 Оплачено: <b>${price_fiat:.2f} USD</b> (@CryptoBot)\n"
            f"{promo_info}"
            f"🆔 Номер чека: <code>{payment_id}</code>\n\n"
            f"Монеты уже на вашем счёте и доступны в игре по команде <b>/donate</b>!"
        )
        try:
            await bot.send_message(
                chat_id=telegram_id,
                text=text,
                reply_markup=main_menu_keyboard(),
                parse_mode="HTML",
            )
        except Exception as e:
            logger.warning("Could not send confirmation to user %s: %s", telegram_id, e)

        return True, "Оплата успешно зачислена!"

    logger.error("Failed to credit crypto donation %s: %s", invoice_id, msg)
    return False, msg


@crypto_router.callback_query(F.data.startswith("cancel_crypto:"))
async def cb_cancel_crypto_invoice(callback: CallbackQuery):
    invoice_id = int(callback.data.split(":")[1])
    db.mark_crypto_invoice_expired(invoice_id)

    await callback.message.edit_text(
        f"❌ Счёт #{invoice_id} отменён.\nВы можете выбрать другой пакет или способ оплаты.",
        reply_markup=main_menu_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer("Счёт отменён")
