from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.layout_profile import apply_entries, load_entries


class FakeObject:
    def __init__(self, nick, type_name):
        self.nick = nick
        self.type_name = type_name
        self.position = None


class LayoutProfileTests(unittest.TestCase):
    def test_load_entries_accepts_wrapped_and_ignores_bad_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "layout.json"
            path.write_text(
                json.dumps(
                    {
                        "objects": [
                            {"nick": "A", "type": "Panel", "x": 1, "y": 2},
                            {"nick": "B", "type": "Slider"},
                            "not a row",
                        ]
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                load_entries(path),
                [{"nick": "A", "type": "Panel", "x": 1.0, "y": 2.0}],
            )

    def test_load_entries_missing_file_is_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(
                load_entries(Path(folder) / "missing.json"), []
            )

    def test_apply_entries_matches_repeated_keys_in_order(self):
        objects = [
            FakeObject("Swatch", "Swatch"),
            FakeObject("Panel", "Panel"),
            FakeObject("Swatch", "Swatch"),
        ]
        entries = [
            {"nick": "Swatch", "type": "Swatch", "x": 10, "y": 20},
            {"nick": "Panel", "type": "Panel", "x": 30, "y": 40},
            {"nick": "Swatch", "type": "Swatch", "x": 50, "y": 60},
        ]
        applied = apply_entries(
            objects,
            entries,
            key_fn=lambda obj: (obj.nick, obj.type_name),
            set_pivot=lambda obj, x, y: setattr(obj, "position", (x, y)),
        )
        self.assertEqual(applied, 3)
        self.assertEqual(objects[0].position, (10, 20))
        self.assertEqual(objects[1].position, (30, 40))
        self.assertEqual(objects[2].position, (50, 60))

    def test_apply_entries_leaves_unmatched_objects_alone(self):
        object_without_entry = FakeObject("Other", "Panel")
        object_without_entry.position = (7, 8)
        applied = apply_entries(
            [object_without_entry],
            [{"nick": "Panel", "type": "Panel", "x": 1, "y": 2}],
            key_fn=lambda obj: (obj.nick, obj.type_name),
            set_pivot=lambda obj, x, y: setattr(obj, "position", (x, y)),
        )
        self.assertEqual(applied, 0)
        self.assertEqual(object_without_entry.position, (7, 8))


if __name__ == "__main__":
    unittest.main()
