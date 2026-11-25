"""Look up and validate an object from the Met collection."""

from dataclasses import dataclass
from typing import Literal

import aiohttp

Error = Literal["missing", "no_photo", "not_public", "unavailable"]
OBJECT_URL = "https://collectionapi.metmuseum.org/public/collection/v1/objects"


@dataclass(frozen=True)
class Exhibit:
    id: int
    title: str
    date: str
    image: str
    url: str
    department: str


async def fetch_object(object_id: int) -> Exhibit | Error:
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.get(f"{OBJECT_URL}/{object_id}") as response:
                if response.status == 404:
                    return "missing"
                response.raise_for_status()
                data = await response.json()
        if data["objectID"] != object_id:
            return "unavailable"
        if not data.get("primaryImageSmall"):
            return "no_photo"
        if data.get("isPublicDomain") is not True:
            return "not_public"
        title, image, url = data["title"], data["primaryImageSmall"], data["objectURL"]
        date, department = data.get("objectDate") or "", data.get("department") or ""
        if not all(isinstance(value, str) for value in (title, image, url, date, department)):
            return "unavailable"
        if not title.strip() or not image.startswith("https://") or not url.startswith("https://"):
            return "unavailable"
        return Exhibit(object_id, title, date, image, url, department)
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError):
        return "unavailable"
