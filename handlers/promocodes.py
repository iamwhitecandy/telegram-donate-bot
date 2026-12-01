import logging
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from database import db
from keyboards import back_to_menu_keyboard

logger = logging.getLogger(__name__)
promocodes_router = Router()


class PromoCodeFlow(StatesGroup):
    waiting_for_promo_code = State()


@promocodes_router.callback_query(F.data == "open_promo_input")
async def cb_open_promo_input(callback: CallbackQuery, state: FSMContext):
    await state.set_state(PromoCodeFlow.waiting_for_promo_code)
    text = (
        "🎟 <b>Активация промокода</b>\n\n"
        "Если у вас есть промокод от ютубера или стримера, введите его ниже:\n\n"
        "<i>Например: YOUTUBE10</i>\n\n"
        "Промокод даёт мгновенную <b>скидку на покупку монет</b>, а часть средств "
        "пойдёт на поддержку вашего любимого блогера!"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Сбросить текущий промокод", callback_data="clear_promo_code")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu")],
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@promocodes_router.message(Command("promo"))
async def cmd_promo(message: Message, state: FSMContext):
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) > 1:
        code = parts[1].strip()
        await process_promo_validation(message, state, code, is_edit=False)
        return

    await state.set_state(PromoCodeFlow.waiting_for_promo_code)
    text = (
        "🎟 <b>Активация промокода</b>\n\n"
        "Отправьте ваш промокод в чат сообщением:\n\n"
        "<i>Например: YOUTUBE10</i>"
    )
    await message.answer(text, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")


@promocodes_router.message(PromoCodeFlow.waiting_for_promo_code, F.text)
async def process_promo_text(message: Message, state: FSMContext):
    code = message.text.strip()
    await process_promo_validation(message, state, code, is_edit=False)


async def process_promo_validation(target, state: FSMContext, code: str, is_edit: bool = False):
    is_valid, msg, promo = db.validate_promocode(code)

    if not is_valid:
        error_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Попробовать другой", callback_data="open_promo_input")],
            [InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_menu")],
        ])
        text = f"❌ {msg}"
        if is_edit:
            await target.edit_text(text, reply_markup=error_kb, parse_mode="HTML")
        else:
            await target.answer(text, reply_markup=error_kb, parse_mode="HTML")
        return

    await state.update_data(active_promo=promo["code"])
    exp_str = promo["expires_at"].strftime("%d.%m.%Y") if promo["expires_at"] else "Бессрочно"

    success_text = (
        f"🎉 <b>Промокод «{promo['code']}» успешно применён!</b>\n\n"
        f"🔥 <b>Скидка:</b> <b>{promo['discount_percent']}%</b> на любое пополнение\n"
        f"🎥 <b>Партнёр:</b> {promo['youtuber_name']}\n"
        f"⏳ <b>Действует до:</b> {exp_str}\n\n"
        f"Скидка будет автоматически применена при выборе любого пакета монет!"
    )

    success_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🍬 Перейти к пополнению баланса", callback_data="start_donate")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_menu")],
    ])

    if is_edit:
        await target.edit_text(success_text, reply_markup=success_kb, parse_mode="HTML")
    else:
        await target.answer(success_text, reply_markup=success_kb, parse_mode="HTML")


@promocodes_router.callback_query(F.data == "clear_promo_code")
async def cb_clear_promo_code(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if "active_promo" in data:
        del data["active_promo"]
        await state.set_data(data)

    await callback.message.edit_text(
        "ℹ️ Промокод сброшен. Пополнение будет производиться по стандартной стоимости.",
        reply_markup=back_to_menu_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer("Промокод сброшен")
