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

# ФТ-18: empty museum
EMPTY_MUSEUM_TEXT = "В вашем музее пока пусто. Начните с /dig"

# A deep link with an ID that is not in the catalog or is not published
ARTIFACT_NOT_FOUND_TEXT = "Такого экспоната нет"

# Button under the museum summary in a group chat
OPEN_MUSEUM_BUTTON = "🏛 Открыть свой музей"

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


def museum_region_header(region: str, count: int, continued: bool = False) -> str:
    """Э-7, Листинг №1: «🏺 Египет (3)». A continuation chunk gets a note instead of the count."""
    if continued:
        return f"{REGION_LABELS[region]} (продолжение)"
    return f"{REGION_LABELS[region]} ({count})"


def museum_item_line(number: int, title: str, url: str) -> str:
    """Э-7: a numbered title that is a link (ФТ-19)."""
    return f'{number}. <a href="{html.escape(url)}">{html.escape(title)}</a>'


def museum_card_caption(artifact) -> str:
    """Э-8: the card opened from the museum (ФТ-19). No shovels and no dig hint here."""
    lines = []
    lines.append(f"<b>{html.escape(artifact['title'])}</b>")
    if artifact["object_date"]:
        lines.append(f"Датировка: {html.escape(artifact['object_date'])}")
    lines.append(f"Регион: {REGION_LABELS[artifact['region']]}")
    lines.append(f"Редкость: {RARITY_LABELS[artifact['rarity']]}")
    lines.append("")
    lines.append(f'<a href="{html.escape(artifact["museum_url"])}">Подробнее на сайте музея</a>')
    return "\n".join(lines)


def exhibits_text(count: int) -> str:
    """«1 экспонат», «2 экспоната», «5 экспонатов»: the word depends on the number."""
    last_two = count % 100
    last_one = count % 10
    if last_two in (11, 12, 13, 14):
        word = "экспонатов"
    elif last_one == 1:
        word = "экспонат"
    elif last_one in (2, 3, 4):
        word = "экспоната"
    else:
        word = "экспонатов"
    return f"{count} {word}"


def museum_group_summary(region_counts: list[tuple[str, int]]) -> str:
    """Э-7 in a group chat: the total, then one line for each region that has finds.

    region_counts is a list of (region, count), see services.museum.count_by_region.
    """
    total = 0
    for _region, count in region_counts:
        total += count

    lines = [f"Музей игрока: {exhibits_text(total)}"]
    for region, count in region_counts:
        lines.append(f"{REGION_LABELS[region]} — {count}")
    return "\n".join(lines)
