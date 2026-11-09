"""Funny finds (ФТ-15). They live in data/jokes.json, not in the database (SOW 8.1)."""

import json
from pathlib import Path

from bot.paths import IMAGES_DIR, JOKES_PATH


def load_jokes(path: Path = JOKES_PATH) -> list[dict]:
    """Read the jokes and check that every picture exists, so mistakes show up at startup."""
    jokes = json.loads(path.read_text(encoding="utf-8"))
    if len(jokes) == 0:
        raise RuntimeError(f"{path} has no jokes")

    for joke in jokes:
        if joke["text"].strip() == "":
            raise RuntimeError(f"A joke in {path} has no text")
        image_path = IMAGES_DIR / joke["image"]
        if not image_path.exists():
            raise RuntimeError(f"Joke picture not found: {image_path}")
    return jokes
