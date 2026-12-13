from __future__ import annotations

import math

import Rhino
from Rhino.Geometry import Circle, LineCurve, Point3d, Vector3d
from Rhino.Geometry.Intersect import Intersection

try:
    from tools.periodic_field import (
        merge_collinear_segments,
        tile_segments,
        trim_segments_by_circles,
        unique_intersection_centers,
    )
except ImportError:
    # When embedded in a Grasshopper script, the pure helpers are concatenated
    # immediately before this module.
    pass


class _BoundingRect:
    def __init__(self, bbox):
        self.min_x = bbox.Min.X
        self.min_y = bbox.Min.Y
        self.max_x = bbox.Max.X
        self.max_y = bbox.Max.Y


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


def _curves(value):
    output = []
    for item in _flatten(value):
        item = _unwrap(item)
        if isinstance(item, Rhino.Geometry.Curve):
            output.append(item)
    return output


def _scalar(value, default=None):
    values = _flatten(value)
    if not values:
        if default is not None:
            return default
        raise ValueError("Missing numeric input")
    return float(_unwrap(values[0]))


def _point3d(point):
    return Point3d(point[0], point[1], 0.0)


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
            raise ValueError("Crease source must contain polyline or line curves")
        for index in range(len(points) - 1):
            output.append((points[index], points[index + 1]))
    return output


def _distance_to_boundary(point, boundary_curve):
    ok, parameter = boundary_curve.ClosestPoint(_point3d(point))
    if not ok:
        return float("inf")
    return boundary_curve.PointAt(parameter).DistanceTo(_point3d(point))


def _inside_boundaries(point, boundaries, plane, tolerance):
    return any(
        boundary.Contains(_point3d(point), plane, tolerance)
        == Rhino.Geometry.PointContainment.Inside
        for boundary in boundaries
    )


def _clip_segments_to_boundaries(segments, boundaries, plane, tolerance):
    clipped = []
    for a, b in segments:
        line = LineCurve(_point3d(a), _point3d(b))
        parameters = [line.Domain.T0, line.Domain.T1]
        for boundary in boundaries:
            events = Intersection.CurveCurve(boundary, line, tolerance, 0.0)
            if events is None:
                continue
            for event in events:
                if event.IsPoint:
                    parameters.append(event.ParameterB)
                elif event.IsOverlap:
                    parameters.append(event.OverlapB.T0)
                    parameters.append(event.OverlapB.T1)
        unique = []
        for parameter in sorted(parameters):
            if not unique or abs(parameter - unique[-1]) > 1e-8:
                unique.append(parameter)
        for start_parameter, end_parameter in zip(unique, unique[1:]):
            if end_parameter - start_parameter <= 1e-9:
                continue
            midpoint = 0.5 * (start_parameter + end_parameter)
            sample = line.PointAt(midpoint)
            if not _inside_boundaries(
                (sample.X, sample.Y), boundaries, plane, tolerance
            ):
                continue
            start = line.PointAt(start_parameter)
            end = line.PointAt(end_parameter)
            clipped.append(((start.X, start.Y), (end.X, end.Y)))
    return clipped


def _remove_boundary_coincident(segments, boundaries, tolerance):
    output = []
    tolerance_times = tolerance * 10.0
    for a, b in segments:
        midpoint = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)
        if (
            any(
                _distance_to_boundary(a, boundary) <= tolerance_times
                and _distance_to_boundary(b, boundary) <= tolerance_times
                and _distance_to_boundary(midpoint, boundary) <= tolerance_times
                for boundary in boundaries
            )
        ):
            continue
        output.append((a, b))
    return output


def _offset_inward(boundary, plane, distance, tolerance):
    if distance <= tolerance:
        return [boundary]
    choices = []
    for signed_distance in (distance, -distance):
        curves = boundary.Offset(
            plane,
            signed_distance,
            tolerance,
            Rhino.Geometry.CurveOffsetCornerStyle.Sharp,
        )
        if not curves:
            continue
        for curve in curves:
            if not curve.IsClosed:
                continue
            sample = curve.PointAtNormalizedLength(0.5)
            if (
                boundary.Contains(sample, plane, tolerance)
                == Rhino.Geometry.PointContainment.Inside
            ):
                choices.append(curve)
    if not choices:
        raise ValueError("Could not compute inward boundary offset")
    return choices


def _lattice_vector(cell_x, cell_y, scale_factor, rotation, units_per_mm):
    scale = scale_factor * units_per_mm
    cosine = math.cos(rotation)
    sine = math.sin(rotation)
    local_x = cell_x * scale
    local_y = cell_y * scale
    return (
        (local_x * cosine, local_x * sine),
        (-local_y * sine, local_y * cosine),
    )


def _to_line_curves(segments):
    return [LineCurve(_point3d(a), _point3d(b)) for a, b in segments]


def process_field(
    units_m,
    units_v,
    boundary,
    m_cell_x,
    m_cell_y,
    v_cell_x,
    v_cell_y,
    scale_factor,
    rotation,
    units_per_mm,
    hole_diameter_mm,
    boundary_inset_mm,
    tolerance,
):
    result = {
        "master_m": [],
        "master_v": [],
        "simulation_m": [],
        "simulation_v": [],
        "fabrication_m": [],
        "fabrication_v": [],
        "trim_circles": [],
        "inset_boundary": [],
        "error": "",
    }
    try:
        raw_boundary = boundary
        boundary = _curves(boundary)
        if len(boundary) != 1:
            raise ValueError(
                "Boundary must be exactly one closed planar curve; got "
                f"{len(boundary)} from {type(raw_boundary)}"
            )
        boundary = boundary[0]
        if not boundary.IsClosed:
            raise ValueError("Boundary curve must be closed")
        plane = Rhino.Geometry.Plane.WorldXY
        boundary_box = boundary.GetBoundingBox(True)
        if not math.isclose(
            boundary_box.Min.Z, boundary_box.Max.Z, abs_tol=1e-6
        ):
            raise ValueError("Boundary curve must lie in a world XY plane")
        if abs(boundary_box.Min.Z) > 1e-6:
            raise ValueError(
                "Boundary curve must lie on the world XY plane at Z = 0"
            )

        unit_m = _curve_segments(_curves(units_m))
        unit_v = _curve_segments(_curves(units_v))
        if not unit_m or not unit_v:
            raise ValueError(
                "Selected repeat units are missing geometry; got "
                f"M={len(unit_m)} V={len(unit_v)}; "
                f"M types={[str(type(item)) for item in _flatten(units_m)]}; "
                f"V types={[str(type(item)) for item in _flatten(units_v)]}"
            )

        m_u, m_v = _lattice_vector(
            _scalar(m_cell_x),
            _scalar(m_cell_y),
            _scalar(scale_factor),
            _scalar(rotation),
            _scalar(units_per_mm),
        )
        v_u, v_v = _lattice_vector(
            _scalar(v_cell_x),
            _scalar(v_cell_y),
            _scalar(scale_factor),
            _scalar(rotation),
            _scalar(units_per_mm),
        )
        tolerance_value = _scalar(tolerance)

        bbox = boundary.GetBoundingBox(True)
        bbox.Inflate(tolerance_value * 10.0)
        region = _BoundingRect(bbox)
        master_m = _clip_segments_to_boundaries(
            tile_segments(unit_m, m_u, m_v, region),
            [boundary],
            plane,
            tolerance_value,
        )
        master_v = _clip_segments_to_boundaries(
            tile_segments(unit_v, v_u, v_v, region),
            [boundary],
            plane,
            tolerance_value,
        )
        master_m = _remove_boundary_coincident(
            merge_collinear_segments(master_m), [boundary], tolerance_value
        )
        master_v = _remove_boundary_coincident(
            merge_collinear_segments(master_v), [boundary], tolerance_value
        )

        inset = _offset_inward(
            boundary,
            plane,
            _scalar(boundary_inset_mm) * _scalar(units_per_mm),
            tolerance_value,
        )
        fabrication_m = _remove_boundary_coincident(
            merge_collinear_segments(
                _clip_segments_to_boundaries(
                    master_m, inset, plane, tolerance_value
                )
            ),
            inset,
            tolerance_value,
        )
        fabrication_v = _remove_boundary_coincident(
            merge_collinear_segments(
                _clip_segments_to_boundaries(
                    master_v, inset, plane, tolerance_value
                )
            ),
            inset,
            tolerance_value,
        )

        centers = unique_intersection_centers(
            fabrication_m + fabrication_v, tolerance=tolerance_value
        )
        radius = 0.5 * _scalar(hole_diameter_mm) * _scalar(units_per_mm)
        fabrication_m = trim_segments_by_circles(
            fabrication_m, centers, radius
        )
        fabrication_v = trim_segments_by_circles(
            fabrication_v, centers, radius
        )

        result["master_m"] = _to_line_curves(master_m)
        result["master_v"] = _to_line_curves(master_v)
        result["simulation_m"] = _to_line_curves(master_m)
        result["simulation_v"] = _to_line_curves(master_v)
        result["fabrication_m"] = _to_line_curves(fabrication_m)
        result["fabrication_v"] = _to_line_curves(fabrication_v)
        result["trim_circles"] = [
            Rhino.Geometry.Circle(_point3d(center), radius).ToNurbsCurve()
            for center in centers
            if radius > 0
        ]
        result["inset_boundary"] = list(inset)
    except Exception as error:
        result["error"] = str(error)
    return result
