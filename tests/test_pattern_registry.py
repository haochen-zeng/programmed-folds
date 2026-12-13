import math
import unittest

from tools.paths import PATTERNS
from tools.svg_pattern_library import build_library, library_report

SOURCE_DIR = PATTERNS

EXPECTED = {
    "yoshimura": dict(
        m=16,
        v=7,
        m_len=724.0773439350247,
        v_len=448.0,
        unit_m=1,
        unit_v=1,
    ),
    "waterbomb": dict(
        m=24,
        v=10,
        m_len=724.0773439350247,
        v_len=640.0,
        unit_m=3,
        unit_v=1,
    ),
    "miura": dict(
        m=12,
        v=15,
        m_len=239.1083505593006,
        v_len=239.1083505593006,
        unit_m=3,
        unit_v=3,
    ),
    "kresling": dict(
        m=7,
        v=8,
        m_len=478.2167011192336,
        v_len=461.5105632593906,
        unit_m=2,
        unit_v=1,
    ),
}


class PatternRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = build_library(SOURCE_DIR)

    def test_all_families_have_expected_counts_lengths_and_bounds(self):
        self.assertEqual(
            list(self.library), ["yoshimura", "waterbomb", "miura", "kresling"]
        )
        for pattern_id, expected in EXPECTED.items():
            with self.subTest(pattern_id=pattern_id):
                record = self.library[pattern_id]
                report = library_report(record)
                self.assertEqual(report["mountainCount"], expected["m"])
                self.assertEqual(report["valleyCount"], expected["v"])
                self.assertTrue(
                    math.isclose(
                        report["mountainLengthMm"], expected["m_len"], abs_tol=1e-8
                    )
                )
                self.assertTrue(
                    math.isclose(
                        report["valleyLengthMm"], expected["v_len"], abs_tol=1e-8
                    )
                )

                self.assertEqual(
                    record.boundary.points,
                    [(0.0, 0.0), (64.0, 0.0), (64.0, 64.0), (0.0, 64.0)],
                )
                self.assertTrue(record.boundary.closed)
                self.assertEqual(report["widthMm"], 64.0)
                self.assertEqual(report["heightMm"], 64.0)

    def test_full_tile_geometry_stays_inside_boundary(self):
        for pattern_id, record in self.library.items():
            with self.subTest(pattern_id=pattern_id):
                for polyline in record.mountain + record.valley:
                    for x, y in polyline.points:
                        self.assertGreaterEqual(x, -1e-7)
                        self.assertLessEqual(x, 64.0 + 1e-7)
                        self.assertGreaterEqual(y, -1e-7)
                        self.assertLessEqual(y, 64.0 + 1e-7)

    def test_unit_markers_retain_their_source_shape_and_stay_separate(self):
        for pattern_id, expected in EXPECTED.items():
            with self.subTest(pattern_id=pattern_id):
                record = self.library[pattern_id]
                self.assertEqual(len(record.unit_mountain), expected["unit_m"])
                self.assertEqual(len(record.unit_valley), expected["unit_v"])

        kresling = self.library["kresling"]
        self.assertEqual(
            kresling.unit_valley[0].points,
            [(24.0, 64.0), (0.0, 48.0), (24.0, 32.0)],
        )
        for polyline in kresling.valley:
            for x, y in polyline.points:
                self.assertGreaterEqual(x, 0.0)
                self.assertLessEqual(x, 64.0)
                self.assertGreaterEqual(y, 0.0)
                self.assertLessEqual(y, 64.0)

    def test_red_marker_only_paths_are_not_duplicated(self):
        self.assertEqual(library_report(self.library["miura"])["mountainCount"], 12)
        self.assertEqual(library_report(self.library["kresling"])["valleyCount"], 8)

    def test_unique_red_paths_are_included_exactly_once(self):
        self.assertEqual(library_report(self.library["yoshimura"])["mountainCount"], 16)
        self.assertEqual(library_report(self.library["waterbomb"])["mountainCount"], 24)

    def test_repeat_metadata_is_normalised_to_default_size(self):
        expected = {
            "yoshimura": (16.0, 16.0, (16.0, 0.0), (0.0, 16.0)),
            "waterbomb": (32.0, 16.0, (32.0, 0.0), (0.0, 16.0)),
            "miura": (32.0, 32.0, (32.0, 0.0), (0.0, 32.0)),
            "kresling": (16.0, 32.0, (16.0, 0.0), (0.0, 32.0)),
        }
        for pattern_id, values in expected.items():
            with self.subTest(pattern_id=pattern_id):
                record = self.library[pattern_id]
                self.assertEqual(
                    (
                        record.repeat_width,
                        record.repeat_height,
                        record.repeat_vector_a,
                        record.repeat_vector_b,
                    ),
                    values,
                )

    def test_target_size_scales_geometry_about_the_origin(self):
        half_size = build_library(SOURCE_DIR, target_size_mm=32.0)
        report = library_report(half_size["miura"])
        self.assertEqual(report["widthMm"], 32.0)
        self.assertEqual(report["heightMm"], 32.0)
        self.assertTrue(
            math.isclose(
                report["mountainLengthMm"],
                EXPECTED["miura"]["m_len"] / 2.0,
                abs_tol=1e-8,
            )
        )


if __name__ == "__main__":
    unittest.main()
