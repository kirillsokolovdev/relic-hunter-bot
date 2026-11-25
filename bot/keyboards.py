"""Buttons: inline buttons for players and the reply menu for admins."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from bot import texts
from bot.callbacks import CardAction
from bot.constants import RARITY_LABELS, REGION_LABELS
from bot.services.catalog import current, has_draft
from bot.services import museum


def open_museum_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    """The only button players get: it opens the player's own museum in the private chat."""
    button = InlineKeyboardButton(text=texts.OPEN_MUSEUM_BUTTON, url=museum.museum_link(bot_username))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def admin_menu_keyboard() -> ReplyKeyboardMarkup:
    """ФТ-27: the admin menu under the input field. Removed with ReplyKeyboardRemove()."""
    row = [
        KeyboardButton(text=texts.CATALOG_BUTTON),
        KeyboardButton(text=texts.STATS_BUTTON),
        KeyboardButton(text=texts.LOGOUT_BUTTON),
    ]
    return ReplyKeyboardMarkup(keyboard=[row], resize_keyboard=True, is_persistent=True)


def admin_card_keyboard(row, menu: str = "") -> InlineKeyboardMarkup:
    def button(label: str, action: str, value: str = ""):
        data = CardAction(action=action, object_id=row["met_object_id"], revision=row["revision"], value=value)
        return InlineKeyboardButton(text=label, callback_data=data.pack())

    if menu in {"region", "rarity"}:
        labels = REGION_LABELS if menu == "region" else RARITY_LABELS
        buttons = [
            [button(f"✓ {label}" if current(row, menu) == value else label, menu, value)]
            for value, label in labels.items()
        ]
        return InlineKeyboardMarkup(inline_keyboard=[*buttons, [button("← Назад", "back")]])

    region = REGION_LABELS.get(current(row, "region"), "—")
    rarity = RARITY_LABELS.get(current(row, "rarity"), "—")
    buttons = [
        [button("✏️ Изменить название", "rename")],
        [button(f"🌍 Регион: {region}", "region"), button(f"💎 Редкость: {rarity}", "rarity")],
    ]
    if not row["is_published"] or has_draft(row):
        publish = [button("🚀 Опубликовать", "publish")]
        if row["is_published"]:
            publish.append(button("↩️ Сбросить", "reset"))
        buttons.append(publish)
    if row["is_published"]:
        buttons.append([
            button("🔓 Открыть", "restore") if row["is_hidden"] else button("🔒 Скрыть", "hide")
        ])
    buttons.append([InlineKeyboardButton(text="🔗 Страница в музее", url=row["museum_url"])])
    return InlineKeyboardMarkup(inline_keyboard=buttons)
