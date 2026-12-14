from __future__ import annotations

import math
from pathlib import Path

from tools.verify_definitions import (
    _count_items,
    _find_by_nickname,
    _measure,
    _runtime_errors,
    _string_value,
    verify_definition,
)


def _solve(doc):
    doc.NewSolution(True)
    errors = _runtime_errors(doc)
    if errors:
        raise AssertionError("Solver errors: " + "; ".join(errors))
    error = _string_value(doc, "PREP Error")
    if error:
        raise AssertionError("Preparation error: " + error)


def _slider(control):
    return float(str(control.Slider.Value))


def _select(value_list, index):
    value_list.SelectItem(index)


def _rectangle_at(x0, y0, width, height, units):
    import Rhino
    from Grasshopper.Kernel.Types import GH_Curve

    points = [
        Rhino.Geometry.Point3d(x0 * units, y0 * units, 0.0),
        Rhino.Geometry.Point3d(
            (x0 + width) * units, y0 * units, 0.0
        ),
        Rhino.Geometry.Point3d(
            (x0 + width) * units, (y0 + height) * units, 0.0
        ),
        Rhino.Geometry.Point3d(
            x0 * units, (y0 + height) * units, 0.0
        ),
        Rhino.Geometry.Point3d(x0 * units, y0 * units, 0.0),
    ]
    return GH_Curve(
        Rhino.Geometry.PolylineCurve(Rhino.Geometry.Polyline(points))
    )


def _set_curves(param, curves):
    import Grasshopper

    param.PersistentData.Clear()
    for curve in curves:
        param.PersistentData.Append(curve, Grasshopper.Kernel.Data.GH_Path(0))


def _notched_polyline(units):
    import Rhino

    points_mm = [
        (50, 50),
        (150, 50),
        (150, 100),
        (100, 100),
        (100, 150),
        (50, 150),
        (50, 50),
    ]
    points = [
        Rhino.Geometry.Point3d(x * units, y * units, 0.0)
        for x, y in points_mm
    ]
    curve = Rhino.Geometry.PolylineCurve(
        Rhino.Geometry.Polyline(points)
    )
    return curve, tuple(points_mm)


def _check_counts(doc, expected):
    for nickname, count in expected.items():
        actual = _count_items(_find_by_nickname(doc, nickname))
        if actual != count:
            raise AssertionError(
                f"{nickname}: expected {count}, got {actual}"
            )


def run_preparation_acceptance(
    path: Path, model_units_per_mm: float = 0.1
) -> dict:
    report = verify_definition(path, model_units_per_mm)
    doc = report["_doc"]
    mismatches = report.get("layout_mismatches", [])
    if mismatches:
        raise AssertionError(
            "Canonical layout drifted from the captured pivots: "
            + repr(mismatches[:5])
        )

    import Grasshopper

    canvas = Grasshopper.Instances.ActiveCanvas
    previous = canvas.Document
    canvas.Document = doc
    try:
        preparation = report["sheet_preparation"]
        if preparation["error"]:
            raise AssertionError(
                "Default preparation error: " + preparation["error"]
            )
        material_report = report["material_profiles"]["report"]
        for forbidden in ("Note:", "Not universal", "experimental"):
            if forbidden.lower() in material_report.lower():
                raise AssertionError(
                    "Material profile notes must not be present: "
                    + material_report
                )
        two_sided = report["two_sided"]
        if two_sided["error"]:
            raise AssertionError(
                "Default two-sided error: " + two_sided["error"]
            )
        if two_sided["frontCutCount"] != 5 or two_sided["backCutCount"] != 5:
            raise AssertionError(
                "Expected two borders plus three registration cut shapes per side"
            )
        if (
            two_sided["frontRegistrationCount"] != 3
            or two_sided["backRegistrationCount"] != 3
        ):
            raise AssertionError("Expected three registration marks per side")
        if (
            two_sided["frontMountainCount"] <= 0
            or two_sided["backValleyCount"] <= 0
        ):
            raise AssertionError("Two-sided score geometry is empty")

        from tools.rhino_two_sided import _polygon as two_sided_polygon

        notched, expected_points = _notched_polyline(model_units_per_mm)
        if (
            two_sided_polygon(notched, 64, model_units_per_mm)
            != expected_points[:-1]
        ):
            raise AssertionError(
                "Two-sided processing lost exact polyline vertices"
            )

        import Rhino

        circle = Rhino.Geometry.Circle(
            Rhino.Geometry.Point3d(0, 0, 0),
            50 * model_units_per_mm,
        ).ToNurbsCurve()
        if len(two_sided_polygon(circle, 64, model_units_per_mm)) < 32:
            raise AssertionError("Two-sided processing rejected a circle")

        expected_bounds = {
            "SHEET Outline": [650, 350, 1250, 650],
            "MASTER Material": [650, 350, 950, 650],
            "FRONT Material": [0, 0, 300, 300],
            "BACK Material": [650, 0, 950, 300],
        }
        for nickname, expected in expected_bounds.items():
            actual = _measure(
                _find_by_nickname(doc, nickname), model_units_per_mm
            )["boundsMm"]
            if any(
                abs(actual[index] - expected[index]) > 1.0
                for index in range(4)
            ):
                raise AssertionError(
                    f"{nickname} is not in the 2x2 layout: {actual}"
                )

        from System import Decimal

        two_width = _find_by_nickname(doc, "TWO Bed Width mm")
        two_height = _find_by_nickname(doc, "TWO Bed Height mm")
        view_gap = _find_by_nickname(doc, "BACK View Gap mm")
        original_bed = (
            two_width.Slider.Value,
            two_height.Slider.Value,
            view_gap.Slider.Value,
        )
        two_width.Slider.Value = Decimal.Parse("700")
        two_height.Slider.Value = Decimal.Parse("400")
        view_gap.Slider.Value = Decimal.Parse("60")
        _solve(doc)
        two_sided_error = _string_value(doc, "TWO-SIDED Error")
        if two_sided_error:
            raise AssertionError(
                "Non-default bed two-sided error: " + two_sided_error
            )
        resized_bounds = {
            "SHEET Outline": [760, 460, 1360, 760],
            "MASTER Material": [760, 460, 1060, 760],
            "FRONT Material": [0, 0, 300, 300],
            "BACK Material": [760, 0, 1060, 300],
        }
        for nickname, expected in resized_bounds.items():
            actual = _measure(
                _find_by_nickname(doc, nickname), model_units_per_mm
            )["boundsMm"]
            if any(
                abs(actual[index] - expected[index]) > 1.0
                for index in range(4)
            ):
                raise AssertionError(
                    f"{nickname} did not reflow for a 700x400 bed: {actual}"
                )
        two_width.Slider.Value, two_height.Slider.Value, view_gap.Slider.Value = original_bed
        _solve(doc)

        defaults = {
            "Sheet Width mm": 600,
            "Sheet Height mm": 300,
            "Grid Spacing mm": 100,
            "Grid Major Every": 5,
            "Grid Margin mm": 10,
            "Registration Size mm": 10,
            "Registration Inset mm": 15,
            "Sequence Start": 1,
            "Score Stroke mm": 0.2,
        }
        for nickname, expected in defaults.items():
            actual = _slider(_find_by_nickname(doc, nickname))
            if not math.isclose(actual, expected, abs_tol=1e-9):
                raise AssertionError(
                    f"{nickname}: expected default {expected}, got {actual}"
                )

        _check_counts(
            doc,
            {
                "SHEET Outline": 1,
                "GRID Minor": 7,
                "GRID Major": 1,
                "REGISTRATION Marks": 6,
                "REGISTRATION Points": 3,
                "FOLD IDs": 58,
                "SEQUENCE Labels": 0,
                "FABRICATION M": 236,
                "FABRICATION V": 116,
            },
        )
        stroke_end = str(
            _find_by_nickname(
                doc, "Score Stroke End"
            ).FirstSelectedItem.Name
        )
        if stroke_end != "None":
            raise AssertionError(
                f"Default score stroke end is {stroke_end}"
            )
        report_text = _string_value(doc, "PREP Report")
        two_sided_text = _string_value(doc, "TWO-SIDED Report")
        if "Score stroke: 0.20 mm / none" not in two_sided_text:
            raise AssertionError(
                "Two-sided report missing score stroke defaults\n"
                + two_sided_text
            )
        for expected in (
            "Fold IDs: 58 (40 M, 18 V)",
            "Registration: three-point / corner-l",
            "Label: Fold ID",
        ):
            if expected not in report_text:
                raise AssertionError(
                    f"Default report missing: {expected}\n{report_text}"
                )
        for forbidden in (
            "Sections:",
            "Section gap:",
            "Empty sections:",
            "Crease source:",
            "Fold ID mode:",
        ):
            if forbidden in report_text:
                raise AssertionError(
                    f"Section-era report line remains: {forbidden}\n{report_text}"
                )

        registration_style = _find_by_nickname(doc, "Registration")
        _select(registration_style, 1)
        _solve(doc)
        cross_text = _string_value(doc, "PREP Report")
        if "Registration: three-point / cross" not in cross_text:
            raise AssertionError(
                "Registration did not update to Cross\n" + cross_text
            )
        _select(registration_style, 3)
        _solve(doc)
        none_text = _string_value(doc, "PREP Report")
        if "Registration: off" not in none_text:
            raise AssertionError(
                "Registration None did not turn registration off\n"
                + none_text
            )
        none_registration_count = _count_items(
            _find_by_nickname(doc, "FRONT Registration")
        )
        none_cut_count = _count_items(
            _find_by_nickname(doc, "FRONT Cut")
        )
        if none_registration_count != 0:
            raise AssertionError(
                "Registration None still produced marks: "
                f"{none_registration_count}"
            )
        if none_cut_count != 2:
            raise AssertionError(
                f"Registration None cut count expected 2, got {none_cut_count}"
            )
        _select(registration_style, 0)
        _solve(doc)

        sequence_mode = _find_by_nickname(doc, "Label")
        _select(sequence_mode, 1)
        _solve(doc)
        sequence_count = _count_items(
            _find_by_nickname(doc, "SEQUENCE Labels")
        )
        fold_id_count = _count_items(
            _find_by_nickname(doc, "FOLD IDs")
        )
        if sequence_count <= 0:
            raise AssertionError("Sequence mode produced no labels")
        if fold_id_count != 0:
            raise AssertionError(
                "Sequence mode must hide fold IDs, got "
                f"{fold_id_count}"
            )
        _select(sequence_mode, 2)
        _solve(doc)
        none_label_count = _count_items(
            _find_by_nickname(doc, "FOLD IDs")
        ) + _count_items(
            _find_by_nickname(doc, "SEQUENCE Labels")
        )
        none_label_report = _string_value(doc, "PREP Report")
        if none_label_count != 0:
            raise AssertionError(
                "Label None still produced labels: "
                f"{none_label_count}"
            )
        if "Label: None" not in none_label_report:
            raise AssertionError(
                "Label None is missing from the report\n"
                + none_label_report
            )
        _select(sequence_mode, 0)
        _solve(doc)

        from System import Decimal

        _set_curves(
            _find_by_nickname(doc, "NEST Material"),
            [_rectangle_at(0, 0, 300, 300, model_units_per_mm)],
        )
        _set_curves(
            _find_by_nickname(doc, "NEST Borders"),
            [_rectangle_at(50, 50, 200, 200, model_units_per_mm)],
        )
        _select(_find_by_nickname(doc, "Pattern"), 3)
        target = _find_by_nickname(doc, "Target Size mm")
        target.Slider.Value = Decimal.Parse("64")
        _solve(doc)
        length_64 = _measure(
            _find_by_nickname(doc, "MASTER M"),
            model_units_per_mm,
        )["lengthMm"]
        target.Slider.Value = Decimal.Parse("128")
        _solve(doc)
        length_128 = _measure(
            _find_by_nickname(doc, "MASTER M"),
            model_units_per_mm,
        )["lengthMm"]
        if length_64 <= 0 or length_128 >= length_64 * 0.75:
            raise AssertionError(
                "Target Size did not rescale the tiled pattern: "
                f"64={length_64}, 128={length_128}"
            )

    finally:
        canvas.Document = previous

    return {
        "status": "pass",
        "sheetPreparation": {
            "defaultReport": report_text,
            "crossRegistrationReport": cross_text,
            "defaultSheetMm": [600, 300],
            "defaultFoldIds": 58,
            "defaultSequenceLabels": 0,
            "foldOrderSequenceLabels": sequence_count,
            "noneLabelReport": none_label_report,
            "noneLabelCount": none_label_count,
            "noneRegistrationReport": none_text,
            "noneRegistrationCount": none_registration_count,
            "noneCutCount": none_cut_count,
            "layoutMismatches": mismatches,
        },
        "twoSided": two_sided,
        "polylineVerticesExact": True,
        "circleCurveSupported": True,
        "twoByTwoLayout": True,
        "nonDefaultBedLayout": True,
        "patternScalesWithTargetSize": True,
        "verification": {
            "groups": report["groups"],
            "solverErrors": report["solver_errors"],
            "hasCrane": report["has_crane"],
            "defaults": report["defaults"],
            "sequenceOptions": report["sequence_options"],
            "registrationOptions": report["registration_options"],
        },
    }
