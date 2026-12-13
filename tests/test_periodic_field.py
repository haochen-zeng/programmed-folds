import math
import unittest

from tools.paths import PATTERNS
from tools.periodic_field import (
    generate_rect_field,
    marker_segments,
    segment_intersection,
    trim_segments_by_circles,
    unique_intersection_centers,
)
from tools.svg_pattern_library import Rect, build_library, polyline_length

SOURCE_DIR = PATTERNS

LATTICE = {
    ("yoshimura", "M"): ((16.0, 0.0), (0.0, 16.0)),
    ("yoshimura", "V"): ((16.0, 0.0), (0.0, 8.0)),
    ("waterbomb", "M"): ((32.0, 0.0), (0.0, 16.0)),
    ("waterbomb", "V"): ((16.0, 0.0), (0.0, 8.0)),
    ("miura", "M"): ((32.0, 0.0), (0.0, 32.0)),
    ("miura", "V"): ((32.0, 0.0), (0.0, 32.0)),
    ("kresling", "M"): ((16.0, 0.0), (0.0, 32.0)),
    ("kresling", "V"): ((16.0, 0.0), (0.0, 32.0)),
}

EXPECTED_LENGTHS = {
    ("yoshimura", "M"): 724.0773439350247,
    ("yoshimura", "V"): 448.0,
    ("waterbomb", "M"): 724.0773439350247,
    ("waterbomb", "V"): 640.0,
    ("miura", "M"): 239.1083505593006,
    ("miura", "V"): 239.1083505593006,
    ("kresling", "M"): 478.2167011192336,
    ("kresling", "V"): 461.5105632593906,
}


class UnitLatticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = build_library(SOURCE_DIR)

    def test_each_marked_unit_reconstructs_verified_field_length(self):
        region = Rect(0.0, 0.0, 64.0, 64.0)
        for (name, stream), (u, v) in LATTICE.items():
            with self.subTest(name=name, stream=stream):
                record = self.library[name]
                markers = (
                    record.unit_mountain if stream == "M" else record.unit_valley
                )
                field = generate_rect_field(marker_segments(markers), u, v, region)
                total = sum(
                    math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in field
                )
                self.assertTrue(
                    math.isclose(
                        total, EXPECTED_LENGTHS[(name, stream)], abs_tol=1e-5
                    ),
                    f"{name} {stream}: {total}",
                )

    def test_generated_field_has_no_duplicate_collinear_spans(self):
        region = Rect(0.0, 0.0, 64.0, 64.0)
        record = self.library["miura"]
        field = generate_rect_field(
            marker_segments(record.unit_mountain), *LATTICE[("miura", "M")], region
        )
        keys = {
            tuple(
                sorted(
                    [
                        (round(a[0], 5), round(a[1], 5)),
                        (round(b[0], 5), round(b[1], 5)),
                    ]
                )
            )
            for a, b in field
        }
        self.assertEqual(len(keys), len(field))


class IntersectionTrimTests(unittest.TestCase):
    def test_horizontal_line_is_trimmed_by_circle(self):
        horizontal = ((-1.0, 0.0), (1.0, 0.0))
        trimmed = trim_segments_by_circles(
            [horizontal], [(0.0, 0.0)], radius=0.075
        )
        total = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in trimmed)
        self.assertTrue(math.isclose(total, 1.85, abs_tol=1e-9))

    def test_crossing_segments_create_one_shared_center(self):
        segments = [
            ((-1.0, 0.0), (1.0, 0.0)),
            ((0.0, -1.0), (0.0, 1.0)),
        ]
        self.assertIsNotNone(segment_intersection(*segments))
        centers = unique_intersection_centers(segments, tolerance=1e-7)
        self.assertEqual(len(centers), 1)
        self.assertTrue(math.isclose(centers[0][0], 0.0, abs_tol=1e-9))
        self.assertTrue(math.isclose(centers[0][1], 0.0, abs_tol=1e-9))

    def test_both_crossing_lines_receive_circular_voids(self):
        segments = [
            ((-1.0, 0.0), (1.0, 0.0)),
            ((0.0, -1.0), (0.0, 1.0)),
        ]
        centers = unique_intersection_centers(segments, tolerance=1e-7)
        trimmed = trim_segments_by_circles(segments, centers, radius=0.075)
        self.assertEqual(len(trimmed), 4)
        for a, b in trimmed:
            self.assertGreaterEqual(
                math.hypot((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0),
                0.075 - 1e-6,
            )

    def test_non_intersecting_segments_are_unchanged(self):
        segments = [
            ((-1.0, 0.0), (0.0, 0.0)),
            ((1.0, 0.0), (2.0, 0.0)),
        ]
        self.assertEqual(unique_intersection_centers(segments, 1e-7), [])
        self.assertEqual(
            trim_segments_by_circles(segments, [], radius=0.075), segments
        )


if __name__ == "__main__":
    unittest.main()
