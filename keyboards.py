from datetime import datetime
from typing import Any, Dict, List, Optional
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config import config


def main_menu_keyboard(is_admin: bool = False, active_promo: Optional[str] = None) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="🍬 Пополнить баланс", callback_data="start_donate")],
    ]

    if active_promo:
        buttons.append([
            InlineKeyboardButton(text=f"🎟 Промокод: {active_promo} (Сменить)", callback_data="open_promo_input")
        ])
    else:
        buttons.append([
            InlineKeyboardButton(text="🎟 Ввести промокод", callback_data="open_promo_input")
        ])

    if config.SITE_URL:
        buttons.append([
            InlineKeyboardButton(text="🌐 Сайт проекта", url=config.SITE_URL)
        ])

    if is_admin:
        buttons.append([
            InlineKeyboardButton(text="👑 Панель управления (Промокоды)", callback_data="admin_menu")
        ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def payment_methods_keyboard(username: str, promo: Optional[Dict[str, Any]] = None) -> InlineKeyboardMarkup:
    promo_badge = f" (Скидка {promo['discount_percent']}%)" if promo else ""
    buttons = [
        [
            InlineKeyboardButton(
                text=f"⭐️ Telegram Stars{promo_badge}",
                callback_data=f"method:STARS:{username}",
            )
        ],
        [
            InlineKeyboardButton(
                text=f"💎 Криптовалюта (CryptoBot){promo_badge}",
                callback_data=f"method:CRYPTO:{username}",
            )
        ],
    ]

    if not promo:
        buttons.append([
            InlineKeyboardButton(text="🎟 У меня есть промокод", callback_data="open_promo_input")
        ])
    else:
        buttons.append([
            InlineKeyboardButton(
                text=f"🎟 Промокод: {promo['code']} (-{promo['discount_percent']}%)",
                callback_data="open_promo_input",
            )
        ])

    buttons.append([
        InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_menu")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def donate_packs_keyboard(
    username: str,
    method: str = "STARS",
    promo: Optional[Dict[str, Any]] = None,
) -> InlineKeyboardMarkup:
    buttons = []
    discount_pct = promo["discount_percent"] if promo else 0

    for pack in config.PACKS:
        if method == "STARS":
            if discount_pct > 0:
                discounted_stars = max(1, int(round(pack.stars * (100 - discount_pct) / 100)))
                label = f"{pack.title} — {discounted_stars} ⭐️ (было {pack.stars})"
            else:
                label = f"{pack.title} — {pack.stars} ⭐️"
        else:
            if discount_pct > 0:
                discounted_usd = max(0.10, round(pack.usd_price * (100 - discount_pct) / 100, 2))
                label = f"{pack.title} — ${discounted_usd:.2f} (было ${pack.usd_price:.2f})"
            else:
                label = f"{pack.title} — ${pack.usd_price:.2f}"

        buttons.append([
            InlineKeyboardButton(
                text=label,
                callback_data=f"buy_pack:{method}:{pack.id}:{username}",
            )
        ])

    buttons.append([
        InlineKeyboardButton(text="✍️ Ввести свою сумму", callback_data=f"custom_amount:{method}:{username}")
    ])
    buttons.append([
        InlineKeyboardButton(text="🔙 Сменить способ оплаты", callback_data=f"select_user:{username}")
    ])
    buttons.append([
        InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_menu")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def confirm_custom_keyboard(
    username: str,
    method: str,
    amount_coins: int,
    price_val: float,
    promo: Optional[Dict[str, Any]] = None,
) -> InlineKeyboardMarkup:
    if method == "STARS":
        price_text = f"{int(price_val)} Stars ⭐️"
    else:
        price_text = f"${price_val:.2f} (USDT/TON/BTC) 💎"

    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=f"💳 Оплатить {price_text}",
                callback_data=f"buy_custom_confirm:{method}:{username}:{amount_coins}",
            )
        ],
        [
            InlineKeyboardButton(text="🔙 Назад к пакетам", callback_data=f"choose_method:{method}:{username}")
        ],
    ])


def crypto_invoice_keyboard(pay_url: str, invoice_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💎 Оплатить в @CryptoBot", url=pay_url)],
        [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_crypto:{invoice_id}")],
        [
            InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"cancel_crypto:{invoice_id}"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_menu"),
        ],
    ])


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Главное меню", callback_data="back_to_menu")]
    ])


def admin_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="➕ Создать промокод", callback_data="adm_promo_create"),
            InlineKeyboardButton(text="📋 Список промокодов", callback_data="adm_promos_list"),
        ],
        [
            InlineKeyboardButton(text="💰 Выплаты ютуберам", callback_data="adm_payouts_summary"),
            InlineKeyboardButton(text="📊 Финансовая статистика", callback_data="adm_stats_overview"),
        ],
        [InlineKeyboardButton(text="🔙 Вернуться в бота", callback_data="back_to_menu")],
    ])


def admin_promos_list_keyboard(promos: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
    buttons = []
    now = datetime.now()

    for p in promos:
        is_expired = p["expires_at"] and p["expires_at"] < now
        if not p["is_active"]:
            status_icon = "⏸"
        elif is_expired:
            status_icon = "🔴"
        else:
            status_icon = "🟢"

        uses = p.get("activations_count", p.get("current_uses", 0))
        btn_text = f"{status_icon} {p['code']} | -{p['discount_percent']}% | {p['youtuber_name']} ({uses} шт.)"
        buttons.append([
            InlineKeyboardButton(text=btn_text, callback_data=f"adm_promo_view:{p['id']}")
        ])

    buttons.append([
        InlineKeyboardButton(text="➕ Создать новый промокод", callback_data="adm_promo_create")
    ])
    buttons.append([
        InlineKeyboardButton(text="🔙 В админ-панель", callback_data="admin_menu")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_single_promo_keyboard(promo: Dict[str, Any]) -> InlineKeyboardMarkup:
    promo_id = promo["id"]
    is_active = promo["is_active"]
    toggle_text = "⏸ Приостановить промокод" if is_active else "▶️ Активировать промокод"

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=toggle_text, callback_data=f"adm_promo_toggle:{promo_id}")],
        [
            InlineKeyboardButton(text="⏳ Продлить срок", callback_data=f"adm_promo_extend:{promo_id}"),
            InlineKeyboardButton(text="👥 Активации", callback_data=f"adm_promo_usages:{promo_id}"),
        ],
        [InlineKeyboardButton(text="🗑 Удалить промокод", callback_data=f"adm_promo_del:{promo_id}")],
        [InlineKeyboardButton(text="🔙 К списку промокодов", callback_data="adm_promos_list")],
    ])


def admin_extend_presets_keyboard(promo_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="+7 дней", callback_data=f"adm_do_extend:{promo_id}:7"),
            InlineKeyboardButton(text="+14 дней", callback_data=f"adm_do_extend:{promo_id}:14"),
        ],
        [
            InlineKeyboardButton(text="+30 дней", callback_data=f"adm_do_extend:{promo_id}:30"),
            InlineKeyboardButton(text="+90 дней", callback_data=f"adm_do_extend:{promo_id}:90"),
        ],
        [InlineKeyboardButton(text="🔙 Назад к промокоду", callback_data=f"adm_promo_view:{promo_id}")],
    ])


def admin_payouts_summary_keyboard(youtubers: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
    buttons = []
    for y in youtubers:
        pending = float(y.get("pending_payout", 0.0))
        btn_text = (
            f"💸 Выплатить {y['youtuber_name']} ({pending:.2f}$)"
            if pending > 0
            else f"✅ {y['youtuber_name']} (баланс 0$)"
        )
        buttons.append([
            InlineKeyboardButton(text=btn_text, callback_data=f"adm_payout_prep:{y['youtuber_name']}")
        ])

    buttons.append([
        InlineKeyboardButton(text="📜 История всех выплат", callback_data="adm_payout_history")
    ])
    buttons.append([
        InlineKeyboardButton(text="🔙 В админ-панель", callback_data="admin_menu")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)
