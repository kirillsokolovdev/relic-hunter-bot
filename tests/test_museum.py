from datetime import datetime, timedelta, timezone

import pytest
from aiogram.filters import CommandObject
from aiogram.types import InlineKeyboardMarkup, User

from bot import keyboards, repository, texts
from bot.handlers import museum as museum_handlers
from bot.services import museum

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
USER_ID = 111
BOT = "relic_bot"


async def add_artifact(db, met_object_id, title="Предмет", region="egypt", is_published=True):
    await repository.insert_artifact(
        db, met_object_id, title, region, "common", None,
        "https://images.example/x.jpg", "https://museum.example/x", is_published, NOW,
    )


async def add_user(db, user_id=USER_ID):
    await repository.upsert_user(db, user_id, "player", 10, NOW)


def make_find(met_object_id, title, region="egypt"):
    return {"met_object_id": met_object_id, "title": title, "region": region}


# repository


async def test_user_finds_returns_only_this_players_finds(db):
    await add_user(db, 111)
    await add_user(db, 222)
    await add_artifact(db, 1)
    await add_artifact(db, 2)
    await repository.add_find(db, 111, 1, NOW)
    await repository.add_find(db, 222, 2, NOW)

    finds = await repository.user_finds(db, 111)

    assert [row["met_object_id"] for row in finds] == [1]


async def test_user_finds_hides_unpublished_but_keeps_hidden(db):
    await add_user(db)
    await add_artifact(db, 1, is_published=True)
    await add_artifact(db, 2, is_published=False)
    await add_artifact(db, 3, is_published=True)
    await db.execute("UPDATE artifacts SET is_hidden = 1 WHERE met_object_id = 3")
    for met_object_id in (1, 2, 3):
        await repository.add_find(db, USER_ID, met_object_id, NOW)

    finds = await repository.user_finds(db, USER_ID)

    assert [row["met_object_id"] for row in finds] == [1, 3]


async def test_user_finds_shows_published_title_not_draft(db):
    await add_user(db)
    await add_artifact(db, 1, title="Старое название")
    await db.execute("UPDATE artifacts SET draft_title = 'Новое название' WHERE met_object_id = 1")
    await repository.add_find(db, USER_ID, 1, NOW)

    finds = await repository.user_finds(db, USER_ID)

    assert finds[0]["title"] == "Старое название"


async def test_user_finds_are_ordered_by_date_found(db):
    await add_user(db)
    for met_object_id in (1, 2, 3):
        await add_artifact(db, met_object_id)
    await repository.add_find(db, USER_ID, 3, NOW)
    await repository.add_find(db, USER_ID, 1, NOW + timedelta(minutes=1))
    await repository.add_find(db, USER_ID, 2, NOW + timedelta(minutes=2))

    finds = await repository.user_finds(db, USER_ID)

    assert [row["met_object_id"] for row in finds] == [3, 1, 2]


async def test_get_published_artifact(db):
    await add_artifact(db, 1, is_published=True)
    await add_artifact(db, 2, is_published=False)
    await db.execute("UPDATE artifacts SET is_hidden = 1 WHERE met_object_id = 1")

    assert (await repository.get_published_artifact(db, 1))["met_object_id"] == 1
    assert await repository.get_published_artifact(db, 2) is None
    assert await repository.get_published_artifact(db, 999) is None


# build_messages


def test_empty_museum_gives_no_messages():
    assert museum.build_messages([], BOT) == []


def test_list_looks_like_listing_1():
    finds = [
        make_find(1, "Статуэтка", "egypt"),
        make_find(2, "Золотая фиала", "greece"),
        make_find(3, "Оттиск печати", "egypt"),
    ]

    messages = museum.build_messages(finds, BOT)

    assert len(messages) == 1
    lines = messages[0].split("\n")
    assert lines[0] == "🏺 Египет (2)"
    assert lines[1] == '1. <a href="https://t.me/relic_bot?start=a1">Статуэтка</a>'
    assert lines[2] == '2. <a href="https://t.me/relic_bot?start=a3">Оттиск печати</a>'
    assert lines[3] == ""
    assert lines[4] == "🏛 Греция (1)"
    assert lines[5] == '1. <a href="https://t.me/relic_bot?start=a2">Золотая фиала</a>'


def test_regions_without_finds_are_not_shown():
    messages = museum.build_messages([make_find(1, "Фиала", "greece")], BOT)

    assert "Египет" not in messages[0]
    assert "Греция (1)" in messages[0]


def test_regions_go_in_fixed_order_whatever_the_find_order():
    finds = [
        make_find(1, "А", "mesopotamia"),
        make_find(2, "Б", "rome"),
        make_find(3, "В", "greece"),
        make_find(4, "Г", "egypt"),
    ]

    text = museum.build_messages(finds, BOT)[0]

    positions = [text.index(name) for name in ("Египет", "Греция", "Рим", "Месопотамия")]
    assert positions == sorted(positions)


def test_titles_are_escaped():
    messages = museum.build_messages([make_find(1, "Ваза <b>&</b>")], BOT)

    assert "Ваза &lt;b&gt;&amp;&lt;/b&gt;" in messages[0]
    assert "<b>" not in messages[0]


def test_regions_are_split_into_messages_when_they_do_not_fit_together():
    finds = [make_find(1, "А", "egypt"), make_find(2, "Б", "greece")]
    one_region_length = len(museum.build_messages([finds[0]], BOT)[0])

    messages = museum.build_messages(finds, BOT, limit=one_region_length + 5)

    assert len(messages) == 2
    assert "Египет" in messages[0] and "Греция" not in messages[0]
    assert "Греция" in messages[1]


def test_long_region_is_cut_into_chunks_with_continuing_numbers():
    finds = [make_find(number, f"Предмет {number}") for number in range(1, 21)]

    messages = museum.build_messages(finds, BOT, limit=300)

    assert len(messages) > 1
    assert messages[0].startswith("🏺 Египет (20)")
    for text in messages[1:]:
        assert text.startswith("🏺 Египет (продолжение)")
    all_text = "\n".join(messages)
    for number in range(1, 21):
        assert f"{number}. <a href=" in all_text
    # Each item appears exactly once.
    assert all_text.count("<a href=") == 20


def test_every_message_fits_the_limit():
    finds = []
    regions = ["egypt", "greece", "rome", "mesopotamia"]
    for number in range(1, 101):
        finds.append(make_find(number, f"Предмет номер {number}", regions[number % 4]))

    messages = museum.build_messages(finds, BOT, limit=500)

    assert len(messages) > 1
    for text in messages:
        assert len(text) <= 500


# group summary helpers


def test_count_by_region_follows_region_order_and_skips_empty_regions():
    finds = [
        make_find(1, "А", "greece"),
        make_find(2, "Б", "egypt"),
        make_find(3, "В", "egypt"),
        make_find(4, "Г", "egypt"),
    ]

    assert museum.count_by_region(finds) == [("egypt", 3), ("greece", 1)]


def test_count_by_region_of_empty_museum_is_empty():
    assert museum.count_by_region([]) == []


def test_museum_link_has_no_owner_id():
    assert museum.museum_link(BOT) == "https://t.me/relic_bot?start=museum"


def test_open_museum_keyboard_has_one_url_button():
    keyboard = keyboards.open_museum_keyboard(BOT)

    assert len(keyboard.inline_keyboard) == 1
    assert len(keyboard.inline_keyboard[0]) == 1
    button = keyboard.inline_keyboard[0][0]
    assert button.text == "🏛 Открыть свой музей"
    assert button.url == "https://t.me/relic_bot?start=museum"


# handlers, with a fake message instead of Telegram


class FakeChat:
    def __init__(self, chat_type):
        self.type = chat_type


class FakeBot:
    async def me(self):
        return User(id=1, is_bot=True, first_name="Bot", username=BOT)


class FakeMessage:
    """Remembers every call as a tuple: (method, text, reply_markup)."""

    def __init__(self, chat_type):
        self.chat = FakeChat(chat_type)
        self.from_user = User(id=USER_ID, is_bot=False, first_name="Player")
        self.bot = FakeBot()
        self.calls = []

    async def answer(self, text, reply_markup=None, **kwargs):
        self.calls.append(("answer", text, reply_markup))

    async def reply(self, text, reply_markup=None, **kwargs):
        self.calls.append(("reply", text, reply_markup))


async def add_finds(db):
    """Three finds in Egypt, one in Greece."""
    await add_user(db)
    regions = ["egypt", "egypt", "greece", "egypt"]
    for number, region in enumerate(regions, start=1):
        await add_artifact(db, number, title=f"Предмет {number}", region=region)
        await repository.add_find(db, USER_ID, number, NOW + timedelta(minutes=number))


async def test_group_museum_is_one_reply_with_summary_and_button(db):
    await add_finds(db)
    message = FakeMessage("supergroup")

    await museum_handlers.show(message, db)

    assert len(message.calls) == 1
    method, text, markup = message.calls[0]
    assert method == "reply"
    assert text == "Музей игрока: 4 экспоната\n🏺 Египет — 3\n🏛 Греция — 1"
    assert isinstance(markup, InlineKeyboardMarkup)
    assert markup.inline_keyboard[0][0].url == "https://t.me/relic_bot?start=museum"


async def test_group_museum_when_empty_has_no_button(db):
    await add_user(db)
    message = FakeMessage("group")

    await museum_handlers.show(message, db)

    assert message.calls == [("reply", texts.EMPTY_MUSEUM_TEXT, None)]


async def test_private_museum_is_still_the_full_list_without_button(db):
    await add_finds(db)
    message = FakeMessage("private")

    await museum_handlers.show(message, db)

    assert len(message.calls) == 1
    method, text, markup = message.calls[0]
    assert method == "answer"
    assert markup is None
    assert text.startswith("🏺 Египет (3)")
    assert 'href="https://t.me/relic_bot?start=a1"' in text


async def test_start_museum_shows_the_same_as_private_museum(db):
    await add_finds(db)
    from_command = FakeMessage("private")
    from_link = FakeMessage("private")

    await museum_handlers.show(from_command, db)
    await museum_handlers.open_museum(from_link, db)

    assert from_link.calls == from_command.calls


async def test_start_museum_for_a_player_with_no_finds_suggests_dig(db):
    await add_user(db)
    message = FakeMessage("private")

    await museum_handlers.open_museum(message, db)

    assert message.calls == [("answer", texts.EMPTY_MUSEUM_TEXT, None)]


@pytest.mark.parametrize("digits", ["0", str(2**63), "9" * 63])
async def test_start_artifact_rejects_ids_outside_sqlite_range(db, tmp_path, digits):
    message = FakeMessage("private")
    await museum_handlers.open_card(message, CommandObject(command="start", args=f"a{digits}"), db, tmp_path)
    assert message.calls == [("answer", texts.ARTIFACT_NOT_FOUND_TEXT, None)]
