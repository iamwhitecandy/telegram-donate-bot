from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import config
from keyboards import main_menu_keyboard

common_router = Router()


def _bot_mention() -> str:
    if config.BOT_USERNAME and not config.BOT_USERNAME.startswith("YOUR_"):
        return f" (@{config.BOT_USERNAME})"
    return ""


@common_router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    data = await state.get_data()
    active_promo = data.get("active_promo")

    is_adm = config.is_admin(message.from_user.id)
    promo_badge = f"\n🎟 <b>Активен промокод:</b> <code>{active_promo}</code>\n" if active_promo else ""

    text = (
        f"👋 Приветствуем в боте доната <b>{config.PROJECT_NAME}</b>{_bot_mention()}!\n\n"
        f"Здесь вы можете быстро пополнить баланс игрового счёта:\n"
        f"• <b>⭐️ Telegram Stars</b> — оплата в 1 клик с баланса Telegram\n"
        f"• <b>💎 Криптовалюта (@CryptoBot)</b> — USDT, TON, BTC, TRX, NOT с кошелька или биржи\n"
        f"{promo_badge}\n"
        f"1️⃣ Нажмите <b>«Пополнить баланс»</b>\n"
        f"2️⃣ Введите ник игрока\n"
        f"3️⃣ Выберите сумму и оплатите\n\n"
        f"<i>Монеты зачисляются на аккаунт моментально!</i>"
    )
    kb = main_menu_keyboard(is_admin=is_adm, active_promo=active_promo)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@common_router.callback_query(F.data == "back_to_menu")
async def cb_back_to_menu(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    active_promo = data.get("active_promo")
    is_adm = config.is_admin(callback.from_user.id)

    await state.clear()
    if active_promo:
        await state.update_data(active_promo=active_promo)

    promo_badge = f"\n🎟 <b>Активен промокод:</b> <code>{active_promo}</code>\n" if active_promo else ""

    text = (
        f"🎮 <b>Главное меню {config.PROJECT_NAME}</b>{_bot_mention()}\n"
        f"{promo_badge}\n"
        f"Выберите действие:"
    )
    kb = main_menu_keyboard(is_admin=is_adm, active_promo=active_promo)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()
