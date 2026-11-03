import pytest

from bot import repository


@pytest.fixture
async def db(tmp_path):
    """A fresh database file with all tables, deleted after the test."""
    connection = await repository.connect(tmp_path / "test.db")
    await repository.create_tables(connection)
    yield connection
    await connection.close()
