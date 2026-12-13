import unittest

from tools.layout_math import compute_grid_layout


class GridLayoutTests(unittest.TestCase):
    def test_default_centered_three_by_three_layout(self):
        layout = compute_grid_layout(
            pattern_width=64.0,
            pattern_height=64.0,
            columns=3,
            rows=3,
            spacing_x=5.0,
            spacing_y=5.0,
            sheet_width=240.0,
            sheet_height=240.0,
            margin_x=10.0,
            margin_y=10.0,
            centre=True,
            manual_x=0.0,
            manual_y=0.0,
        )
        self.assertEqual(layout["columns"], 3)
        self.assertEqual(layout["rows"], 3)
        self.assertEqual(layout["pitch_x"], 69.0)
        self.assertEqual(layout["pitch_y"], 69.0)
        self.assertEqual(layout["grid_width"], 202.0)
        self.assertEqual(layout["grid_height"], 202.0)
        self.assertEqual(layout["offset_x"], 19.0)
        self.assertEqual(layout["offset_y"], 19.0)
        self.assertEqual(layout["grid_bounds"], [19.0, 19.0, 221.0, 221.0])
        self.assertTrue(layout["within_sheet"])
        self.assertTrue(layout["margins_respected"])

    def test_uncentered_layout_starts_at_margins(self):
        layout = compute_grid_layout(
            64.0, 64.0, 3, 3, 5.0, 5.0, 240.0, 240.0, 10.0, 10.0, False, 0.0, 0.0
        )
        self.assertEqual(layout["offset_x"], 10.0)
        self.assertEqual(layout["offset_y"], 10.0)

    def test_manual_offset_moves_the_grid(self):
        layout = compute_grid_layout(
            64.0, 64.0, 3, 3, 5.0, 5.0, 240.0, 240.0, 10.0, 10.0, True, 7.0, -3.0
        )
        self.assertEqual(layout["offset_x"], 26.0)
        self.assertEqual(layout["offset_y"], 16.0)

    def test_two_by_two_spacing_ten_layout(self):
        layout = compute_grid_layout(
            64.0, 64.0, 2, 2, 10.0, 10.0, 240.0, 240.0, 10.0, 10.0, True, 0.0, 0.0
        )
        self.assertEqual(layout["pitch_x"], 74.0)
        self.assertEqual(layout["grid_width"], 138.0)
        self.assertEqual(layout["offset_x"], 51.0)
        self.assertEqual(layout["grid_bounds"], [51.0, 51.0, 189.0, 189.0])

    def test_reports_out_of_sheet_layout_without_clipping(self):
        layout = compute_grid_layout(
            64.0, 64.0, 4, 4, 10.0, 10.0, 240.0, 240.0, 10.0, 10.0, False, 0.0, 0.0
        )
        self.assertFalse(layout["within_sheet"])
        self.assertFalse(layout["margins_respected"])
        self.assertEqual(layout["grid_bounds"], [10.0, 10.0, 296.0, 296.0])

    def test_margin_violation_inside_sheet_is_reported_separately(self):
        layout = compute_grid_layout(
            64.0, 64.0, 3, 3, 5.0, 5.0, 240.0, 240.0, 30.0, 30.0, False, 0.0, 0.0
        )
        self.assertTrue(layout["within_sheet"])
        self.assertFalse(layout["margins_respected"])
        self.assertEqual(layout["grid_bounds"], [30.0, 30.0, 232.0, 232.0])

    def test_invalid_counts_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "columns and rows"):
            compute_grid_layout(
                64.0, 64.0, 0, 3, 5.0, 5.0, 240.0, 240.0, 10.0, 10.0, True, 0.0, 0.0
            )


if __name__ == "__main__":
    unittest.main()
