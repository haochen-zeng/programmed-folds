from __future__ import annotations

import math

import Rhino
from Rhino.Geometry import Point3d

try:
    from tools.geometry_validation import validate_segments
except ImportError:
    # Embedded in a Grasshopper script after the pure validation module.
    pass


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


def _curve_segments(curves):
    output = []
    for curve in curves:
        points = []
        ok, polyline = curve.TryGetPolyline()
        if ok:
            points = [(point.X, point.Y) for point in polyline]
        elif isinstance(curve, Rhino.Geometry.LineCurve):
            points = [
                (curve.PointAtStart.X, curve.PointAtStart.Y),
                (curve.PointAtEnd.X, curve.PointAtEnd.Y),
            ]
        else:
            raise ValueError("Validation source must contain line or polyline curves")
        for index in range(len(points) - 1):
            a = points[index]
            b = points[index + 1]
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9:
                output.append((a, b))
    return output


def _line_curves(segments):
    return [
        Rhino.Geometry.LineCurve(
            Point3d(segment[0][0], segment[0][1], 0.0),
            Point3d(segment[1][0], segment[1][1], 0.0),
        )
        for segment in segments
    ]


def _points(points):
    return [Point3d(point[0], point[1], 0.0) for point in points]


def _circle_exclusions(curves):
    centers = []
    radius = 0.0
    for curve in curves:
        bbox = curve.GetBoundingBox(True)
        center = (
            (bbox.Min.X + bbox.Max.X) * 0.5,
            (bbox.Min.Y + bbox.Max.Y) * 0.5,
        )
        centers.append(center)
        radius = max(radius, (bbox.Max.X - bbox.Min.X) * 0.5)
    return centers, radius


def process_validation(
    master_m,
    master_v,
    fabrication_m,
    fabrication_v,
    trim_circles,
    inset_boundary,
    source,
    max_lines,
    min_angle_degrees,
    minimum_segment_mm,
    maximum_segment_mm,
    minimum_spacing_mm,
    minimum_vertex_clearance_mm,
    units_per_mm,
    tolerance,
):
    result = {
        "report": "",
        "short_segments": [],
        "long_segments": [],
        "close_segments": [],
        "too_many_points": [],
        "acute_points": [],
        "vertex_points": [],
        "error": "",
    }
    try:
        source_index = int(round(_scalar(source)))
        if source_index not in (0, 1):
            raise ValueError("Validation source must be 0 (MASTER) or 1 (FABRICATION)")
        master_segments = _curve_segments(
            _curves(master_m) + _curves(master_v)
        )
        if source_index == 0:
            source_name = "MASTER (connected)"
            segments = master_segments
            analysis_segments = master_segments
            exclusion_centers = []
            exclusion_radius = 0.0
            exclusion_boundaries = []
        else:
            source_name = "FABRICATION (interrupted)"
            segments = _curve_segments(
                _curves(fabrication_m) + _curves(fabrication_v)
            )
            analysis_segments = master_segments
            exclusion_centers, exclusion_radius = _circle_exclusions(
                _curves(trim_circles)
            )
            exclusion_boundaries = _curve_segments(_curves(inset_boundary))
        if not segments:
            raise ValueError("Selected validation source contains no crease geometry")
        if not analysis_segments:
            raise ValueError("Connected MASTER geometry is required for intersections")
        scale = _scalar(units_per_mm)
        validation = validate_segments(
            segments,
            max_lines=int(round(_scalar(max_lines))),
            min_angle_degrees=_scalar(min_angle_degrees),
            minimum_segment_length=_scalar(minimum_segment_mm) * scale,
            maximum_segment_length=_scalar(maximum_segment_mm) * scale,
            minimum_spacing=_scalar(minimum_spacing_mm) * scale,
            minimum_vertex_clearance=_scalar(minimum_vertex_clearance_mm)
            * scale,
            tolerance=_scalar(tolerance),
            analysis_segments=analysis_segments,
            exclusion_centers=exclusion_centers,
            exclusion_radius=exclusion_radius,
            exclusion_boundaries=exclusion_boundaries,
        )
        result["short_segments"] = _line_curves(validation["shortSegments"])
        result["long_segments"] = _line_curves(validation["longSegments"])
        result["close_segments"] = _line_curves(validation["closeSegments"])
        result["too_many_points"] = _points(validation["tooManyPoints"])
        result["acute_points"] = _points(validation["acutePoints"])
        result["vertex_points"] = _points(validation["vertexClearancePoints"])
        valid_angles = [
            record["minimumAngleDegrees"]
            for record in validation["intersectionRecords"]
            if record["minimumAngleDegrees"] is not None
        ]
        minimum_angle = min(valid_angles) if valid_angles else None
        result["report"] = "\n".join(
            [
                f"VALIDATION: {source_name}",
                (
                    "Intersection checks: MASTER connected field"
                    if source_index == 1
                    else "Intersection checks: MASTER (connected)"
                ),
                (
                    "Spacing exclusions: trim voids and boundary-cut ends"
                    if source_index == 1
                    else "Spacing exclusions: none"
                ),
                f"Crease segments: {len(segments)}",
                f"Intersections: {validation['intersectionCount']}",
                f"Maximum lines at an intersection: {validation['maxValence']}",
                (
                    "Minimum intersection angle deg: "
                    + (f"{minimum_angle:.4f}" if minimum_angle is not None else "n/a")
                ),
                f"Too many participating lines: {validation['tooManyCount']}",
                f"Acute intersections: {validation['acuteCount']}",
                (
                    "Minimum segment length mm: "
                    f"{validation['minimumSegmentLength'] / scale:.4f}"
                ),
                (
                    "Maximum segment length mm: "
                    f"{validation['maximumSegmentLength'] / scale:.4f}"
                ),
                f"Too-short segments: {len(validation['shortSegments'])}",
                f"Too-long segments: {len(validation['longSegments'])}",
                (
                    "Minimum adjacent-line spacing mm: "
                    + (
                        f"{validation['minimumSpacing'] / scale:.4f}"
                        if validation["minimumSpacing"] is not None
                        else "n/a"
                    )
                ),
                f"Close-spacing pairs: {len(validation['closeSpacingPairs'])}",
                f"Close-spacing highlighted segments: {len(validation['closeSegments'])}",
                f"Vertex-clearance warnings: {validation['vertexClearanceCount']}",
                (
                    "Minimum vertex clearance mm: "
                    + (
                        f"{validation['minimumVertexClearance'] / scale:.4f}"
                        if validation["minimumVertexClearance"] is not None
                        else "n/a"
                    )
                ),
                f"Stress-concentration vertices: {validation['stressCount']}",
                (
                    "Thresholds: "
                    f"max lines {int(round(_scalar(max_lines)))}, "
                    f"min angle {_scalar(min_angle_degrees):g} deg, "
                    f"segments {_scalar(minimum_segment_mm):g}-"
                    f"{_scalar(maximum_segment_mm):g} mm, "
                    f"spacing {_scalar(minimum_spacing_mm):g} mm, "
                    f"vertex {_scalar(minimum_vertex_clearance_mm):g} mm"
                ),
            ]
        )
    except Exception as error:
        result["error"] = str(error)
    return result
