import logging
from datetime import datetime
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import config
from database import db
from keyboards import (
    admin_main_keyboard,
    admin_promos_list_keyboard,
    admin_single_promo_keyboard,
    admin_extend_presets_keyboard,
    admin_payouts_summary_keyboard,
    back_to_menu_keyboard
)

logger = logging.getLogger(__name__)
admin_router = Router()

class AdminPromoCreation(StatesGroup):
    waiting_for_code = State()
    waiting_for_youtuber = State()
    waiting_for_discount = State()
    waiting_for_commission = State()
    waiting_for_duration = State()
    waiting_for_max_uses = State()


class AdminPayoutCreation(StatesGroup):
    waiting_for_amount = State()
    waiting_for_currency = State()
    waiting_for_details = State()
    waiting_for_note = State()


def is_admin(user_id: int) -> bool:
    return config.is_admin(user_id)


@admin_router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Доступ запрещён. Вы не являетесь администратором.")
        return

    await state.clear()
    await show_admin_dashboard(message, is_edit=False)


@admin_router.callback_query(F.data == "admin_menu")
async def cb_admin_menu(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён!", show_alert=True)
        return

    await state.clear()
    await show_admin_dashboard(callback.message, is_edit=True)
    await callback.answer()


async def show_admin_dashboard(target, is_edit: bool = False):
    stats = db.get_admin_financial_stats()
    text = (
        f"👑 <b>Панель управления проектом {config.PROJECT_NAME}</b>\n\n"
        f"📊 <b>Быстрая сводка:</b>\n"
        f"• Всего платежей: <b>{stats.get('total_transactions', 0)} шт.</b>\n"
        f"• Начислено монет: <b>{stats.get('total_coins_credited', 0)} {config.CURRENCY_SYMBOL}</b>\n"
        f"• Выручка Stars: <b>{stats.get('total_stars', 0)} ⭐️</b>\n"
        f"• Выручка Crypto: <b>${stats.get('total_crypto_usd', 0.0):.2f} USD</b>\n"
        f"• Активаций промокодов: <b>{stats.get('promo_usages_count', 0)} шт.</b>\n"
        f"• Задолженность ютуберам: <b>${stats.get('pending_payouts', 0.0):.2f}</b>\n\n"
        f"Выберите раздел для управления:"
    )
    kb = admin_main_keyboard()
    if is_edit:
        await target.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")


@admin_router.callback_query(F.data == "adm_promo_create")
async def cb_start_create_promo(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return

    await state.set_state(AdminPromoCreation.waiting_for_code)
    text = (
        "➕ <b>Создание нового промокода (Шаг 1/6)</b>\n\n"
        "Введите кодовое слово промокода (латиница и цифры):\n\n"
        "<i>Например: MRBEAST, CANDY15, YOUTUBE</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Отмена", callback_data="admin_menu")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.message(AdminPromoCreation.waiting_for_code, F.text)
async def process_create_code(message: Message, state: FSMContext):
    code = message.text.strip().upper()
    if len(code) < 3 or len(code) > 32:
        await message.answer("⚠️ Длина промокода должна быть от 3 до 32 символов. Попробуйте снова:")
        return

    existing = db.get_promocode_by_code(code)
    if existing:
        await message.answer(f"⚠️ Промокод <code>{code}</code> уже существует в базе! Придумайте другой:")
        return

    await state.update_data(code=code)
    await state.set_state(AdminPromoCreation.waiting_for_youtuber)
    await message.answer(
        f"✅ Промокод: <b>{code}</b>\n\n"
        f"<b>(Шаг 2/6)</b> Укажите имя ютубера или ссылку на канал:\n\n"
        f"<i>Например: @mister_streamer или AlexGamer</i>",
        parse_mode="HTML"
    )


@admin_router.message(AdminPromoCreation.waiting_for_youtuber, F.text)
async def process_create_youtuber(message: Message, state: FSMContext):
    name = message.text.strip()
    if not name:
        await message.answer("⚠️ Укажите имя ютубера:")
        return

    await state.update_data(youtuber_name=name)
    await state.set_state(AdminPromoCreation.waiting_for_discount)
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="5%", callback_data="preset_discount:5"),
            InlineKeyboardButton(text="10%", callback_data="preset_discount:10"),
            InlineKeyboardButton(text="15%", callback_data="preset_discount:15"),
            InlineKeyboardButton(text="20%", callback_data="preset_discount:20")
        ]
    ])
    await message.answer(
        f"✅ Ютубер: <b>{name}</b>\n\n"
        f"<b>(Шаг 3/6)</b> Укажите <b>скидку для игрока</b> в процентах (от 1 до 90%):\n\n"
        f"<i>Выберите кнопку или введите число вручную:</i>",
        reply_markup=kb,
        parse_mode="HTML"
    )


@admin_router.callback_query(F.data.startswith("preset_discount:"))
async def cb_preset_discount(callback: CallbackQuery, state: FSMContext):
    discount = int(callback.data.split(":")[1])
    await apply_discount_and_ask_commission(callback.message, state, discount, is_edit=True)
    await callback.answer()


@admin_router.message(AdminPromoCreation.waiting_for_discount, F.text)
async def process_create_discount(message: Message, state: FSMContext):
    val = message.text.strip()
    if not val.isdigit() or int(val) <= 0 or int(val) > 90:
        await message.answer("⚠️ Введите число от 1 до 90 (процент скидки игроку):")
        return

    await apply_discount_and_ask_commission(message, state, int(val), is_edit=False)


async def apply_discount_and_ask_commission(target, state: FSMContext, discount: int, is_edit: bool = False):
    await state.update_data(discount_percent=discount)
    await state.set_state(AdminPromoCreation.waiting_for_commission)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="10%", callback_data="preset_commission:10"),
            InlineKeyboardButton(text="15%", callback_data="preset_commission:15"),
            InlineKeyboardButton(text="20%", callback_data="preset_commission:20"),
            InlineKeyboardButton(text="25%", callback_data="preset_commission:25")
        ]
    ])
    text = (
        f"✅ Скидка игроку: <b>{discount}%</b>\n\n"
        f"<b>(Шаг 4/6)</b> Укажите <b>комиссию ютубера</b> в процентах от суммы пополнения (от 0 до 90%):\n\n"
        f"<i>Например: при 15% с пополнения на $10 ютубер получит $1.50</i>"
    )
    if is_edit:
        await target.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")


@admin_router.callback_query(F.data.startswith("preset_commission:"))
async def cb_preset_commission(callback: CallbackQuery, state: FSMContext):
    commission = int(callback.data.split(":")[1])
    await apply_commission_and_ask_duration(callback.message, state, commission, is_edit=True)
    await callback.answer()


@admin_router.message(AdminPromoCreation.waiting_for_commission, F.text)
async def process_create_commission(message: Message, state: FSMContext):
    val = message.text.strip()
    if not val.isdigit() or int(val) < 0 or int(val) > 90:
        await message.answer("⚠️ Введите число от 0 до 90 (процент комиссии ютубера):")
        return

    await apply_commission_and_ask_duration(message, state, int(val), is_edit=False)


async def apply_commission_and_ask_duration(target, state: FSMContext, commission: int, is_edit: bool = False):
    await state.update_data(commission_percent=commission)
    await state.set_state(AdminPromoCreation.waiting_for_duration)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="7 дней", callback_data="preset_days:7"),
            InlineKeyboardButton(text="14 дней", callback_data="preset_days:14"),
            InlineKeyboardButton(text="30 дней", callback_data="preset_days:30")
        ],
        [
            InlineKeyboardButton(text="90 дней", callback_data="preset_days:90"),
            InlineKeyboardButton(text="365 дней (Год)", callback_data="preset_days:365")
        ]
    ])
    text = (
        f"✅ Комиссия ютубера: <b>{commission}%</b>\n\n"
        f"<b>(Шаг 5/6)</b> Выберите <b>срок действия промокода</b>:\n\n"
        f"<i>Выберите кнопку или введите количество дней числом:</i>"
    )
    if is_edit:
        await target.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")


@admin_router.callback_query(F.data.startswith("preset_days:"))
async def cb_preset_days(callback: CallbackQuery, state: FSMContext):
    days = int(callback.data.split(":")[1])
    await apply_days_and_ask_limit(callback.message, state, days, is_edit=True)
    await callback.answer()


@admin_router.message(AdminPromoCreation.waiting_for_duration, F.text)
async def process_create_days(message: Message, state: FSMContext):
    val = message.text.strip()
    if not val.isdigit() or int(val) <= 0:
        await message.answer("⚠️ Введите число дней (например: 30):")
        return

    await apply_days_and_ask_limit(message, state, int(val), is_edit=False)


async def apply_days_and_ask_limit(target, state: FSMContext, days: int, is_edit: bool = False):
    await state.update_data(expires_days=days)
    await state.set_state(AdminPromoCreation.waiting_for_max_uses)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Без лимита (0)", callback_data="preset_limit:0"),
            InlineKeyboardButton(text="50 шт.", callback_data="preset_limit:50"),
            InlineKeyboardButton(text="100 шт.", callback_data="preset_limit:100")
        ]
    ])
    text = (
        f"✅ Срок действия: <b>{days} дн.</b>\n\n"
        f"<b>(Шаг 6/6)</b> Укажите <b>лимит использований</b>:\n"
        f"<i>0 — без ограничений (сколько угодно игроков могут использовать)</i>"
    )
    if is_edit:
        await target.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")


@admin_router.callback_query(F.data.startswith("preset_limit:"))
async def cb_preset_limit(callback: CallbackQuery, state: FSMContext):
    limit = int(callback.data.split(":")[1])
    await finalize_promocode_creation(callback.message, state, limit, callback.from_user.id, is_edit=True)
    await callback.answer()


@admin_router.message(AdminPromoCreation.waiting_for_max_uses, F.text)
async def process_create_limit(message: Message, state: FSMContext):
    val = message.text.strip()
    if not val.isdigit() or int(val) < 0:
        await message.answer("⚠️ Введите целое число (0 для отсутствия лимита):")
        return

    await finalize_promocode_creation(message, state, int(val), message.from_user.id, is_edit=False)


async def finalize_promocode_creation(target, state: FSMContext, max_uses: int, admin_id: int, is_edit: bool = False):
    data = await state.get_data()
    await state.clear()

    code = data["code"]
    youtuber = data["youtuber_name"]
    discount = data["discount_percent"]
    commission = data["commission_percent"]
    days = data["expires_days"]

    ok, msg, promo = db.create_promocode(
        code=code,
        youtuber_name=youtuber,
        discount_percent=discount,
        commission_percent=commission,
        expires_days=days,
        max_uses=max_uses,
        created_by=admin_id
    )

    if not ok:
        await target.answer(f"❌ Ошибка создания промокода: {msg}", reply_markup=admin_main_keyboard())
        return

    exp_str = promo["expires_at"].strftime("%d.%m.%Y %H:%M")
    limit_str = "Без ограничений" if max_uses == 0 else f"{max_uses} активаций"

    text = (
        f"🎉 <b>Промокод успешно создан и активен!</b>\n\n"
        f"🎟 Код: <code>{code}</code>\n"
        f"🎥 Ютубер: <b>{youtuber}</b>\n"
        f"🔥 Скидка игрокам: <b>{discount}%</b>\n"
        f"💰 Комиссия ютубера: <b>{commission}%</b>\n"
        f"⏳ Срок действия: <b>{days} дн. (до {exp_str})</b>\n"
        f"🎯 Лимит: <b>{limit_str}</b>\n\n"
        f"<i>Ютубер может публиковать промокод в видео и описаниях. Все активации будут автоматически фиксироваться!</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 К списку промокодов", callback_data="adm_promos_list")],
        [InlineKeyboardButton(text="👑 В админ-панель", callback_data="admin_menu")]
    ])
    if is_edit:
        await target.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")


@admin_router.callback_query(F.data == "adm_promos_list")
async def cb_promos_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    promos = db.get_all_promocodes()
    if not promos:
        text = "📋 <b>Список промокодов пуст.</b>\n\nСоздайте первый промокод для сотрудничества с ютубером!"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Создать промокод", callback_data="adm_promo_create")],
            [InlineKeyboardButton(text="🔙 В админ-панель", callback_data="admin_menu")]
        ])
    else:
        text = (
            f"📋 <b>Управление промокодами ({len(promos)} шт.)</b>\n\n"
            f"🟢 — Активен | ⏸ — Приостановлен | 🔴 — Срок истёк\n\n"
            f"<i>Нажмите на промокод для подробной информации и управления:</i>"
        )
        kb = admin_promos_list_keyboard(promos)

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm_promo_view:"))
async def cb_view_single_promo(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    promo_id = int(callback.data.split(":")[1])
    promo = db.get_promocode_by_id(promo_id)
    if not promo:
        await callback.answer("Промокод не найден!", show_alert=True)
        return

    now = datetime.now()
    is_exp = promo["expires_at"] and promo["expires_at"] < now
    status_str = "🟢 Активен" if promo["is_active"] and not is_exp else ("🔴 Истёк" if is_exp else "⏸ Приостановлен")

    usages = db.get_recent_promocode_usages(code=promo["code"])
    total_rev = sum(float(u["final_price"]) for u in usages if u["payout_status"] != "REFUNDED")
    total_rew = sum(float(u["reward_amount"]) for u in usages if u["payout_status"] != "REFUNDED")

    exp_str = promo["expires_at"].strftime("%d.%m.%Y %H:%M") if promo["expires_at"] else "Бессрочно"
    limit_str = "Без лимита" if promo["max_uses"] == 0 else f"{promo['current_uses']} / {promo['max_uses']}"

    text = (
        f"🎟 <b>Промокод: <code>{promo['code']}</code></b>\n\n"
        f"• Статус: <b>{status_str}</b>\n"
        f"• Партнёр / Ютубер: <b>{promo['youtuber_name']}</b>\n"
        f"• Скидка для игроков: <b>{promo['discount_percent']}%</b>\n"
        f"• Комиссия ютубера: <b>{promo['commission_percent']}%</b>\n"
        f"• Использований: <b>{limit_str}</b>\n"
        f"• Срок действия: <b>до {exp_str}</b>\n\n"
        f"📊 <b>Финансы по промокоду:</b>\n"
        f"• Оборот от игроков: <b>${total_rev:.2f}</b>\n"
        f"• Заработок ютубера: <b>${total_rew:.2f}</b>"
    )

    kb = admin_single_promo_keyboard(promo)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm_promo_toggle:"))
async def cb_toggle_promo(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    promo_id = int(callback.data.split(":")[1])
    promo = db.get_promocode_by_id(promo_id)
    if not promo:
        return

    new_status = not promo["is_active"]
    db.toggle_promocode_active(promo_id, new_status)
    await callback.answer(f"Статус изменён: {'Включен' if new_status else 'Приостановлен'}")
    promo["is_active"] = new_status
    await cb_view_single_promo(callback)


@admin_router.callback_query(F.data.startswith("adm_promo_extend:"))
async def cb_extend_promo_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    promo_id = int(callback.data.split(":")[1])
    promo = db.get_promocode_by_id(promo_id)
    if not promo:
        return

    text = (
        f"⏳ <b>Продление срока действия промокода {promo['code']}</b>\n\n"
        f"Текущая дата окончания: <b>{promo['expires_at'].strftime('%d.%m.%Y')}</b>\n\n"
        f"Выберите, на сколько дней продлить:"
    )
    kb = admin_extend_presets_keyboard(promo_id)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm_do_extend:"))
async def cb_do_extend_promo(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    _, promo_id_str, days_str = callback.data.split(":")
    promo_id = int(promo_id_str)
    days = int(days_str)

    db.extend_promocode(promo_id, days)
    await callback.answer(f"Промокод продлён на +{days} дней!", show_alert=True)
    await cb_view_single_promo(callback)


@admin_router.callback_query(F.data.startswith("adm_promo_usages:"))
async def cb_view_promo_usages(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    promo_id = int(callback.data.split(":")[1])
    promo = db.get_promocode_by_id(promo_id)
    if not promo:
        return

    usages = db.get_recent_promocode_usages(code=promo["code"], limit=15)
    if not usages:
        text = f"👥 По промокоду <b>{promo['code']}</b> пока нет активаций."
    else:
        text = f"👥 <b>Последние активации {promo['code']} ({len(usages)} шт.):</b>\n\n"
        for u in usages:
            date_str = u["created_at"].strftime("%d.%m %H:%M")
            status = "✅ Выплачено" if u["payout_status"] == "PAID" else "⏳ К выплате"
            text += (
                f"• <b>{u['username']}</b>: {u['final_price']} {u['currency']} "
                f"→ ютуберу: <b>+{u['reward_amount']} {u['currency']}</b> ({status}, {date_str})\n"
            )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад к промокоду", callback_data=f"adm_promo_view:{promo_id}")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm_promo_del:"))
async def cb_del_promo_confirm(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    promo_id = int(callback.data.split(":")[1])
    promo = db.get_promocode_by_id(promo_id)
    if not promo:
        return

    text = (
        f"⚠️ <b>Вы уверены, что хотите удалить промокод {promo['code']}?</b>\n\n"
        f"Игроки больше не смогут его использовать."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Да, удалить", callback_data=f"adm_do_del:{promo_id}")],
        [InlineKeyboardButton(text="🔙 Отмена", callback_data=f"adm_promo_view:{promo_id}")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm_do_del:"))
async def cb_do_del_promo(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    promo_id = int(callback.data.split(":")[1])
    db.delete_promocode(promo_id)
    await callback.answer("Промокод удалён!", show_alert=True)
    await cb_promos_list(callback)


@admin_router.callback_query(F.data == "adm_payouts_summary")
async def cb_payouts_summary(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    youtubers = db.get_youtuber_summary()
    if not youtubers:
        text = "💰 <b>Пока нет данных по ютуберам.</b>\n\nСоздайте промокоды для ютуберов, чтобы отслеживать начисления!"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Создать промокод", callback_data="adm_promo_create")],
            [InlineKeyboardButton(text="🔙 В админ-панель", callback_data="admin_menu")]
        ])
    else:
        text = "💰 <b>Балансы и выплаты ютуберам:</b>\n\n"
        for y in youtubers:
            text += (
                f"🎥 <b>{y['youtuber_name']}</b>:\n"
                f"  • Заказов: {y['total_orders']} шт. (Оборот: ${float(y['total_turnover']):.2f})\n"
                f"  • Всего начислено: <b>${float(y['total_earned']):.2f}</b>\n"
                f"  • Уже выплачено: ${float(y['total_paid']):.2f}\n"
                f"  • <b>Остаток к выплате: ${float(y['pending_payout']):.2f}</b>\n\n"
            )
        text += "<i>Нажмите на ютубера ниже, чтобы зафиксировать выплату:</i>"
        kb = admin_payouts_summary_keyboard(youtubers)

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm_payout_prep:"))
async def cb_payout_prep(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return

    youtuber_name = callback.data.split(":", 1)[1]
    youtubers = db.get_youtuber_summary()
    target_y = next((y for y in youtubers if y["youtuber_name"] == youtuber_name), None)
    
    pending = float(target_y["pending_payout"]) if target_y else 0.0
    await state.update_data(youtuber_name=youtuber_name, pending_amount=pending)
    await state.set_state(AdminPayoutCreation.waiting_for_amount)

    text = (
        f"💸 <b>Оформление выплаты ютуберу {youtuber_name}</b>\n\n"
        f"Текущий остаток к выплате: <b>${pending:.2f}</b>\n\n"
        f"Введите сумму выплаты (число, например: <code>{pending:.2f}</code> или любую часть):"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Выплатить всю сумму (${pending:.2f})", callback_data=f"adm_pay_full:{pending:.2f}")],
        [InlineKeyboardButton(text="🔙 Отмена", callback_data="adm_payouts_summary")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm_pay_full:"))
async def cb_pay_full(callback: CallbackQuery, state: FSMContext):
    amount_str = callback.data.split(":")[1]
    await apply_payout_amount_and_ask_details(callback.message, state, float(amount_str), is_edit=True)
    await callback.answer()


@admin_router.message(AdminPayoutCreation.waiting_for_amount, F.text)
async def process_payout_amount(message: Message, state: FSMContext):
    val = message.text.strip().replace(",", ".")
    try:
        amount = float(val)
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Введите корректное положительное число (например: 15.50):")
        return

    await apply_payout_amount_and_ask_details(message, state, amount, is_edit=False)


async def apply_payout_amount_and_ask_details(target, state: FSMContext, amount: float, is_edit: bool = False):
    await state.update_data(payout_amount=amount)
    await state.set_state(AdminPayoutCreation.waiting_for_details)

    text = (
        f"✅ Сумма выплаты: <b>${amount:.2f}</b>\n\n"
        f"Укажите реквизиты / кошелек получателя и примечание:\n\n"
        f"<i>Например: USDT TRC-20: TXYZ... или СБП Тинькофф +7999...</i>"
    )
    if is_edit:
        await target.edit_text(text, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")


@admin_router.message(AdminPayoutCreation.waiting_for_details, F.text)
async def process_payout_details(message: Message, state: FSMContext):
    details = message.text.strip()
    data = await state.get_data()
    await state.clear()

    youtuber = data["youtuber_name"]
    amount = data["payout_amount"]

    ok, msg = db.record_youtuber_payout(
        youtuber_name=youtuber,
        amount=amount,
        currency="USD",
        payment_details=details,
        admin_id=message.from_user.id,
        note=f"Ручная выплата через панель управления"
    )

    if ok:
        await message.answer(
            f"✅ <b>{msg}</b>\n\n"
            f"Реквизиты: <code>{details}</code>\n"
            f"Статусы соответствующих заказов переведены в <b>«Выплачено»</b>.",
            reply_markup=admin_main_keyboard(),
            parse_mode="HTML"
        )
    else:
        await message.answer(f"❌ {msg}", reply_markup=admin_main_keyboard())


@admin_router.callback_query(F.data == "adm_payout_history")
async def cb_payout_history(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    payouts = db.get_youtuber_payouts()
    if not payouts:
        text = "📜 <b>История выплат пока пуста.</b>"
    else:
        text = f"📜 <b>История выплат ютуберам ({len(payouts)} шт.):</b>\n\n"
        for p in payouts[:15]:
            date_str = p["created_at"].strftime("%d.%m.%Y %H:%M")
            text += f"• <b>{p['youtuber_name']}</b>: ${float(p['amount']):.2f} {p['currency']} ({date_str})\n  Реквизиты: {p['payment_details']}\n\n"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К балансам ютуберов", callback_data="adm_payouts_summary")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@admin_router.callback_query(F.data == "adm_stats_overview")
async def cb_stats_overview(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return

    stats = db.get_admin_financial_stats()
    text = (
        f"📊 <b>Детальная финансовая статистика {config.PROJECT_NAME}</b>\n\n"
        f"💳 <b>Пополнения баланса:</b>\n"
        f"• Всего успешных транзакций: <b>{stats.get('total_transactions', 0)}</b>\n"
        f"• Начислено в игру: <b>{stats.get('total_coins_credited', 0)} {config.CURRENCY_SYMBOL}</b>\n"
        f"• Оплата через Telegram Stars: <b>{stats.get('total_stars', 0)} ⭐️</b>\n"
        f"• Оплата через CryptoBot: <b>${stats.get('total_crypto_usd', 0.0):.2f} USD</b>\n\n"
        f"🎟 <b>Сотрудничество с ютуберами (Промокоды):</b>\n"
        f"• Использований промокодов: <b>{stats.get('promo_usages_count', 0)}</b>\n"
        f"• Всего начислено комиссий: <b>${stats.get('total_commissions_earned', 0.0):.2f}</b>\n"
        f"• Фактически выплачено блогерам: <b>${stats.get('total_payouts', 0.0):.2f}</b>\n"
        f"• Текущая задолженность к выплате: <b>${stats.get('pending_payouts', 0.0):.2f}</b>\n"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В админ-панель", callback_data="admin_menu")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()
