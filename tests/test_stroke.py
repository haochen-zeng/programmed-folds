import unittest

from tools.stroke import stroke_polygon, stroke_segments


class StrokeTests(unittest.TestCase):
    def test_zero_width_returns_no_outline(self):
        self.assertEqual(stroke_polygon(((0, 0), (10, 0)), 0, "square"), [])
        self.assertEqual(stroke_segments([((0, 0), (10, 0))], 0, "round"), [])

    def test_square_stroke_extends_half_width_past_ends(self):
        polygon = stroke_polygon(((0, 0), (10, 0)), 2, "square")
        self.assertEqual(len(polygon), 4)
        xs = [point[0] for point in polygon]
        ys = [point[1] for point in polygon]
        self.assertAlmostEqual(min(xs), -1)
        self.assertAlmostEqual(max(xs), 11)
        self.assertAlmostEqual(min(ys), -1)
        self.assertAlmostEqual(max(ys), 1)

    def test_none_stroke_keeps_original_length(self):
        polygon = stroke_polygon(((0, 0), (10, 0)), 2, "none")
        xs = [point[0] for point in polygon]
        ys = [point[1] for point in polygon]
        self.assertAlmostEqual(min(xs), 0)
        self.assertAlmostEqual(max(xs), 10)
        self.assertAlmostEqual(min(ys), -1)
        self.assertAlmostEqual(max(ys), 1)

    def test_round_stroke_has_caps(self):
        polygon = stroke_polygon(
            ((0, 0), (10, 0)), 2, "round", arc_segments=8
        )
        self.assertEqual(len(polygon), 18)
        xs = [point[0] for point in polygon]
        ys = [point[1] for point in polygon]
        self.assertAlmostEqual(min(xs), -1)
        self.assertAlmostEqual(max(xs), 11)
        self.assertAlmostEqual(min(ys), -1)
        self.assertAlmostEqual(max(ys), 1)

    def test_vertical_segment_stroke(self):
        polygon = stroke_polygon(((0, 0), (0, 10)), 2, "square")
        xs = [point[0] for point in polygon]
        ys = [point[1] for point in polygon]
        self.assertAlmostEqual(min(xs), -1)
        self.assertAlmostEqual(max(xs), 1)
        self.assertAlmostEqual(min(ys), -1)
        self.assertAlmostEqual(max(ys), 11)

    def test_unknown_style_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "stroke end style"):
            stroke_polygon(((0, 0), (1, 0)), 1, "unknown")

    def test_negative_width_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "negative"):
            stroke_polygon(((0, 0), (1, 0)), -1, "round")

    def test_zero_length_segment_has_no_outline(self):
        self.assertEqual(stroke_polygon(((1, 1), (1, 1)), 2, "round"), [])

    def test_stroke_segments_drops_empty_segments(self):
        polygons = stroke_segments(
            [((0, 0), (10, 0)), ((1, 1), (1, 1))], 2, "square"
        )
        self.assertEqual(len(polygons), 1)


if __name__ == "__main__":
    unittest.main()
