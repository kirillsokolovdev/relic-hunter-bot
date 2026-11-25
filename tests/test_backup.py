import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bot import repository

BACKUP_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "backup.sh"


@pytest.mark.skipif(not shutil.which("bash") or not shutil.which("sqlite3"), reason="Requires bash and sqlite3 CLI")
async def test_backup_keeps_the_database_and_available_photos_when_media_is_missing(db, tmp_path):
    database = tmp_path / "test.db"
    media = tmp_path / "test.db.media"
    media.mkdir()
    photo = b"local photo"
    (media / "1.jpg").write_bytes(photo)
    now = datetime.now(timezone.utc)
    for object_id in (1, 2):
        await repository.insert_artifact(
            db, object_id, "Exhibit", "egypt", "common", None,
            "https://example.org/image.jpg", "https://example.org/exhibit", True, now,
        )
    await repository.upsert_user(db, 1, None, 10, now)
    await repository.add_find(db, 1, 2, now)

    backups = tmp_path / "backups"
    subprocess.run(["bash", str(BACKUP_SCRIPT), str(database), str(backups)], check=True, capture_output=True)

    (snapshot,) = backups.iterdir()
    assert (snapshot / "missing-media.txt").read_text() == "2\n"
    assert (snapshot / "catalog.db.media" / "1.jpg").read_bytes() == photo
    with closing(sqlite3.connect(snapshot / "catalog.db")) as restored:
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert restored.execute("SELECT user_id, met_object_id FROM finds").fetchall() == [(1, 2)]
