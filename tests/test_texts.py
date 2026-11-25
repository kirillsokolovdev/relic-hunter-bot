import pytest

from bot import texts

ARTIFACT = {
    "met_object_id": 544442,
    "title": "Сфинкс Хатшепсут",
    "object_date": "ок. 1473–1458 гг. до н. э.",
    "region": "egypt",
    "rarity": "legendary",
}


def test_artifact_caption_has_all_fields():
    caption = texts.artifact_caption(ARTIFACT, is_duplicate=False, shovels=7)
    assert "<b>Сфинкс Хатшепсут</b>" in caption
    assert "Датировка: ок. 1473–1458 гг. до н. э." in caption
    assert "Регион: 🏺 Египет" in caption
    assert "Редкость: Legendary" in caption
    assert "🪏 Осталось лопаток: 7/10" in caption
    assert "Копать ещё: /dig или /deep" in caption
    assert texts.DUPLICATE_TEXT not in caption


def test_artifact_caption_marks_duplicate():
    caption = texts.artifact_caption(ARTIFACT, is_duplicate=True, shovels=7)
    assert "Этот предмет уже есть в вашем музее" in caption


def test_artifact_caption_without_date_has_no_date_line():
    artifact = dict(ARTIFACT, object_date=None)
    caption = texts.artifact_caption(artifact, is_duplicate=False, shovels=7)
    assert "Датировка" not in caption


def test_artifact_caption_escapes_html_in_title():
    artifact = dict(ARTIFACT, title="Bowl <with> & lid")
    caption = texts.artifact_caption(artifact, is_duplicate=False, shovels=7)
    assert "Bowl &lt;with&gt; &amp; lid" in caption


def test_joke_and_collapse_captions_show_shovels_and_hint():
    joke = texts.joke_caption("Вашу картину сгрыз крот 😔", 4)
    assert joke.startswith("Вашу картину сгрыз крот 😔")
    assert "4/10" in joke
    assert texts.DIG_MORE_TEXT in joke

    collapse = texts.collapse_caption(2)
    assert collapse.startswith("Обвал! В этот раз ничего найти не удалось")
    assert "2/10" in collapse
    assert texts.DIG_MORE_TEXT in collapse


def test_not_enough_text_matches_sow_example():
    assert texts.not_enough_text(3, 1, 52) == "Нужно 3 🪏, у вас 1. Хватит через 52 мин"


def test_shovels_text_partial_and_full():
    assert texts.shovels_text(3, 5) == "🪏 3/10, следующая через 5 мин"
    assert texts.shovels_text(10, 0) == "🪏 10/10, запас полный"


def test_command_menus_have_no_admin():
    assert "admin" not in texts.PRIVATE_COMMANDS
    assert "admin" not in texts.GROUP_COMMANDS
    assert "start" not in texts.GROUP_COMMANDS
    for name in texts.PRIVATE_COMMANDS:
        assert name in texts.COMMAND_DESCRIPTIONS


MUSEUM_ARTIFACT = dict(ARTIFACT, museum_url="https://www.metmuseum.org/art/collection/search/544442")


def test_museum_card_caption_has_all_fields_and_the_link():
    caption = texts.museum_card_caption(MUSEUM_ARTIFACT)
    assert "<b>Сфинкс Хатшепсут</b>" in caption
    assert "Датировка: ок. 1473–1458 гг. до н. э." in caption
    assert "Регион: 🏺 Египет" in caption
    assert "Редкость: Legendary" in caption
    assert '<a href="https://www.metmuseum.org/art/collection/search/544442">Подробнее на сайте музея</a>' in caption


def test_museum_card_caption_has_no_shovels_and_no_dig_hint():
    caption = texts.museum_card_caption(MUSEUM_ARTIFACT)
    assert "лопаток" not in caption
    assert "/dig" not in caption


def test_museum_card_caption_without_date_has_no_date_line():
    caption = texts.museum_card_caption(dict(MUSEUM_ARTIFACT, object_date=None))
    assert "Датировка" not in caption


def test_museum_card_caption_escapes_title():
    caption = texts.museum_card_caption(dict(MUSEUM_ARTIFACT, title="A <i>B</i>"))
    assert "A &lt;i&gt;B&lt;/i&gt;" in caption


def test_museum_region_header():
    assert texts.museum_region_header("greece", 1) == "🏛 Греция (1)"
    assert texts.museum_region_header("greece", 9, continued=True) == "🏛 Греция (продолжение)"


@pytest.mark.parametrize(
    "count, expected",
    [
        (0, "0 экспонатов"),
        (1, "1 экспонат"),
        (2, "2 экспоната"),
        (4, "4 экспоната"),
        (5, "5 экспонатов"),
        (11, "11 экспонатов"),
        (12, "12 экспонатов"),
        (14, "14 экспонатов"),
        (21, "21 экспонат"),
        (22, "22 экспоната"),
        (25, "25 экспонатов"),
        (101, "101 экспонат"),
        (111, "111 экспонатов"),
    ],
)
def test_exhibits_text_uses_the_right_word_form(count, expected):
    assert texts.exhibits_text(count) == expected


def test_museum_group_summary_matches_the_example():
    summary = texts.museum_group_summary([("egypt", 3), ("greece", 1)])
    assert summary == "Музей игрока: 4 экспоната\n🏺 Египет — 3\n🏛 Греция — 1"


# ---------- admin ----------


def test_admin_welcome_text_shows_moscow_time_and_counters():
    from datetime import datetime, timezone

    expires_at = datetime(2026, 11, 15, 11, 30, tzinfo=timezone.utc)
    counters = {"total": 60, "unpublished": 2, "hidden": 1, "with_draft": 3}
    text = texts.admin_welcome_text(expires_at, counters)
    # 11:30 UTC is 14:30 in Moscow
    assert "15.11.2026 14:30 (МСК)" in text
    assert "Экспонатов в каталоге: 60" in text
    assert "Неопубликованных: 2" in text
    assert "Скрытых: 1" in text
    assert "С черновиком: 3" in text
    assert texts.SEND_ID_HINT in text


def test_wrong_password_text():
    assert texts.wrong_password_text(2) == "Неверный пароль. Осталось попыток: 2"
