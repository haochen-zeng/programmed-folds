from __future__ import annotations

import math

import Rhino
from Rhino.Geometry import Point3d, PolylineCurve, TextDot

try:
    from tools.stroke import stroke_segments
    from tools.two_sided import build_two_sided, mirror_polygon
except ImportError:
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


def _polyline_point_list(value):
    if value is None:
        return None
    if hasattr(value, "PointCount"):
        points = [value.Point(index) for index in range(value.PointCount)]
    elif hasattr(value, "Count"):
        points = list(value)
    else:
        try:
            points = list(value)
        except Exception:
            return None
    if len(points) >= 3:
        return points
    return None


def _polyline_points(curve):
    try:
        ok, polyline = curve.TryGetPolyline()
    except Exception:
        ok, polyline = False, None
    if ok:
        points = _polyline_point_list(polyline)
        if points is not None:
            return points
    try:
        polyline = curve.ToPolyline(
            0.001,
            math.radians(2.0),
            0.0,
            0.0,
        )
    except Exception:
        polyline = None
    return _polyline_point_list(polyline)


def _polygon(curve, samples, units_per_mm):
    if not curve.IsClosed:
        raise ValueError("Material and border curves must be closed")
    curve_points = _polyline_points(curve)
    if curve_points is None:
        parameters = curve.DivideByCount(samples, True)
        if parameters is None or len(parameters) < 3:
            raise ValueError("Could not sample a closed curve")
        curve_points = [
            curve.PointAt(parameter) for parameter in parameters
        ]
    points = []
    for point in curve_points:
        if abs(point.Z) > 1e-6:
            raise ValueError("Material and border curves must lie on world XY")
        points.append(
            (point.X / units_per_mm, point.Y / units_per_mm)
        )
    cleaned = []
    for point in points:
        if (
            not cleaned
            or abs(point[0] - cleaned[-1][0]) > 1e-9
            or abs(point[1] - cleaned[-1][1]) > 1e-9
        ):
            cleaned.append(point)
    if len(cleaned) > 1 and (
        abs(cleaned[0][0] - cleaned[-1][0]) <= 1e-9
        and abs(cleaned[0][1] - cleaned[-1][1]) <= 1e-9
    ):
        cleaned.pop()
    if len(cleaned) < 3:
        raise ValueError("Polygon needs at least three distinct points")
    return tuple(cleaned)


def _segments(curves, units_per_mm):
    output = []
    for curve in curves:
        ok, polyline = curve.TryGetPolyline()
        if ok:
            points = [
                (point.X / units_per_mm, point.Y / units_per_mm)
                for point in polyline
            ]
        elif isinstance(curve, Rhino.Geometry.LineCurve):
            points = [
                (
                    curve.PointAtStart.X / units_per_mm,
                    curve.PointAtStart.Y / units_per_mm,
                ),
                (
                    curve.PointAtEnd.X / units_per_mm,
                    curve.PointAtEnd.Y / units_per_mm,
                ),
            ]
        else:
            continue
        for start, end in zip(points, points[1:]):
            if (
                abs(end[0] - start[0]) > 1e-9
                or abs(end[1] - start[1]) > 1e-9
            ):
                output.append((start, end))
    return output


def _polygons_to_curves(polygons, units_per_mm):
    output = []
    for polygon in polygons:
        points = [
            Point3d(point[0] * units_per_mm, point[1] * units_per_mm, 0.0)
            for point in polygon
        ]
        points.append(points[0])
        output.append(PolylineCurve(Rhino.Geometry.Polyline(points)))
    return output


def _segments_to_curves(segments, units_per_mm):
    output = []
    for start, end in segments:
        output.append(
            Rhino.Geometry.LineCurve(
                Point3d(
                    start[0] * units_per_mm, start[1] * units_per_mm, 0.0
                ),
                Point3d(
                    end[0] * units_per_mm, end[1] * units_per_mm, 0.0
                ),
            )
        )
    return output


def _inset_boundary(curve, distance, plane, tolerance):
    if distance <= tolerance:
        return curve
    for signed_distance in (distance, -distance):
        try:
            offsets = curve.Offset(
                plane,
                signed_distance,
                tolerance,
                Rhino.Geometry.CurveOffsetCornerStyle.Sharp,
            )
        except Exception:
            offsets = None
        if not offsets:
            continue
        for offset in offsets:
            if not offset.IsClosed:
                continue
            sample = offset.PointAtNormalizedLength(0.5)
            if (
                curve.Contains(sample, plane, tolerance)
                == Rhino.Geometry.PointContainment.Inside
            ):
                return offset
    return curve


def _clip_curves_to_boundaries(curves, boundary_curves, tolerance=1e-6):
    if not boundary_curves:
        return curves
    output = []
    for curve in curves:
        sample = curve.PointAtNormalizedLength(0.5)
        selected = None
        for boundary in boundary_curves:
            try:
                if boundary.Contains(
                    sample, Rhino.Geometry.Plane.WorldXY, tolerance
                ):
                    selected = boundary
                    break
            except Exception:
                continue
        if selected is None:
            continue
        output.extend(
            _clip_curves_to_boundary([curve], selected, tolerance)
        )
    return output


def _clip_curves_to_boundary(curves, boundary_curve, tolerance=1e-6):
    if boundary_curve is None:
        return curves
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


def _translate_polygon(polygon, offset_x, offset_y=0.0):
    return tuple(
        (point[0] + offset_x, point[1] + offset_y) for point in polygon
    )


def _translate_segments(segments, offset_x, offset_y=0.0):
    return [
        (
            (segment[0][0] + offset_x, segment[0][1] + offset_y),
            (segment[1][0] + offset_x, segment[1][1] + offset_y),
        )
        for segment in segments
    ]


def process_two_sided(
    material,
    borders,
    boundary_inset_mm,
    master_m,
    master_v,
    fabrication_m,
    fabrication_v,
    registration_size,
    registration_margin,
    view_gap,
    bed_width_mm,
    bed_height_mm,
    units_per_mm,
    registration_style=0,
    registration_set=0,
    stroke_width_mm=0.2,
    stroke_end=0,
):
    result = {
        "master_bed": [],
        "master_material": [],
        "master_cut": [],
        "master_m": [],
        "master_v": [],
        "master_border": [],
        "front_border": [],
        "back_border": [],
        "front_cut": [],
        "back_cut": [],
        "front_mountain": [],
        "back_valley": [],
        "front_valley": [],
        "back_mountain": [],
        "front_registration": [],
        "back_registration": [],
        "front_bed": [],
        "back_bed": [],
        "front_material": [],
        "back_material": [],
        "labels": [],
        "report": "",
        "error": "",
    }
    try:
        units = _scalar(units_per_mm)
        if units <= 0:
            raise ValueError("Model units per mm must be positive")
        inset_distance = _scalar(boundary_inset_mm) * units
        inset_plane = Rhino.Geometry.Plane.WorldXY
        style_index = int(round(_scalar(registration_style)))
        set_index = int(round(_scalar(registration_set)))
        registration_styles = {
            0: "corner-l",
            1: "cross",
            2: "circle",
            3: "none",
        }
        registration_sets = {
            0: "three-point",
            1: "four-corner",
            2: "edge-midpoints",
        }
        if style_index not in registration_styles:
            raise ValueError("Unknown registration style")
        if set_index not in registration_sets:
            raise ValueError("Unknown registration set")
        registration_style_name = registration_styles[style_index]
        registration_set_name = registration_sets[set_index]
        stroke_width = _scalar(stroke_width_mm)
        if stroke_width < 0:
            raise ValueError("Score stroke width must not be negative")
        stroke_index = int(round(_scalar(stroke_end)))
        stroke_styles = {0: "none", 1: "square", 2: "round"}
        if stroke_index not in stroke_styles:
            raise ValueError(
                "Score stroke end must be 0 (none), 1 (square) or 2 (round)"
            )
        stroke_style = stroke_styles[stroke_index]
        bed_width = _scalar(bed_width_mm)
        bed_height = _scalar(bed_height_mm)
        gap = _scalar(view_gap)
        pitch_x = bed_width + gap
        pitch_y = bed_height + gap
        material_curves = _curves(material)
        if len(material_curves) != 1:
            raise ValueError("Select exactly one closed material curve")
        border_curves = _curves(borders)
        if not border_curves:
            raise ValueError("No placed borders")
        material_polygon = _polygon(material_curves[0], 128, units)
        border_polygons = [
            _polygon(curve, 64, units) for curve in border_curves
        ]
        material_min_x = min(point[0] for point in material_polygon)
        material_max_x = max(point[0] for point in material_polygon)
        axis_x = (material_min_x + material_max_x) * 0.5
        fabrication_m_segments = _segments(
            _curves(fabrication_m), units
        )
        fabrication_v_segments = _segments(
            _curves(fabrication_v), units
        )
        master_m_segments = _translate_segments(
            _segments(_curves(master_m), units),
            pitch_x,
            pitch_y,
        )
        master_v_segments = _translate_segments(
            _segments(_curves(master_v), units),
            pitch_x,
            pitch_y,
        )
        two_sided = build_two_sided(
            material_polygon,
            border_polygons,
            fabrication_m_segments,
            fabrication_v_segments,
            registration_size=_scalar(registration_size),
            registration_margin=_scalar(registration_margin),
            registration_style=registration_style_name,
            registration_set=registration_set_name,
            view_gap=0.0,
        )
        front_cut = list(two_sided.front_cut)
        master_border = [
            _translate_polygon(polygon, pitch_x, pitch_y)
            for polygon in border_polygons
        ]
        front_border = list(border_polygons)
        back_border = [
            mirror_polygon(polygon, axis_x, pitch_x)
            for polygon in border_polygons
        ]
        mountain_score = list(two_sided.front_mountain)
        front_registration = [mark.shape for mark in two_sided.registration]
        back_cut = [
            mirror_polygon(polygon, axis_x, pitch_x)
            for polygon in two_sided.front_cut
        ]
        back_valley = [
            (
                mirror_polygon((segment[0],), axis_x, pitch_x)[0],
                mirror_polygon((segment[1],), axis_x, pitch_x)[0],
            )
            for segment in two_sided.front_valley
        ]
        back_mountain = [
            (
                mirror_polygon((segment[0],), axis_x, pitch_x)[0],
                mirror_polygon((segment[1],), axis_x, pitch_x)[0],
            )
            for segment in two_sided.front_mountain
        ]
        back_registration = [
            mirror_polygon(mark.shape, axis_x, pitch_x)
            for mark in two_sided.registration
        ]
        front_valley = list(two_sided.front_valley)
        front_border_curves = _polygons_to_curves(front_border, units)
        back_border_curves = _polygons_to_curves(back_border, units)
        front_score_boundaries = [
            _inset_boundary(curve, inset_distance, inset_plane, 1e-6)
            for curve in front_border_curves
        ]
        back_score_boundaries = [
            _inset_boundary(curve, inset_distance, inset_plane, 1e-6)
            for curve in back_border_curves
        ]
        master_material = [
            _translate_polygon(material_polygon, pitch_x, pitch_y)
        ]
        mountain_material = [material_polygon]
        valley_material = [
            mirror_polygon(material_polygon, axis_x, pitch_x)
        ]
        front_bed = [
            (
                (0.0, 0.0),
                (bed_width, 0.0),
                (bed_width, bed_height),
                (0.0, bed_height),
            )
        ]
        back_bed = [
            (
                (pitch_x, 0.0),
                (pitch_x + bed_width, 0.0),
                (pitch_x + bed_width, bed_height),
                (pitch_x, bed_height),
            )
        ]
        placement_bed = [
            (
                (0.0, pitch_y),
                (bed_width, pitch_y),
                (bed_width, pitch_y + bed_height),
                (0.0, pitch_y + bed_height),
            )
        ]
        master_bed_rect = [
            (
                (pitch_x, pitch_y),
                (pitch_x + bed_width, pitch_y),
                (pitch_x + bed_width, pitch_y + bed_height),
                (pitch_x, pitch_y + bed_height),
            )
        ]
        master_bed = placement_bed + master_bed_rect
        def score_curves(segments, boundary_curves):
            if stroke_width <= 0:
                return _segments_to_curves(segments, units)
            curves = _polygons_to_curves(
                stroke_segments(segments, stroke_width, stroke_style),
                units,
            )
            return _clip_curves_to_boundaries(curves, boundary_curves)

        top_label_y = 2.0 * bed_height + gap + 15.0
        bottom_label_y = bed_height + 15.0
        labels = [
            TextDot(
                "PLACEMENT",
                Point3d(
                    (bed_width * 0.5) * units,
                    top_label_y * units,
                    0.0,
                ),
            ),
            TextDot(
                "MASTER",
                Point3d(
                    (pitch_x + bed_width * 0.5) * units,
                    top_label_y * units,
                    0.0,
                ),
            ),
            TextDot(
                "MOUNTAIN",
                Point3d(
                    (bed_width * 0.5) * units,
                    bottom_label_y * units,
                    0.0,
                ),
            ),
            TextDot(
                "VALLEY",
                Point3d(
                    (pitch_x + bed_width * 0.5) * units,
                    bottom_label_y * units,
                    0.0,
                ),
            ),
        ]
        result.update(
            {
                "master_bed": _polygons_to_curves(master_bed, units),
                "master_material": _polygons_to_curves(
                    master_material, units
                ),
                "master_cut": _polygons_to_curves(
                    master_border, units
                ),
                "master_m": _segments_to_curves(master_m_segments, units),
                "master_v": _segments_to_curves(master_v_segments, units),
                "master_border": _polygons_to_curves(
                    master_border, units
                ),
                "front_border": _polygons_to_curves(
                    front_border, units
                ),
                "back_border": _polygons_to_curves(
                    back_border, units
                ),
                "front_cut": _polygons_to_curves(front_cut, units),
                "back_cut": _polygons_to_curves(back_cut, units),
                "front_mountain": score_curves(
                    mountain_score, front_score_boundaries
                ),
                "back_valley": score_curves(
                    back_valley, back_score_boundaries
                ),
                "front_valley": score_curves(
                    front_valley, front_score_boundaries
                ),
                "back_mountain": score_curves(
                    back_mountain, back_score_boundaries
                ),
                "front_registration": _polygons_to_curves(
                    front_registration, units
                ),
                "back_registration": _polygons_to_curves(
                    back_registration, units
                ),
                "front_bed": _polygons_to_curves(front_bed, units),
                "back_bed": _polygons_to_curves(back_bed, units),
                "front_material": _polygons_to_curves(
                    mountain_material, units
                ),
                "back_material": _polygons_to_curves(
                    valley_material, units
                ),
                "labels": labels,
                "report": two_sided.report
                + (
                    f"\nScore stroke: {stroke_width:.2f} mm / {stroke_style}"
                    if stroke_width > 0
                    else "\nScore stroke: off"
                )
                + (
                    "\nLayout: PLACEMENT top-left, MASTER top-right, "
                    "MOUNTAIN bottom-left, VALLEY bottom-right; "
                    f"gap {gap:g} mm."
                ),
                "error": two_sided.error,
            }
        )
    except Exception as error:
        result["error"] = str(error)
    return result
