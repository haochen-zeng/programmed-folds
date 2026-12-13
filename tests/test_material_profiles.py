import json
import unittest

from tools.material_profiles import (
    DEFAULT_PROFILE_JSON,
    PROFILE_ORDER,
    format_profile,
    format_report,
    parse_profiles,
    select_profile,
)


class MaterialProfileTests(unittest.TestCase):
    def setUp(self):
        self.data = parse_profiles(DEFAULT_PROFILE_JSON)

    def test_experimental_values_are_stored(self):
        brass = select_profile(self.data, 0)
        self.assertTrue(brass.tested)
        self.assertEqual(
            (brass.thickness_mm, brass.speed_pct, brass.power_pct, brass.frequency_pct, brass.passes),
            (0.2, 25.0, 100.0, 1.0, 5),
        )
        tin = select_profile(self.data, 1)
        self.assertEqual((tin.speed_pct, tin.passes), (5.0, 10))
        copper = select_profile(self.data, 2)
        self.assertEqual((copper.speed_pct, copper.passes), (25.0, 10))

    def test_untested_materials_have_no_machine_values(self):
        for index in (3, 4):
            profile = select_profile(self.data, index)
            self.assertFalse(profile.tested)
            self.assertIsNone(profile.speed_pct)
            self.assertIsNone(profile.power_pct)
            self.assertIsNone(profile.frequency_pct)
            self.assertIsNone(profile.passes)
            self.assertIsNone(profile.thickness_mm)
            self.assertIn("Not tested", format_profile(profile))

    def test_editing_json_updates_a_profile(self):
        raw = json.loads(DEFAULT_PROFILE_JSON)
        raw["profiles"]["brass"]["passes"] = 6
        data = parse_profiles(json.dumps(raw))
        self.assertEqual(select_profile(data, 0).passes, 6)

    def test_untested_profile_rejects_invented_values(self):
        raw = json.loads(DEFAULT_PROFILE_JSON)
        raw["profiles"]["aluminium"]["speed_pct"] = 50
        with self.assertRaisesRegex(ValueError, "undefined"):
            parse_profiles(json.dumps(raw))

    def test_invalid_json_is_reported(self):
        with self.assertRaisesRegex(ValueError, "valid JSON"):
            parse_profiles("{")

    def test_percentage_bounds_are_enforced(self):
        raw = json.loads(DEFAULT_PROFILE_JSON)
        raw["profiles"]["brass"]["power_pct"] = 120
        with self.assertRaisesRegex(ValueError, "between 0 and 100"):
            parse_profiles(json.dumps(raw))

    def test_report_lists_all_materials_without_notes(self):
        report = format_report(self.data, select_profile(self.data, 0))
        for label in ("Brass", "Tin", "Copper", "Mild steel", "Aluminium"):
            self.assertIn(label, report)
        self.assertNotIn("Note:", report)
        self.assertNotIn("Not universal", report)
        self.assertNotIn("experimental", report.lower())

    def test_profile_data_has_no_note_field(self):
        raw = json.loads(DEFAULT_PROFILE_JSON)
        self.assertNotIn("note", raw)
        self.assertNotIn("note", self.data)

    def test_profile_order_is_material_selector_order(self):
        self.assertEqual(
            PROFILE_ORDER,
            ("brass", "tin", "copper", "mild_steel", "aluminium"),
        )


if __name__ == "__main__":
    unittest.main()
