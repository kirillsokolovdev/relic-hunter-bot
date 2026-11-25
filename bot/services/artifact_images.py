"""Store Met photos locally before their catalog rows become visible."""

import asyncio
from pathlib import Path
from tempfile import NamedTemporaryFile

import aiohttp

MAX_PHOTO_BYTES = 5_000_000


def photo_path(directory: Path, object_id: int) -> Path:
    return directory / f"{object_id}.jpg"


def install_photo(destination: Path, data: bytes | bytearray) -> None:
    if len(data) > MAX_PHOTO_BYTES or not (data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")):
        raise ValueError("Expected a JPEG photo within the size limit")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as photo:
        temporary_path = Path(photo.name)
        try:
            photo.write(data)
            photo.close()
            temporary_path.replace(destination)
        finally:
            temporary_path.unlink(missing_ok=True)


async def fetch_photo(url: str, destination: Path) -> None:
    if destination.is_file():
        return
    if not url.startswith("https://"):
        raise ValueError("Expected a photo URL over HTTPS")
    data = bytearray()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        async with session.get(url) as response:
            response.raise_for_status()
            async for chunk in response.content.iter_chunked(64 * 1024):
                data.extend(chunk)
                if len(data) > MAX_PHOTO_BYTES:
                    raise ValueError("Met photo exceeds the size limit")
    await asyncio.to_thread(install_photo, destination, data)
