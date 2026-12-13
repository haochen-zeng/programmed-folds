from __future__ import annotations

import json
from pathlib import Path

from tools.verify_definitions import (
    _count_items,
    _find_by_nickname,
    _measure,
    _number_value,
    _runtime_errors,
    _string_value,
    verify_definition,
)


def _solve(doc):
    doc.NewSolution(True)
    errors = _runtime_errors(doc)
    if errors:
        raise AssertionError("Solver errors: " + "; ".join(errors))


def _rectangle(width, height, units):
    import Rhino
    from Grasshopper.Kernel.Types import GH_Curve

    points = [
        Rhino.Geometry.Point3d(0, 0, 0),
        Rhino.Geometry.Point3d(width * units, 0, 0),
        Rhino.Geometry.Point3d(width * units, height * units, 0),
        Rhino.Geometry.Point3d(0, height * units, 0),
        Rhino.Geometry.Point3d(0, 0, 0),
    ]
    return GH_Curve(
        Rhino.Geometry.PolylineCurve(Rhino.Geometry.Polyline(points))
    )


def _rectangle_at(x0, y0, width, height, units):
    import Rhino
    from Grasshopper.Kernel.Types import GH_Curve

    points = [
        Rhino.Geometry.Point3d(x0 * units, y0 * units, 0),
        Rhino.Geometry.Point3d((x0 + width) * units, y0 * units, 0),
        Rhino.Geometry.Point3d(
            (x0 + width) * units, (y0 + height) * units, 0
        ),
        Rhino.Geometry.Point3d(x0 * units, (y0 + height) * units, 0),
        Rhino.Geometry.Point3d(x0 * units, y0 * units, 0),
    ]
    return GH_Curve(
        Rhino.Geometry.PolylineCurve(Rhino.Geometry.Polyline(points))
    )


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
    return curve, points_mm


def _set_curve(param, curves):
    param.PersistentData.Clear()
    for curve in curves:
        param.PersistentData.Append(curve, __import__("Grasshopper").Kernel.Data.GH_Path(0))


def _status(doc):
    return {
        "placed": _number_value(doc, "NEST Placed Count"),
        "unplaced": _number_value(doc, "NEST Unplaced Count"),
        "utilization": _number_value(doc, "NEST Utilisation"),
        "report": _string_value(doc, "NEST Report"),
        "error": _string_value(doc, "NEST Error"),
    }


def run_nesting_acceptance(
    path: Path, model_units_per_mm: float = 0.1
) -> dict:
    report = verify_definition(path, model_units_per_mm)
    doc = report["_doc"]
    import Grasshopper

    canvas = Grasshopper.Instances.ActiveCanvas
    previous = canvas.Document
    canvas.Document = doc
    try:
        nesting = report["nesting"]
        if nesting is None:
            raise AssertionError("Nesting report is missing")
        if nesting["error"]:
            raise AssertionError("Default nesting error: " + nesting["error"])
        if nesting["placedCount"] != 2 or nesting["unplacedCount"] != 0:
            raise AssertionError(
                f"Expected default 2 placed / 0 unplaced, got {nesting}"
            )
        if nesting["materialCount"] != 1:
            raise AssertionError("Expected one material curve")
        if nesting["placedCurveCount"] != 2:
            raise AssertionError("Expected two placed border curves")
        if "Bed: 600.0 x 300.0 mm" not in nesting["report"]:
            raise AssertionError("Bed size missing from nesting report")
        if "Spacing: 1.50 mm" not in nesting["report"]:
            raise AssertionError("Spacing missing from nesting report")

        master_before = {
            "M": _measure(_find_by_nickname(doc, "MASTER M"), model_units_per_mm),
            "V": _measure(_find_by_nickname(doc, "MASTER V"), model_units_per_mm),
        }

        material = _find_by_nickname(doc, "NEST Material")
        default_material = _rectangle(300, 300, model_units_per_mm)
        _set_curve(material, [default_material])
        borders = _find_by_nickname(doc, "NEST Borders")
        default_borders = [
            _rectangle(120, 80, model_units_per_mm),
            _rectangle(60, 60, model_units_per_mm),
        ]
        _set_curve(borders, default_borders)
        _solve(doc)

        _set_curve(
            material, [_rectangle(200, 200, model_units_per_mm)]
        )
        _set_curve(
            borders, [_rectangle(300, 300, model_units_per_mm)]
        )
        _solve(doc)
        feedback = _status(doc)
        if feedback["placed"] != 0 or feedback["unplaced"] != 1:
            raise AssertionError(
                f"Expected one unplaced oversized border, got {feedback}"
            )
        if "Unplaced" not in feedback["report"]:
            raise AssertionError("Nesting report does not identify unplaced borders")

        cancel = _find_by_nickname(doc, "NEST Cancel")
        cancel.Value = True
        _solve(doc)
        cancelled = _status(doc)
        if cancelled["error"] != "Cancelled":
            raise AssertionError("Cancel did not report Cancelled")
        if cancelled["placed"] != 2:
            raise AssertionError("Cancel did not retain the last valid layout")
        if "retained" not in cancelled["report"]:
            raise AssertionError("Cancel report does not state the retained layout")
        cancel.Value = False

        _set_curve(material, [default_material])
        _set_curve(borders, default_borders)
        _solve(doc)
        restored = _status(doc)
        if restored["placed"] != 2 or restored["unplaced"] != 0:
            raise AssertionError("Default nesting was not restored")

        from tools.rhino_nesting import _polygon

        notched, expected_points = _notched_polyline(model_units_per_mm)
        polygon = _polygon(notched, 64, model_units_per_mm)
        if polygon != tuple(expected_points[:-1]):
            raise AssertionError(
                "Polyline nesting lost exact vertices: " + repr(polygon)
            )

        import Rhino

        circle = Rhino.Geometry.Circle(
            Rhino.Geometry.Point3d(0, 0, 0),
            50 * model_units_per_mm,
        ).ToNurbsCurve()
        circle_polygon = _polygon(circle, 64, model_units_per_mm)
        if len(circle_polygon) < 32:
            raise AssertionError(
                "Circle nesting polygon is too coarse: "
                + str(len(circle_polygon))
            )

        master_after = {
            "M": _measure(_find_by_nickname(doc, "MASTER M"), model_units_per_mm),
            "V": _measure(_find_by_nickname(doc, "MASTER V"), model_units_per_mm),
        }
        if master_before != master_after:
            raise AssertionError("Nesting altered MASTER geometry")

        _set_curve(
            material,
            [_rectangle_at(50, 350, 100, 100, model_units_per_mm)],
        )
        _set_curve(
            borders,
            [_rectangle_at(60, 360, 50, 50, model_units_per_mm)],
        )
        _solve(doc)
        off_bed = _status(doc)
        if off_bed["error"]:
            raise AssertionError(
                "Off-bed placement failed: " + off_bed["error"]
            )
        if off_bed["placed"] != 1 or off_bed["unplaced"] != 0:
            raise AssertionError(
                "Off-bed placement did not normalize: " + repr(off_bed)
            )
        normalized_bounds = _measure(
            _find_by_nickname(doc, "NEST Material Out"),
            model_units_per_mm,
        )["boundsMm"]
        for actual, expected in zip(
            normalized_bounds, (0.0, 0.0, 100.0, 100.0)
        ):
            if abs(actual - expected) > 1.0:
                raise AssertionError(
                    "Off-bed material was not normalized: "
                    + repr(normalized_bounds)
                )
    finally:
        canvas.Document = previous

    return {
        "component": "nesting",
        "status": "pass",
        "nesting": {
            "defaultPlaced": 2,
            "defaultUnplaced": 0,
            "defaultUtilizationPct": nesting["utilizationPct"],
            "bedMm": [600, 300],
            "spacingMm": 1.5,
            "rotationStepDeg": 15,
            "feedbackTested": True,
            "cancelTested": True,
            "materialCount": 1,
            "geometryUnchanged": True,
            "polylineVerticesExact": True,
            "circleCurveSupported": True,
            "offBedPlacementSupported": True,
        },
        "verification": {
            "groups": report["groups"],
            "solverErrors": report["solver_errors"],
            "hasCrane": report["has_crane"],
            "defaults": report["defaults"],
        },
    }
