"""All Russian texts that the bot sends to users."""

import html

from bot.constants import MAX_SHOVELS, MOSCOW_TZ, RARITY_LABELS, REGION_LABELS
from bot.services.catalog import DEPARTMENTS, current, has_draft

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


# Admin (А-1, А-2, С-5, С-10)

# Reply-keyboard buttons (ФТ-27)
CATALOG_BUTTON = "📋 Каталог"
STATS_BUTTON = "📊 Статистика"
LOGOUT_BUTTON = "🚪 Выйти"

# А-1
ASK_PASSWORD_TEXT = "Введите пароль администратора"

DELETE_PASSWORD_MANUALLY_TEXT = "Не удалось удалить сообщение с паролем — удалите его вручную"

SEND_ID_HINT = "Чтобы добавить или изменить экспонат, отправьте его ID из каталога Метрополитен-музея"

# Table №4: other text during an admin session
SEND_ID_ONLY_DIGITS_TEXT = "Отправьте ID экспоната — только цифры"

LOGOUT_TEXT = "Вы вышли из режима администратора"

# С-10, ФТ-27
SESSION_EXPIRED_TEXT = "Сессия истекла, войдите снова: /admin"

def wrong_password_text(attempts_left: int) -> str:
    """С-5, step 5"""
    return f"Неверный пароль. Осталось попыток: {attempts_left}"


def login_blocked_text(minutes: int) -> str:
    """С-5, step 2: login is blocked after 3 wrong passwords."""
    return f"Вход заблокирован после неудачных попыток. Попробуйте через {minutes} мин"


def moscow_time_text(moment) -> str:
    """«15.11.2026 14:30 (МСК)». The database keeps UTC; people see Moscow time."""
    return moment.astimezone(MOSCOW_TZ).strftime("%d.%m.%Y %H:%M") + " (МСК)"


def admin_welcome_text(expires_at, counters: dict) -> str:
    """А-2: session end, the counters from ФТ-41 and the hint about sending an ID."""
    lines = []
    lines.append("Вы вошли как администратор")
    lines.append(f"Сессия действует до {moscow_time_text(expires_at)}")
    lines.append("")
    lines.append(f"Экспонатов в каталоге: {counters['total']}")
    lines.append(f"Неопубликованных: {counters['unpublished']}")
    lines.append(f"Скрытых: {counters['hidden']}")
    lines.append(f"С черновиком: {counters['with_draft']}")
    lines.append("")
    lines.append(SEND_ID_HINT)
    return "\n".join(lines)


def catalog_export_caption(counters) -> str:
    return (
        f"Экспонатов в каталоге: {counters['total']}\n"
        f"Неопубликованных: {counters['unpublished']}\n"
        f"Скрытых: {counters['hidden']}\n"
        f"С черновиком: {counters['with_draft']}\n\n"
        "Чтобы изменить экспонат, отправьте его ID"
    )


def stats_messages(counts, regions, unpublished, hidden, drafts) -> list[str]:
    limit = 4000
    lines = [
        "<b>Статистика</b>",
        f"Игроков всего: {counts['players_total']}",
        f"Активных за 7 дней: {counts['players_active']}",
        f"Раскопок за сутки: {counts['digs_recent']}",
        f"Раскопок за всё время: {counts['digs_total']}",
        "",
        "Экспонаты по регионам",
    ]
    lines.extend(f"{REGION_LABELS[region]} — {count}" for region, count in regions.items())
    messages = []
    page = "\n".join(lines)
    for label, ids in (("Неопубликованные", unpublished), ("Скрытые", hidden), ("С черновиком", drafts)):
        prefix = f"{label}: "
        first_id = str(ids[0]) if ids else "—"
        line = prefix + first_id
        if len(page) + len(line) + 1 > limit:
            messages.append(page)
            page = ""
        for object_id in ids[1:]:
            entry = f", {object_id}"
            if len(page) + len(line) + len(entry) + 1 > limit:
                messages.append("\n".join(filter(None, (page, line))))
                page = ""
                line = prefix + str(object_id)
            else:
                line += entry
        page = "\n".join(filter(None, (page, line)))
    messages.append(page)
    return messages


CATALOG_ERRORS = {
    "missing": "Объекта с ID {object_id} нет в каталоге музея",
    "no_photo": "У этого объекта нет фотографии",
    "not_public": "Этот объект не находится в общественном достоянии — использовать его фото нельзя",
    "unavailable": "Сайт музея не ответил. Попробуйте ещё раз через пару минут",
}
CARD_STALE = "Карточка обновлена, проверьте и нажмите ещё раз"
CARD_INCOMPLETE = "Сначала задайте регион и редкость"
CARD_INVALID = "Действие недоступно"
CARD_SAVED = "Сохранено"
TITLE_INVALID = "Введите название длиной от 1 до 100 символов"


def title_prompt(title: str) -> str:
    return f"Текущее название: {html.escape(title)}\n{TITLE_INVALID}"


def admin_card_caption(row) -> str:
    if not row["is_published"]:
        status = "🆕 НЕ ОПУБЛИКОВАН — игроки его не получают"
    elif has_draft(row):
        status = "✏️ ЕСТЬ НЕОПУБЛИКОВАННЫЕ ИЗМЕНЕНИЯ"
    else:
        status = "✅ ОПУБЛИКОВАН"
    lines = [status]
    if row["is_hidden"]:
        lines.append("🔒 СКРЫТ")
    lines.append(f"ID: {row['met_object_id']}")
    fields = (
        ("title", "Название", {}, "—"),
        ("region", "Регион", REGION_LABELS, "не задан"),
        ("rarity", "Редкость", RARITY_LABELS, "не задана"),
    )
    for field, label, labels, unset in fields:
        value = current(row, field)
        lines.append(f"{label}: {html.escape(labels.get(value, value) or unset)}")
        if row[f"draft_{field}"] is not None:
            live = row[field]
            lines.append(f"(у игроков: {html.escape(labels.get(live, live))})")
    lines.append(f"Датировка: {html.escape(row['object_date'] or '—')}")
    lines.append(f"Есть в музеях игроков: {row['museum_count']}")
    if row["department"] is not None and row["department"] not in DEPARTMENTS:
        lines.append(f"⚠️ Отдел музея: {html.escape(row['department'] or 'не указан')}")
    if row["date_untranslated"]:
        lines.append("⚠️ Датировка не распознана и будет показана на английском")
    return "\n".join(lines)
