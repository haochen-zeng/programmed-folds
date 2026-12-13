import math
import tempfile
import unittest
from pathlib import Path

from tools.paths import PATTERNS
from tools.svg_pattern_library import (
    Polyline,
    Rect,
    clip_polyline,
    parse_svg,
)

SOURCE_DIR = PATTERNS


class SvgParserTests(unittest.TestCase):
    def write_svg(self, contents: str) -> Path:
        handle = tempfile.NamedTemporaryFile(
            mode="w", suffix=".svg", delete=False, encoding="utf-8"
        )
        handle.write(contents)
        handle.close()
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        return Path(handle.name)

    def test_parses_multiple_subpaths_and_relative_commands(self):
        path = self.write_svg(
            '<svg width="20" height="10">'
            '<path stroke="black" d="M0 0L10 0M0 5h10V10z"/>'
            "</svg>"
        )
        document = parse_svg(path)

        self.assertEqual(document.width, 20)
        self.assertEqual(document.height, 10)
        self.assertEqual(len(document.paths), 1)
        self.assertEqual(document.paths[0].stroke, "black")
        self.assertEqual(len(document.paths[0].subpaths), 2)
        self.assertEqual(
            document.paths[0].subpaths[0].points,
            [(0.0, 0.0), (10.0, 0.0)],
        )
        self.assertFalse(document.paths[0].subpaths[0].closed)
        self.assertEqual(
            document.paths[0].subpaths[1].points,
            [(0.0, 5.0), (10.0, 5.0), (10.0, 10.0)],
        )
        self.assertTrue(document.paths[0].subpaths[1].closed)

    def test_yoshimura_has_sixteen_paths_and_closed_first_diamond(self):
        document = parse_svg(SOURCE_DIR / "yoshimura-m.svg")

        self.assertEqual(document.width, 80)
        self.assertEqual(document.height, 80)
        self.assertEqual(len(document.paths), 16)
        self.assertEqual(len(document.paths[0].subpaths), 1)
        self.assertTrue(document.paths[0].subpaths[0].closed)
        self.assertEqual(document.paths[0].stroke, "#FF0000")

    def test_rejects_unsupported_svg_command(self):
        path = self.write_svg(
            '<svg width="4" height="4">'
            '<path stroke="black" d="M0 0C1 1 2 2 3 3"/>'
            "</svg>"
        )
        with self.assertRaisesRegex(ValueError, "Unsupported SVG command: C"):
            parse_svg(path)


class ClippingTests(unittest.TestCase):
    def test_clips_crossing_line_into_one_segment(self):
        result = clip_polyline(
            [(-10.0, 5.0), (10.0, 5.0)], False, Rect(0.0, 0.0, 8.0, 8.0)
        )

        self.assertEqual(result, [Polyline([(0.0, 5.0), (8.0, 5.0)], False)])

    def test_clips_kresling_edge_into_two_runs(self):
        result = clip_polyline(
            [(90.0, 0.0), (60.0, 20.0), (90.0, 40.0), (60.0, 60.0), (90.0, 80.0)],
            False,
            Rect(0.0, 0.0, 80.0, 80.0),
        )

        self.assertEqual(len(result), 2)
        self.assertTrue(
            math.isclose(result[0].points[0][0], 80.0)
            and math.isclose(result[0].points[0][1], 20.0 / 3.0)
        )
        self.assertEqual(result[0].points[1], (60.0, 20.0))
        self.assertTrue(
            math.isclose(result[0].points[-1][0], 80.0)
            and math.isclose(result[0].points[-1][1], 100.0 / 3.0)
        )
        self.assertFalse(result[0].closed)
        self.assertTrue(
            math.isclose(result[1].points[0][0], 80.0)
            and math.isclose(result[1].points[0][1], 140.0 / 3.0)
        )
        self.assertEqual(result[1].points[1], (60.0, 60.0))
        self.assertTrue(
            math.isclose(result[1].points[-1][0], 80.0)
            and math.isclose(result[1].points[-1][1], 220.0 / 3.0)
        )
        self.assertFalse(result[1].closed)

    def test_keeps_wholly_inside_closed_polyline_closed(self):
        result = clip_polyline(
            [(1.0, 1.0), (3.0, 1.0), (3.0, 3.0), (1.0, 3.0)],
            True,
            Rect(0.0, 0.0, 8.0, 8.0),
        )

        self.assertEqual(
            result,
            [
                Polyline(
                    [(1.0, 1.0), (3.0, 1.0), (3.0, 3.0), (1.0, 3.0)],
                    True,
                )
            ],
        )


if __name__ == "__main__":
    unittest.main()
