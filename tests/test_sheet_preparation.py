import math
import unittest

from tools.sheet_preparation import (
    PreparationSettings,
    assign_fold_ids,
    build_plan,
    fold_labels,
    grid_lines,
    preparation_report,
    registration_marks,
    sequence_labels,
    sheet_rect,
)


class SheetGeometryTests(unittest.TestCase):
    def test_sheet_rect_uses_origin(self):
        self.assertEqual(
            sheet_rect(600, 300, (10, 20)),
            (10.0, 20.0, 610.0, 320.0),
        )

    def test_grid_lines_major_every_five(self):
        grid = grid_lines((0, 0, 600, 300), 100, 10, 5)
        self.assertEqual(len(grid["minor"]), 7)
        self.assertEqual(len(grid["major"]), 1)

    def test_registration_styles_change_mark_shape(self):
        corner = registration_marks((0, 0, 600, 300), "corner-l", "three-point", 10, 15)
        cross = registration_marks((0, 0, 600, 300), "cross", "three-point", 10, 15)
        circle = registration_marks((0, 0, 600, 300), "circle", "three-point", 10, 15)
        self.assertEqual(len(corner), 3)
        self.assertEqual(len(cross), 3)
        self.assertEqual(len(circle), 3)
        self.assertNotEqual(corner[1].segments, cross[1].segments)
        self.assertNotEqual(cross[1].segments, circle[1].segments)
        self.assertEqual(len(circle[1].segments), 16)


class FoldIdTests(unittest.TestCase):
    def test_global_ids_are_unique_and_sorted(self):
        records = assign_fold_ids(
            [((0, 100), (100, 100)), ((0, 50), (100, 50))],
            [((50, 0), (50, 100))],
            "F",
        )
        self.assertEqual(
            [record.fold_id for record in records],
            ["FM0001", "FM0002", "FV0001"],
        )
        self.assertEqual(len({record.fold_id for record in records}), 3)

    def test_fold_labels_can_be_suppressed(self):
        records = assign_fold_ids([((0, 0), (1, 0))], [], "F")
        self.assertEqual(len(fold_labels(records, True)), 1)
        self.assertEqual(fold_labels(records, False), [])

    def test_sequence_off_and_fold(self):
        records = assign_fold_ids(
            [((0, 100), (10, 100)), ((0, 10), (10, 10))],
            [],
            "F",
        )
        self.assertEqual(sequence_labels(records, "off", 1), [])
        labels = sequence_labels(records, "fold", 1)
        self.assertEqual([text for text, _ in labels], ["1", "2"])
        self.assertNotEqual(labels[0][1], records[0].midpoint)
        self.assertLess(
            math.hypot(
                labels[0][1][0] - records[0].midpoint[0],
                labels[0][1][1] - records[0].midpoint[1],
            ),
            12.0,
        )

    def test_unknown_sequence_mode_is_rejected(self):
        records = assign_fold_ids([((0, 0), (1, 0))], [], "F")
        with self.assertRaisesRegex(ValueError, "sequence mode"):
            sequence_labels(records, "section", 1)

    def test_sequence_labels_stay_clear_of_fold_ids(self):
        records = assign_fold_ids(
            [((0, 0), (10, 0)), ((0, 1), (10, 1))],
            [],
            "F",
        )
        labels = sequence_labels(
            records,
            "fold",
            1,
            avoid_points=[record.midpoint for record in records],
            bounds=(0, 0, 100, 100),
            clearance=6.0,
        )
        for _, point in labels:
            distances = [
                math.hypot(
                    point[0] - record.midpoint[0],
                    point[1] - record.midpoint[1],
                )
                for record in records
            ]
            self.assertGreaterEqual(min(distances), 6.0 - 1e-9)


class PreparationReportTests(unittest.TestCase):
    def test_report_has_no_sections(self):
        records = assign_fold_ids([((0, 0), (10, 0))], [], "F")
        report = preparation_report(PreparationSettings(), records, [])
        self.assertIn("Fold IDs: 1 (1 M, 0 V)", report)
        self.assertNotIn("Sections:", report)
        self.assertNotIn("Section gap:", report)
        self.assertNotIn("Empty sections:", report)
        self.assertNotIn("Crease source:", report)


class PreparationPlanTests(unittest.TestCase):
    def test_default_plan_has_single_sheet_geometry(self):
        plan = build_plan(
            PreparationSettings(),
            [((10, 10), (100, 10))],
            [((10, 20), (100, 20))],
            [((10, 10), (100, 10))],
            [((10, 20), (100, 20))],
        )
        self.assertEqual(len(plan.sheet_boundary), 5)
        self.assertEqual(len(plan.grid_minor), 7)
        self.assertEqual(len(plan.grid_major), 1)
        self.assertEqual(len(plan.registration_marks), 3)
        self.assertEqual(len(plan.fold_records), 2)
        self.assertFalse(hasattr(plan, "section_boundaries"))
        self.assertFalse(hasattr(plan, "section_m"))

    def test_registration_style_changes_report(self):
        corner = build_plan(
            PreparationSettings(registration_style="corner-l"),
            [((0, 0), (10, 0))],
            [],
            [],
            [],
        )
        cross = build_plan(
            PreparationSettings(registration_style="cross"),
            [((0, 0), (10, 0))],
            [],
            [],
            [],
        )
        self.assertIn("corner-l", corner.report)
        self.assertIn("cross", cross.report)
        self.assertNotEqual(
            corner.registration_marks[1].segments,
            cross.registration_marks[1].segments,
        )

    def test_invalid_registration_style_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "registration style"):
            build_plan(
                PreparationSettings(registration_style="unknown"),
                [((0, 0), (1, 0))],
                [],
                [],
                [],
            )


if __name__ == "__main__":
    unittest.main()
