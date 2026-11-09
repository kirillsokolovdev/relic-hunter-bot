import json

import pytest

from bot.jokes import load_jokes
from bot.paths import COLLAPSE_IMAGE, IMAGES_DIR


def test_jokes_file_loads():
    jokes = load_jokes()
    # 4 placeholder jokes for now; ФТ-15 asks for at least 10 after the content task (M7).
    assert len(jokes) == 4
    for joke in jokes:
        assert joke["text"].strip() != ""


def test_collapse_image_exists():
    assert (IMAGES_DIR / COLLAPSE_IMAGE).exists()


def test_missing_joke_picture_is_reported(tmp_path):
    path = tmp_path / "jokes.json"
    path.write_text(json.dumps([{"text": "Шутка", "image": "no_such_file.png"}]), encoding="utf-8")
    with pytest.raises(RuntimeError):
        load_jokes(path)


def test_empty_jokes_file_is_reported(tmp_path):
    path = tmp_path / "jokes.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(RuntimeError):
        load_jokes(path)
