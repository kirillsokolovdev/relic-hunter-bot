"""Translate the Met date patterns in SOW Table 14."""

import re

ROMAN = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
         (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))
PERIODS = {"early": "начало ", "mid": "середина ", "late": "конец "}


def roman(number: str) -> str:
    remaining = int(number)
    result = ""
    for value, symbol in ROMAN:
        count, remaining = divmod(remaining, value)
        result += symbol * count
    return result


def translate_date(value: str) -> str | None:
    value = re.sub(r"\s+", " ", value.strip().lower())
    approximate = value.startswith("ca. ")
    if approximate:
        value = value[4:]
    era = ""
    if value.startswith("a.d. "):
        era, value = "н. э.", value[5:]
    else:
        match = re.search(r" (b\.c\.|a\.d\.)$", value)
        if match:
            era = "до н. э." if match[1] == "b.c." else "н. э."
            value = value[:match.start()]
    if not era:
        return None

    prefix = "ок. " if approximate else ""
    years = re.fullmatch(r"([0-9]{1,4})(?:\s*[-–—]\s*([0-9]{1,4}))?", value)
    if years:
        period = f"{years[1]}–{years[2]} гг." if years[2] else f"{years[1]} г."
        return f"{prefix}{period} {era}"

    ordinal = r"([1-9][0-9]{0,2})(?:st|nd|rd|th)"
    match = re.fullmatch(
        rf"(?:(early|mid|late)[ -])?{ordinal}(?:\s*[-–—]\s*{ordinal})? (century|millennium)", value
    )
    if match:
        part, first, last, unit = match.groups()
        numeral = roman(first)
        if last:
            numeral += "–" + roman(last)
        suffix = "тыс." if unit == "millennium" else ("вв." if last else "в.")
        return f"{prefix}{PERIODS.get(part, '')}{numeral} {suffix} {era}"
    return None
