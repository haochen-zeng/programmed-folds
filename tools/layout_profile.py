from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

DEFAULT_LAYOUT_PATH = Path(__file__).with_name("repositioned_layout.json")


def load_entries(path: Path | None = None) -> list[dict]:
    """Load a captured layout, or return an empty list when absent."""
    layout_path = Path(path) if path is not None else DEFAULT_LAYOUT_PATH
    if not layout_path.exists():
        return []
    data = json.loads(layout_path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("objects", [])
    if not isinstance(data, list):
        return []
    entries = []
    for item in data:
        try:
            entries.append(
                {
                    "nick": str(item["nick"]),
                    "type": str(item["type"]),
                    "x": float(item["x"]),
                    "y": float(item["y"]),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue
    return entries


def apply_entries(objects, entries, key_fn, set_pivot) -> int:
    """Place objects by nickname/type and occurrence order.

    Entries are grouped by key so repeated nicknames keep their captured
    order. Objects without a matching entry are left where they are.
    """
    positions = defaultdict(list)
    for entry in entries:
        positions[(entry["nick"], entry["type"])].append(
            (entry["x"], entry["y"])
        )
    seen = defaultdict(int)
    applied = 0
    for obj in objects:
        key = key_fn(obj)
        index = seen[key]
        candidates = positions.get(key)
        if candidates and index < len(candidates):
            x, y = candidates[index]
            set_pivot(obj, x, y)
            applied += 1
        seen[key] += 1
    return applied
