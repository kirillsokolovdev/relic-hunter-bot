"""All Russian texts that the bot sends to users."""

import html

from bot.constants import MAX_SHOVELS, RARITY_LABELS, REGION_LABELS

# Э-9. Rules from SOW §1.1 and the player commands. /admin is never mentioned (ФТ-21).
HELP_TEXT = (
    "<b>Раскопки</b> — собирай настоящие музейные экспонаты "
    "из Египта, Греции, Рима и Месопотамии.\n"
    "\n"
    "<b>Правила</b>\n"
    "🪏 Каждая раскопка стоит лопаток. У тебя может быть не больше 10 лопаток. "
    "Каждые 30 минут добавляется 1 лопатка.\n"
    "⛏ /dig — обычная раскопка: 1 лопатка, обвалов не бывает.\n"
    "💎 /deep — глубокая раскопка: 3 лопатки. Редкие экспонаты попадаются чаще, "
    "но в 35% случаев происходит обвал и находки нет.\n"
    "🏛 Новый экспонат попадает в твой музей. Если он уже там есть, второй раз он не добавляется.\n"
    "\n"
    "<b>Команды</b>\n"
    "/dig — обычная раскопка\n"
    "/deep — глубокая раскопка\n"
    "/museum — твой музей\n"
    "/shovels — сколько у тебя лопаток\n"
    "/help — правила и команды"
)

# Э-1. Greeting for /start: the same rules and commands as /help.
START_TEXT = "Привет! 👋\n\n" + HELP_TEXT

# Table №4: unknown command in the private chat
UNKNOWN_COMMAND_TEXT = "Такой команды нет. Список команд: /help"

# ФТ-16
COLLAPSE_TEXT = "Обвал! В этот раз ничего найти не удалось"

# ФТ-13
DUPLICATE_TEXT = "Этот предмет уже есть в вашем музее"

DIG_MORE_TEXT = "Копать ещё: /dig или /deep"

# Command menus (ФТ-01). /admin is never in a menu.
COMMAND_DESCRIPTIONS = {
    "start": "Начать игру",
    "dig": "Обычная раскопка (1 🪏)",
    "deep": "Глубокая раскопка (3 🪏)",
    "museum": "Мой музей",
    "shovels": "Запас лопаток",
    "help": "Правила и команды",
}
PRIVATE_COMMANDS = ["start", "dig", "deep", "museum", "shovels", "help"]
GROUP_COMMANDS = ["dig", "deep", "museum", "shovels", "help"]


def shovels_left_line(shovels: int) -> str:
    return f"🪏 Осталось лопаток: {shovels}/{MAX_SHOVELS}"


def artifact_caption(artifact, is_duplicate: bool, shovels: int) -> str:
    """Э-2: the card of a found exhibit (ФТ-14)."""
    lines = []
    lines.append(f"<b>{html.escape(artifact['title'])}</b>")
    if artifact["object_date"]:
        lines.append(f"Датировка: {html.escape(artifact['object_date'])}")
    lines.append(f"Регион: {REGION_LABELS[artifact['region']]}")
    lines.append(f"Редкость: {RARITY_LABELS[artifact['rarity']]}")
    if is_duplicate:
        lines.append("")
        lines.append(DUPLICATE_TEXT)
    lines.append("")
    lines.append(shovels_left_line(shovels))
    lines.append(DIG_MORE_TEXT)
    return "\n".join(lines)


def joke_caption(joke_text: str, shovels: int) -> str:
    """Э-3: a funny find."""
    return f"{joke_text}\n\n{shovels_left_line(shovels)}\n{DIG_MORE_TEXT}"


def collapse_caption(shovels: int) -> str:
    """Э-4: a collapse."""
    return f"{COLLAPSE_TEXT}\n\n{shovels_left_line(shovels)}\n{DIG_MORE_TEXT}"


def not_enough_text(cost: int, shovels: int, minutes: int) -> str:
    """Э-5, ФТ-11: «Нужно 3 🪏, у вас 1. Хватит через 52 мин»"""
    return f"Нужно {cost} 🪏, у вас {shovels}. Хватит через {minutes} мин"


def shovels_text(shovels: int, minutes_to_next: int) -> str:
    """Э-6, ФТ-08"""
    if shovels >= MAX_SHOVELS:
        return f"🪏 {shovels}/{MAX_SHOVELS}, запас полный"
    return f"🪏 {shovels}/{MAX_SHOVELS}, следующая через {minutes_to_next} мин"
