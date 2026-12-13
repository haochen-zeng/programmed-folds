import unittest

from tools.nesting import (
    place_borders,
    point_in_polygon,
    polygon_area,
    polygon_from_points,
    rotate_polygon,
)


def rect(x0, y0, x1, y1):
    return polygon_from_points([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


class NestingTests(unittest.TestCase):
    def test_area_and_containment(self):
        square = rect(0, 0, 10, 10)
        self.assertEqual(polygon_area(square), 100)
        self.assertTrue(point_in_polygon((5, 5), square))
        self.assertFalse(point_in_polygon((15, 5), square))

    def test_two_rectangles_are_placed(self):
        material = rect(0, 0, 100, 100)
        result = place_borders(
            material,
            [rect(0, 0, 60, 40), rect(0, 0, 30, 30)],
            bed_width=600,
            bed_height=300,
            spacing=1.5,
            angle_step=90,
            grid_step=5,
        )
        self.assertEqual(len(result.placements), 2)
        self.assertEqual(result.unplaced, [])
        self.assertGreater(result.utilization, 0.3)

    def test_oversized_border_is_reported_unplaced(self):
        material = rect(0, 0, 100, 100)
        result = place_borders(
            material,
            [rect(0, 0, 150, 150)],
            bed_width=600,
            bed_height=300,
            spacing=1.5,
            angle_step=90,
            grid_step=5,
        )
        self.assertEqual(result.placements, [])
        self.assertEqual(result.unplaced, [0])
        self.assertIn("Unplaced", result.report)

    def test_rotation_can_make_a_border_fit(self):
        material = rect(0, 0, 40, 100)
        border = rect(0, 0, 90, 20)
        result = place_borders(
            material,
            [border],
            bed_width=600,
            bed_height=300,
            spacing=0.0,
            angle_step=90,
            grid_step=5,
        )
        self.assertEqual(len(result.placements), 1)
        self.assertEqual(result.placements[0].angle_degrees, 90.0)

    def test_material_must_fit_bed(self):
        material = rect(0, 0, 700, 100)
        with self.assertRaisesRegex(ValueError, "machine bed"):
            place_borders(
                material,
                [rect(0, 0, 20, 20)],
                bed_width=600,
                bed_height=300,
            )

    def test_cancel_returns_no_placements(self):
        result = place_borders(
            rect(0, 0, 100, 100),
            [rect(0, 0, 20, 20)],
            bed_width=600,
            bed_height=300,
            cancel=True,
        )
        self.assertEqual(result.placements, [])
        self.assertEqual(result.unplaced, [0])
        self.assertEqual(result.error, "Cancelled")

    def test_rotate_polygon_keeps_area(self):
        square = rect(0, 0, 10, 10)
        rotated = rotate_polygon(square, 45)
        self.assertAlmostEqual(polygon_area(rotated), 100.0, places=6)


if __name__ == "__main__":
    unittest.main()
