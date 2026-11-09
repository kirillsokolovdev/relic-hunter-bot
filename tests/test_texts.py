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
