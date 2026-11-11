"""Building the /museum list (ФТ-18, Э-7).

This module does not use Telegram.
"""

from bot import texts
from bot.constants import REGION_LABELS

# Telegram does not accept a message longer than this many characters.
# We count the HTML tags too, so we stay a little below the real limit.
MESSAGE_LIMIT = 4096


def deep_link(bot_username: str, met_object_id: int) -> str:
    """The link from SOW §10: Telegram opens the private chat and sends «/start a<id>»."""
    return f"https://t.me/{bot_username}?start=a{met_object_id}"


def museum_link(bot_username: str) -> str:
    """The link behind the group button. It has no owner ID on purpose:
    whoever presses it gets «/start museum» and sees their own museum."""
    return f"https://t.me/{bot_username}?start=museum"


def count_by_region(finds: list) -> list[tuple[str, int]]:
    """How many finds are in each region, in the order of REGION_LABELS.
    Regions without finds are left out."""
    counts = []
    for region in REGION_LABELS:
        count = 0
        for find in finds:
            if find["region"] == region:
                count += 1
        if count > 0:
            counts.append((region, count))
    return counts


def build_region_blocks(region: str, finds: list, bot_username: str, limit: int) -> list[str]:
    """Texts for one region. Normally one block; a very long region is cut into several."""
    blocks = []
    lines = [texts.museum_region_header(region, len(finds))]

    for number, find in enumerate(finds, start=1):
        url = deep_link(bot_username, find["met_object_id"])
        item_line = texts.museum_item_line(number, find["title"], url)

        new_text = "\n".join(lines + [item_line])
        # lines[0] is the header. If the block has items already, close it and start a new one.
        if len(new_text) > limit and len(lines) > 1:
            blocks.append("\n".join(lines))
            lines = [texts.museum_region_header(region, len(finds), continued=True)]
        lines.append(item_line)

    blocks.append("\n".join(lines))
    return blocks


def build_messages(finds: list, bot_username: str, limit: int = MESSAGE_LIMIT) -> list[str]:
    """Split the player's finds into ready messages. An empty museum gives an empty list.

    `finds` must be ordered the way it should be shown inside a region
    (see repository.user_finds). Regions go in the order of REGION_LABELS.
    """
    blocks = []
    for region in REGION_LABELS:
        region_finds = []
        for find in finds:
            if find["region"] == region:
                region_finds.append(find)
        if region_finds:
            blocks.extend(build_region_blocks(region, region_finds, bot_username, limit))

    # Put as many blocks as fit into one message, separated by an empty line.
    messages = []
    current = ""
    for block in blocks:
        if current == "":
            current = block
        elif len(current) + 2 + len(block) <= limit:
            current = current + "\n\n" + block
        else:
            messages.append(current)
            current = block
    if current != "":
        messages.append(current)
    return messages
