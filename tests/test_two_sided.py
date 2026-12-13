import unittest

from tools.two_sided import (
    build_two_sided,
    mirror_point,
    mirror_segments,
    place_registration,
)


def rect(x0, y0, x1, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


class TwoSidedTests(unittest.TestCase):
    def test_registration_is_outside_border(self):
        material = rect(0, 0, 300, 300)
        border = rect(0, 0, 120, 80)
        marks = place_registration(material, [border], 3.0, 5.0)
        self.assertEqual(len(marks), 3)
        for mark in marks:
            self.assertFalse(
                mark.center[0] <= 120
                and mark.center[0] >= 0
                and mark.center[1] <= 80
                and mark.center[1] >= 0
            )

    def test_registration_needs_waste(self):
        material = rect(0, 0, 100, 100)
        border = rect(0, 0, 100, 100)
        with self.assertRaisesRegex(ValueError, "waste room"):
            place_registration(material, [border], 3.0, 5.0)

    def test_registration_styles_change_mark_shape(self):
        material = rect(0, 0, 300, 300)
        border = rect(0, 0, 120, 80)
        circle = place_registration(
            material, [border], 3.0, 5.0, style="circle"
        )
        cross = place_registration(
            material, [border], 3.0, 5.0, style="cross"
        )
        corner = place_registration(
            material, [border], 3.0, 5.0, style="corner-l"
        )
        self.assertEqual(len(circle[0].shape), 24)
        self.assertEqual(len(cross[0].shape), 12)
        self.assertEqual(len(corner[0].shape), 6)

    def test_registration_none_disables_marks(self):
        material = rect(0, 0, 300, 300)
        border = rect(0, 0, 120, 80)
        self.assertEqual(
            place_registration(
                material, [border], 3.0, 5.0, style="none"
            ),
            [],
        )
        result = build_two_sided(
            material,
            [border],
            [((10, 10), (100, 10))],
            [((10, 20), (100, 20))],
            registration_style="none",
        )
        self.assertEqual(result.registration, [])
        self.assertEqual(len(result.front_cut), 1)
        self.assertIn("Registration: none", result.report)

    def test_registration_sets_change_mark_count(self):
        material = rect(0, 0, 300, 300)
        border = rect(0, 0, 120, 80)
        four = place_registration(
            material,
            [border],
            3.0,
            5.0,
            style="cross",
            mark_set="four-corner",
        )
        edges = place_registration(
            material,
            [border],
            3.0,
            5.0,
            style="circle",
            mark_set="edge-midpoints",
        )
        self.assertEqual(len(four), 4)
        self.assertEqual(len(edges), 4)

    def test_mirror_about_vertical_centre(self):
        self.assertEqual(mirror_point((10, 20), 150), (290, 20))
        self.assertEqual(mirror_point((10, 20), 150, 50), (340, 20))

    def test_mirror_segments(self):
        self.assertEqual(
            mirror_segments([((0, 0), (10, 10))], 5),
            [((10, 0), (0, 10))],
        )

    def test_two_sided_swaps_back_classification(self):
        material = rect(0, 0, 300, 300)
        border = rect(20, 20, 140, 100)
        result = build_two_sided(
            material,
            [border],
            [((30, 30), (100, 30))],
            [((30, 50), (100, 50))],
        )
        self.assertEqual(len(result.registration), 3)
        self.assertEqual(len(result.front_cut), 4)
        self.assertEqual(len(result.back_cut), 4)
        self.assertEqual(len(result.front_mountain), 1)
        self.assertEqual(len(result.back_valley), 1)
        self.assertEqual(len(result.front_valley), 1)
        self.assertEqual(len(result.back_mountain), 1)
        self.assertIn("Cut layer", result.report)

    def test_two_sided_uses_registration_style_and_set(self):
        material = rect(0, 0, 300, 300)
        border = rect(20, 20, 140, 100)
        result = build_two_sided(
            material,
            [border],
            [((30, 30), (100, 30))],
            [((30, 50), (100, 50))],
            registration_style="cross",
            registration_set="four-corner",
        )
        self.assertEqual(len(result.registration), 4)
        self.assertIn(
            "Registration: cross / four-corner", result.report
        )


if __name__ == "__main__":
    unittest.main()
