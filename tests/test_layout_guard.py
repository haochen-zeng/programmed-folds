from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.verify_definitions import layout_mismatches


class FakeType:
    def __init__(self, name):
        self.Name = name


class FakeObject:
    def __init__(self, nick, type_name, x, y):
        self.NickName = nick
        self._type = FakeType(type_name)
        self.Attributes = SimpleNamespace(
            Pivot=SimpleNamespace(X=x, Y=y)
        )

    def GetType(self):
        return self._type


class FakeDocument:
    def __init__(self, objects):
        self.Objects = objects


class LayoutGuardTests(unittest.TestCase):
    entries = [
        {"nick": "Panel", "type": "GH_Panel", "x": 10.0, "y": 20.0},
        {"nick": "Slider", "type": "GH_NumberSlider", "x": 30.0, "y": 40.0},
    ]

    def test_matching_pivots_pass(self):
        doc = FakeDocument(
            [FakeObject("Panel", "GH_Panel", 10.0, 20.0)]
        )
        with patch(
            "tools.verify_definitions.load_entries",
            return_value=self.entries,
        ):
            self.assertEqual(layout_mismatches(doc), [])

    def test_shifted_pivot_is_reported(self):
        doc = FakeDocument(
            [FakeObject("Panel", "GH_Panel", 11.0, 20.0)]
        )
        with patch(
            "tools.verify_definitions.load_entries",
            return_value=self.entries,
        ):
            mismatches = layout_mismatches(doc)
        self.assertEqual(len(mismatches), 1)
        self.assertEqual(mismatches[0]["nick"], "Panel")
        self.assertEqual(mismatches[0]["expected"], [10.0, 20.0])
        self.assertEqual(mismatches[0]["actual"], [11.0, 20.0])

    def test_unmatched_and_group_objects_are_ignored(self):
        doc = FakeDocument(
            [
                FakeObject("New Control", "GH_NumberSlider", 0.0, 0.0),
                FakeObject("USER SETTINGS", "GH_Group", 0.0, 0.0),
            ]
        )
        with patch(
            "tools.verify_definitions.load_entries",
            return_value=self.entries,
        ):
            self.assertEqual(layout_mismatches(doc), [])


if __name__ == "__main__":
    unittest.main()
