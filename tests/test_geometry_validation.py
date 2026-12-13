import math
import unittest

from tools.geometry_validation import (
    analyze_intersections,
    close_spacing_pairs,
    minimum_spacing,
    split_segments,
    validate_segments,
)

SEG = lambda a, b: (a, b)


class IntersectionValidationTests(unittest.TestCase):
    def test_crossing_lines_are_split_and_analyzed(self):
        segments = [SEG((-1, 0), (1, 0)), SEG((0, -1), (0, 1))]
        pieces = split_segments(segments)
        self.assertEqual(len(pieces), 4)

        analysis = analyze_intersections(
            segments, max_lines=6, min_angle_degrees=30.0
        )
        self.assertEqual(analysis["intersectionCount"], 1)
        record = analysis["records"][0]
        self.assertEqual(record["valence"], 2)
        self.assertTrue(math.isclose(record["minimumAngleDegrees"], 90.0))
        self.assertEqual(analysis["tooManyCount"], 0)
        self.assertEqual(analysis["acuteCount"], 0)

    def test_acute_crossing_is_flagged(self):
        angle = math.radians(20.0)
        segments = [
            SEG((-1, 0), (1, 0)),
            SEG((0, 0), (math.cos(angle), math.sin(angle))),
        ]
        analysis = analyze_intersections(
            segments, max_lines=6, min_angle_degrees=30.0
        )
        self.assertEqual(analysis["acuteCount"], 1)
        self.assertTrue(
            math.isclose(
                analysis["records"][0]["minimumAngleDegrees"], 20.0
            )
        )

    def test_more_than_six_lines_is_flagged(self):
        segments = []
        for index in range(7):
            angle = math.radians(index * 20.0)
            segments.append(
                SEG(
                    (-math.cos(angle), -math.sin(angle)),
                    (math.cos(angle), math.sin(angle)),
                )
            )
        analysis = analyze_intersections(
            segments, max_lines=6, min_angle_degrees=30.0
        )
        self.assertEqual(analysis["intersectionCount"], 1)
        self.assertEqual(analysis["records"][0]["valence"], 7)
        self.assertEqual(analysis["tooManyCount"], 1)

    def test_shared_vertex_is_reported_once(self):
        segments = [
            SEG((0, 0), (2, 0)),
            SEG((0, 0), (0, 2)),
            SEG((0, 0), (-2, 0)),
            SEG((0, 0), (0, -2)),
        ]
        analysis = analyze_intersections(
            segments, max_lines=6, min_angle_degrees=30.0
        )
        self.assertEqual(analysis["intersectionCount"], 1)
        self.assertEqual(analysis["records"][0]["valence"], 4)


class SegmentAndSpacingValidationTests(unittest.TestCase):
    def test_short_and_long_segments_are_identified(self):
        segments = [SEG((0, 0), (2, 0)), SEG((0, 10), (35, 10))]
        result = validate_segments(
            segments,
            max_lines=6,
            min_angle_degrees=30.0,
            minimum_segment_length=5.0,
            maximum_segment_length=30.0,
            minimum_spacing=1.5,
            minimum_vertex_clearance=1.5,
        )
        self.assertEqual(len(result["shortSegments"]), 1)
        self.assertEqual(len(result["longSegments"]), 1)

    def test_parallel_lines_below_spacing_are_flagged(self):
        segments = [
            SEG((-5, 0), (5, 0)),
            SEG((-5, 1), (5, 1)),
        ]
        pairs = close_spacing_pairs(segments, minimum_spacing=1.5)
        self.assertEqual(len(pairs), 1)
        self.assertTrue(math.isclose(pairs[0][2], 1.0))

    def test_lines_outside_spacing_threshold_are_ignored(self):
        segments = [
            SEG((-5, 0), (5, 0)),
            SEG((-5, 2), (5, 2)),
        ]
        self.assertEqual(
            close_spacing_pairs(segments, minimum_spacing=1.5), []
        )
        self.assertTrue(math.isclose(minimum_spacing(segments), 2.0))

    def test_vertex_clearance_detects_near_nonparticipating_line(self):
        segments = [
            SEG((-2, 0), (2, 0)),
            SEG((0, -2), (0, 2)),
            SEG((0.2, 0.8), (2.0, 0.8)),
        ]
        result = validate_segments(
            segments,
            max_lines=6,
            min_angle_degrees=30.0,
            minimum_segment_length=5.0,
            maximum_segment_length=30.0,
            minimum_spacing=1.5,
            minimum_vertex_clearance=1.5,
        )
        self.assertEqual(result["vertexClearanceCount"], 1)
        self.assertTrue(
            math.isclose(
                result["minimumVertexClearance"], math.hypot(0.2, 0.8)
            )
        )

    def test_exclusion_circle_hides_intentional_void_gap(self):
        segments = [
            SEG((-2, 0), (-0.075, 0)),
            SEG((0.075, 0), (2, 0)),
        ]
        baseline = close_spacing_pairs(segments, minimum_spacing=1.5)
        self.assertEqual(len(baseline), 1)
        self.assertTrue(math.isclose(baseline[0][2], 0.15))
        self.assertEqual(
            close_spacing_pairs(
                segments,
                minimum_spacing=1.5,
                exclusion_centers=[(0.0, 0.0)],
                exclusion_radius=0.075,
            ),
            [],
        )

    def test_intersection_analysis_can_use_connected_source(self):
        fabrication_segments = [
            SEG((-2, 0), (-0.1, 0)),
            SEG((0.1, 0), (2, 0)),
        ]
        master_segments = [
            SEG((-2, 0), (2, 0)),
            SEG((0, -2), (0, 2)),
        ]
        result = validate_segments(
            fabrication_segments,
            max_lines=6,
            min_angle_degrees=30.0,
            minimum_segment_length=5.0,
            maximum_segment_length=30.0,
            minimum_spacing=1.5,
            minimum_vertex_clearance=1.5,
            analysis_segments=master_segments,
        )
        self.assertEqual(result["intersectionCount"], 1)

    def test_trimmed_ends_on_boundary_are_not_spacing_violations(self):
        boundary = [SEG((0, -5), (0, 5))]
        segments = [
            SEG((0.0, 0.1), (1.0, 1.1)),
            SEG((0.0, -0.1), (1.0, -1.1)),
        ]
        baseline = close_spacing_pairs(segments, minimum_spacing=1.5)
        self.assertEqual(len(baseline), 1)
        self.assertTrue(math.isclose(baseline[0][2], 0.2))
        self.assertEqual(
            close_spacing_pairs(
                segments,
                minimum_spacing=1.5,
                exclusion_boundaries=boundary,
            ),
            [],
        )

    def test_parallel_creases_on_boundary_are_still_measured(self):
        boundary = [SEG((0, -5), (0, 5))]
        segments = [
            SEG((0.0, 0.0), (1.0, 0.0)),
            SEG((0.0, 0.2), (1.0, 0.2)),
        ]
        self.assertEqual(
            len(
                close_spacing_pairs(
                    segments,
                    minimum_spacing=1.5,
                    exclusion_boundaries=boundary,
                )
            ),
            1,
        )

    def test_interior_approach_near_boundary_is_still_measured(self):
        boundary = [SEG((-5, 0), (5, 0))]
        segments = [
            SEG((-1.0, 0.5), (1.0, 0.5)),
            SEG((-1.0, 0.7), (1.0, 0.7)),
        ]
        pairs = close_spacing_pairs(
            segments,
            minimum_spacing=1.5,
            exclusion_boundaries=boundary,
        )
        self.assertEqual(len(pairs), 1)

    def test_parallel_pair_near_one_void_is_still_flagged(self):
        segments = [
            SEG((0.0, 0.0), (1.0, 0.0)),
            SEG((0.5, 0.2), (1.5, 0.2)),
        ]
        kwargs = dict(
            minimum_spacing=1.5,
            exclusion_centers=[(0.5, 0.2)],
            exclusion_radius=0.05,
        )
        self.assertEqual(len(close_spacing_pairs(segments, **kwargs)), 1)
        self.assertEqual(
            len(close_spacing_pairs(list(reversed(segments)), **kwargs)), 1
        )

    def test_validation_does_not_mutate_input_segments(self):
        segments = [SEG((-1, 0), (1, 0)), SEG((0, -1), (0, 1))]
        snapshot = list(segments)
        validate_segments(
            segments,
            max_lines=6,
            min_angle_degrees=30.0,
            minimum_segment_length=5.0,
            maximum_segment_length=30.0,
            minimum_spacing=1.5,
            minimum_vertex_clearance=1.5,
        )
        self.assertEqual(segments, snapshot)


if __name__ == "__main__":
    unittest.main()
