from functools import cache
from pathlib import Path
from typing import Any

from app.shared.vi_vocabulary import alternation, load, spelled

BLOCK_KINDS_FILE = Path(__file__).with_name("block_kinds.json")


@cache
def block_kinds() -> tuple[dict[str, Any], ...]:
    return tuple(load(BLOCK_KINDS_FILE)["kinds"])


def kind_pattern(name: str, *extra: str) -> str:
    kind = next(kind for kind in block_kinds() if kind["name"] == name)
    return alternation(spelled([*kind["words"], *extra], marked=True))


def insertable_kinds() -> tuple[str, ...]:
    return tuple(kind["name"] for kind in block_kinds() if kind["insert"])


def enabled_types() -> tuple[str, ...]:
    return tuple(dict.fromkeys(kind["type"] for kind in block_kinds() if kind["enabled"]))


def shape_of(name: str) -> str:
    return next(kind["shape"] for kind in block_kinds() if kind["name"] == name)


def text_types() -> frozenset[str]:
    return frozenset(kind["type"] for kind in block_kinds() if kind["enabled"] and kind["shape"] != "none")


def label_kinds() -> tuple[str, ...]:
    return tuple(kind["name"] for kind in block_kinds() if kind["insert"] and kind["label"])
