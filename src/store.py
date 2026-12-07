"""Load/save data/items.json and apply retention rules.

Phase 1 stub — implemented in Phase 4.
"""

from __future__ import annotations

from pathlib import Path

from src.models import Item


def load_items(path: Path) -> list[Item]:
    """Load persisted items from JSON.

    Not implemented in Phase 1.
    """
    raise NotImplementedError("Persistence lands in Phase 4")


def save_items(path: Path, items: list[Item]) -> None:
    """Save items to JSON.

    Not implemented in Phase 1.
    """
    raise NotImplementedError("Persistence lands in Phase 4")
