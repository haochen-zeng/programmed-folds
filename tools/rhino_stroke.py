from __future__ import annotations

import math

import Rhino
from Rhino.Geometry import Point3d, PolylineCurve

try:
    from tools.stroke import stroke_segments
except ImportError:
    # Embedded in a Grasshopper script after the pure stroke module.
    pass


END_STYLES = {0: "none", 1: "square", 2: "round"}


def _flatten(value):
    if value is None:
        return []
    if hasattr(value, "AllData"):
        return list(value.AllData(True))
    if not isinstance(value, (str, bytes, Rhino.Geometry.GeometryBase)):
        try:
            output = []
            for item in value:
                output.extend(_flatten(item))
            return output
        except TypeError:
            pass
    return [value]


def _unwrap(value):
    if hasattr(value, "Value"):
        candidate = value.Value
        if candidate is not None:
            return candidate
    return value


def _scalar(value, default=None):
    values = _flatten(value)
    if not values:
        if default is not None:
            return default
        raise ValueError("Missing numeric input")
    return float(_unwrap(values[0]))


def _curves(value):
    output = []
    for item in _flatten(value):
        item = _unwrap(item)
        if isinstance(item, Rhino.Geometry.Curve):
            output.append(item)
    return output


def _curve_segments(value, units_per_mm):
    if units_per_mm <= 0:
        raise ValueError("Model units per mm must be positive")
    output = []
    for curve in _curves(value):
        points = []
        ok, polyline = curve.TryGetPolyline()
        if ok:
            if any(abs(point.Z) > 1e-6 for point in polyline):
                raise ValueError(
                    "Score source must lie on the world XY plane"
                )
            points = [(point.X, point.Y) for point in polyline]
        elif isinstance(curve, Rhino.Geometry.LineCurve):
            if (
                abs(curve.PointAtStart.Z) > 1e-6
                or abs(curve.PointAtEnd.Z) > 1e-6
            ):
                raise ValueError(
                    "Score source must lie on the world XY plane"
                )
            points = [
                (curve.PointAtStart.X, curve.PointAtStart.Y),
                (curve.PointAtEnd.X, curve.PointAtEnd.Y),
            ]
        else:
            raise ValueError(
                "Score source must contain line or polyline curves"
            )
        for start, end in zip(points, points[1:]):
            segment = (
                (start[0] / units_per_mm, start[1] / units_per_mm),
                (end[0] / units_per_mm, end[1] / units_per_mm),
            )
            if (
                math.hypot(
                    segment[1][0] - segment[0][0],
                    segment[1][1] - segment[0][1],
                )
                > 1e-9
            ):
                output.append(segment)
    return output


def _polygon_curves(polygons, units_per_mm):
    output = []
    for polygon in polygons:
        if len(polygon) < 3:
            continue
        points = [
            Point3d(point[0] * units_per_mm, point[1] * units_per_mm, 0.0)
            for point in polygon
        ]
        points.append(points[0])
        output.append(PolylineCurve(Rhino.Geometry.Polyline(points)))
    return output


def _clip_curves_to_boundary(curves, boundary, tolerance=1e-6):
    boundary_curves = _curves(boundary)
    if not boundary_curves:
        return curves
    boundary_curve = boundary_curves[0]
    output = []
    for curve in curves:
        try:
            pieces = Rhino.Geometry.Curve.CreateBooleanIntersection(
                curve, boundary_curve, tolerance
            )
        except Exception:
            pieces = None
        if pieces:
            for piece in pieces:
                if (
                    piece is not None
                    and piece.IsClosed
                    and piece.GetLength() > tolerance
                ):
                    output.append(piece)
        else:
            try:
                inside = boundary_curve.Contains(
                    curve.PointAtNormalizedLength(0.5),
                    Rhino.Geometry.Plane.WorldXY,
                    tolerance,
                )
            except Exception:
                inside = False
            if inside:
                output.append(curve)
    return output


def process_score_strokes(
    fabrication_m,
    fabrication_v,
    score_boundary,
    stroke_width_mm,
    stroke_end,
    units_per_mm,
    tolerance=1e-9,
):
    result = {
        "fabrication_m_stroke": [],
        "fabrication_v_stroke": [],
        "report": "",
        "error": "",
    }
    try:
        units = _scalar(units_per_mm)
        if units <= 0:
            raise ValueError("Model units per mm must be positive")
        width = _scalar(stroke_width_mm)
        if width < 0:
            raise ValueError("Score stroke width must not be negative")
        end_index = int(round(_scalar(stroke_end)))
        if end_index not in END_STYLES:
            raise ValueError(
                "Score stroke end must be 0 (none), 1 (square) or 2 (round)"
            )
        end_style = END_STYLES[end_index]
        if width <= 0:
            result["report"] = "Score stroke: off"
            return result
        m_segments = _curve_segments(fabrication_m, units)
        v_segments = _curve_segments(fabrication_v, units)
        m_polygons = stroke_segments(m_segments, width, end_style)
        v_polygons = stroke_segments(v_segments, width, end_style)
        m_curves = _polygon_curves(m_polygons, units)
        v_curves = _polygon_curves(v_polygons, units)
        result["fabrication_m_stroke"] = _clip_curves_to_boundary(
            m_curves, score_boundary, 1e-6
        )
        result["fabrication_v_stroke"] = _clip_curves_to_boundary(
            v_curves, score_boundary, 1e-6
        )
        result["report"] = (
            f"Score stroke: {width:.2f} mm / {end_style}; "
            f"Mountain strokes: {len(m_polygons)}; "
            f"Valley strokes: {len(v_polygons)}"
        )
    except Exception as error:
        result["error"] = str(error)
    return result
