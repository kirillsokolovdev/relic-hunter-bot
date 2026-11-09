import pytest

from bot.config import Config, parse_flag, parse_user_ids


def make_config(unlimited_user_ids=None, dev_unlimited_shovels=False):
    return Config(
        bot_token="token",
        admin_password_hash="",
        db_path="test.db",
        unlimited_user_ids=unlimited_user_ids or set(),
        dev_unlimited_shovels=dev_unlimited_shovels,
    )


# ---------- parse_user_ids ----------


def test_parse_user_ids_reads_a_list():
    assert parse_user_ids("123,456") == {123, 456}


def test_parse_user_ids_ignores_spaces_and_empty_parts():
    assert parse_user_ids(" 123 , ,456, ") == {123, 456}


def test_parse_user_ids_empty_string_gives_empty_set():
    assert parse_user_ids("") == set()


def test_parse_user_ids_rejects_a_non_number():
    with pytest.raises(RuntimeError):
        parse_user_ids("123,abc")


# ---------- parse_flag ----------


@pytest.mark.parametrize("text", ["1", "true", "TRUE", "yes", " 1 "])
def test_parse_flag_on(text):
    assert parse_flag(text)


@pytest.mark.parametrize("text", ["", "0", "false", "no", "banana"])
def test_parse_flag_off(text):
    assert not parse_flag(text)


# ---------- has_unlimited_shovels ----------


def test_listed_user_has_unlimited_shovels():
    config = make_config(unlimited_user_ids={123})
    assert config.has_unlimited_shovels(123)


def test_other_user_does_not_have_unlimited_shovels():
    config = make_config(unlimited_user_ids={123})
    assert not config.has_unlimited_shovels(456)


def test_dev_flag_gives_unlimited_shovels_to_everyone():
    config = make_config(dev_unlimited_shovels=True)
    assert config.has_unlimited_shovels(456)
