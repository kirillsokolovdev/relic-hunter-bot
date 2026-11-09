"""Game rules. They are the same for every player and the admin cannot change them (SOW 1.1, item 11)."""

# Shovels (ФТ-05, ФТ-06)
MAX_SHOVELS = 10
SHOVEL_REGEN_MINUTES = 30

# Cost of each dig command in shovels (ФТ-09)
DIG_COST = {
    "dig": 1,
    "deep": 3,
}

# Table №1: chance of each outcome in percent. Each list adds up to 100.
OUTCOME_CHANCES = {
    "dig": [
        ("common", 60),
        ("rare", 20),
        ("legendary", 5),
        ("joke", 15),
        ("collapse", 0),
    ],
    "deep": [
        ("common", 10),
        ("rare", 25),
        ("legendary", 20),
        ("joke", 10),
        ("collapse", 35),
    ],
}

# Rarities from lowest to highest
RARITIES = ["common", "rare", "legendary"]

# ФТ-12: if no exhibit of the rolled rarity exists, try the lower rarities first,
# then the higher ones (PLAN.md, issue 1).
RARITY_FALLBACK_ORDER = {
    "common": ["common", "rare", "legendary"],
    "rare": ["rare", "common", "legendary"],
    "legendary": ["legendary", "rare", "common"],
}

# How regions and rarities are shown to players. The database stores the codes.
REGION_LABELS = {
    "egypt": "🏺 Египет",
    "greece": "🏛 Греция",
    "rome": "🏟 Рим",
    "mesopotamia": "🦁 Месопотамия",
}

# The SOW shows rarities in English (for example «Редкость: Rare»).
RARITY_LABELS = {
    "common": "Common",
    "rare": "Rare",
    "legendary": "Legendary",
}
