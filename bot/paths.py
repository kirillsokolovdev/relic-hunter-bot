"""Paths to the data files (SOW Table №10)."""

from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
IMAGES_DIR = DATA_DIR / "images"
JOKES_PATH = DATA_DIR / "jokes.json"
ARTIFACTS_SEED_PATH = DATA_DIR / "artifacts_seed.json"
SEED_PHOTOS_DIR = DATA_DIR / "artifact_images"

# The picture for a collapse (ФТ-16), in IMAGES_DIR
COLLAPSE_IMAGE = "collapse.png"


def artifact_images_dir(db_path: str) -> Path:
    return Path(f"{db_path}.media")
