from __future__ import annotations

import math

import Rhino
from Rhino.Geometry import LineCurve, Point3d, PolylineCurve, TextDot

try:
    from tools.sheet_preparation import PreparationSettings, build_plan
except ImportError:
    # Embedded in a Grasshopper script after the pure preparation module.
    pass


REGISTRATION_STYLES = {
    0: "corner-l",
    1: "cross",
    2: "circle",
    3: "none",
}
REGISTRATION_SETS = {
    0: "three-point",
    1: "four-corner",
    2: "edge-midpoints",
}
SEQUENCE_MODES = {0: "id", 1: "sequence", 2: "none"}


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


def _boolean(value, default=False):
    values = _flatten(value)
    if not values:
        return default
    return bool(_unwrap(values[0]))


def _text(value, default=""):
    values = _flatten(value)
    if not values:
        return default
    return str(_unwrap(values[0]))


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
                    "Preparation source must lie on the world XY plane"
                )
            points = [(point.X, point.Y) for point in polyline]
        elif isinstance(curve, Rhino.Geometry.LineCurve):
            if (
                abs(curve.PointAtStart.Z) > 1e-6
                or abs(curve.PointAtEnd.Z) > 1e-6
            ):
                raise ValueError(
                    "Preparation source must lie on the world XY plane"
                )
            points = [
                (curve.PointAtStart.X, curve.PointAtStart.Y),
                (curve.PointAtEnd.X, curve.PointAtEnd.Y),
            ]
        else:
            raise ValueError(
                "Preparation source must contain line or polyline curves"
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


def _point(point, units_per_mm):
    return Point3d(point[0] * units_per_mm, point[1] * units_per_mm, 0.0)


def _line_curves(segments, units_per_mm):
    return [
        LineCurve(
            _point(segment[0], units_per_mm),
            _point(segment[1], units_per_mm),
        )
        for segment in segments
    ]


def _points(points, units_per_mm):
    return [_point(point, units_per_mm) for point in points]


def _polylines(outlines, units_per_mm):
    output = []
    for outline in outlines:
        points = [_point(point, units_per_mm) for point in outline]
        if len(points) >= 2:
            output.append(PolylineCurve(Rhino.Geometry.Polyline(points)))
    return output


def _text_dots(labels, units_per_mm):
    output = []
    for text, point in labels:
        dot = TextDot(str(text), _point(point, units_per_mm))
        dot.FontHeight = 8.0
        output.append(dot)
    return output


def _translate_geometry(value, offset_x, offset_y):
    if offset_x == 0.0 and offset_y == 0.0:
        return value
    if isinstance(value, (list, tuple)):
        return [
            _translate_geometry(item, offset_x, offset_y)
            for item in value
        ]
    if isinstance(value, Point3d):
        return Point3d(
            value.X + offset_x,
            value.Y + offset_y,
            value.Z,
        )
    if isinstance(value, Rhino.Geometry.GeometryBase):
        duplicate = value.Duplicate()
        duplicate.Transform(
            Rhino.Geometry.Transform.Translation(
                offset_x, offset_y, 0.0
            )
        )
        return duplicate
    return value


def process_sheet_preparation(
    master_m,
    master_v,
    fabrication_m,
    fabrication_v,
    units_per_mm,
    tolerance,
    sheet_width_mm,
    sheet_height_mm,
    origin_x_mm,
    origin_y_mm,
    grid_spacing_mm,
    grid_major_every,
    grid_margin_mm,
    registration_style,
    registration_size_mm,
    registration_inset_mm,
    registration_set,
    fold_prefix,
    sequence_mode,
    sequence_start,
    show_grid,
    show_dimensions,
    offset_x_mm=0.0,
    offset_y_mm=0.0,
):
    result = {
        "sheet_outline": [],
        "sheet_boundary": [],
        "grid_minor": [],
        "grid_major": [],
        "origin_point": [],
        "origin_axes": [],
        "registration_marks": [],
        "registration_points": [],
        "dimensions": [],
        "dimension_labels": [],
        "fold_ids": [],
        "fold_id_report": "",
        "sequence_labels": [],
        "report": "",
        "error": "",
    }
    try:
        units = _scalar(units_per_mm)
        if units <= 0:
            raise ValueError("Model units per mm must be positive")
        style_index = int(round(_scalar(registration_style)))
        set_index = int(round(_scalar(registration_set)))
        sequence_index = int(round(_scalar(sequence_mode)))
        if style_index not in REGISTRATION_STYLES:
            raise ValueError("Unknown registration style")
        if set_index not in REGISTRATION_SETS:
            raise ValueError("Unknown registration set")
        if sequence_index not in SEQUENCE_MODES:
            raise ValueError(
                "Label must be 0 (Fold ID), 1 (Sequence) or 2 (None)"
            )
        settings = PreparationSettings(
            sheet_width_mm=_scalar(sheet_width_mm),
            sheet_height_mm=_scalar(sheet_height_mm),
            origin_x_mm=_scalar(origin_x_mm),
            origin_y_mm=_scalar(origin_y_mm),
            grid_spacing_mm=_scalar(grid_spacing_mm),
            grid_major_every=int(round(_scalar(grid_major_every))),
            grid_margin_mm=_scalar(grid_margin_mm),
            registration_style=REGISTRATION_STYLES[style_index],
            registration_size_mm=_scalar(registration_size_mm),
            registration_inset_mm=_scalar(registration_inset_mm),
            registration_set=REGISTRATION_SETS[set_index],
            fold_prefix=_text(fold_prefix, "F"),
            sequence_mode=SEQUENCE_MODES[sequence_index],
            sequence_start=int(round(_scalar(sequence_start))),
            show_grid=_boolean(show_grid, True),
            show_dimensions=_boolean(show_dimensions, True),
        )
        master_m_segments = _curve_segments(master_m, units)
        master_v_segments = _curve_segments(master_v, units)
        fabrication_m_segments = _curve_segments(fabrication_m, units)
        fabrication_v_segments = _curve_segments(fabrication_v, units)
        if not (
            master_m_segments
            or master_v_segments
            or fabrication_m_segments
            or fabrication_v_segments
        ):
            raise ValueError("Preparation source contains no crease geometry")
        plan = build_plan(
            settings,
            master_m_segments,
            master_v_segments,
            fabrication_m_segments,
            fabrication_v_segments,
            tolerance=max(1e-9, _scalar(tolerance) / units),
        )

        boundary = _polylines([plan.sheet_boundary], units)
        result["sheet_outline"] = boundary
        result["sheet_boundary"] = boundary
        result["grid_minor"] = _line_curves(plan.grid_minor, units)
        result["grid_major"] = _line_curves(plan.grid_major, units)
        result["origin_point"] = _points([plan.origin_point], units)
        result["origin_axes"] = _line_curves(plan.origin_axes, units)
        result["registration_marks"] = _line_curves(
            [
                segment
                for mark in plan.registration_marks
                for segment in mark.segments
            ],
            units,
        )
        result["registration_points"] = _points(
            plan.registration_points, units
        )
        result["dimensions"] = _line_curves(
            plan.dimension_segments, units
        )
        result["dimension_labels"] = _text_dots(
            plan.dimension_labels, units
        )
        result["fold_ids"] = _text_dots(plan.fold_labels, units)
        result["sequence_labels"] = _text_dots(
            plan.sequence_labels, units
        )
        offset_x = _scalar(offset_x_mm, 0.0) * units
        offset_y = _scalar(offset_y_mm, 0.0) * units
        for key in (
            "sheet_outline",
            "sheet_boundary",
            "grid_minor",
            "grid_major",
            "origin_point",
            "origin_axes",
            "registration_marks",
            "registration_points",
            "dimensions",
            "dimension_labels",
            "fold_ids",
            "sequence_labels",
        ):
            result[key] = _translate_geometry(
                result[key], offset_x, offset_y
            )
        report_lines = [plan.report]
        if plan.fold_records:
            report_lines.append("FOLD IDS")
            for record in plan.fold_records:
                report_lines.append(
                    f"{record.fold_id} | {record.source} | "
                    f"({record.start[0]:.1f},{record.start[1]:.1f}) -> "
                    f"({record.end[0]:.1f},{record.end[1]:.1f})"
                )
        result["fold_id_report"] = "\n".join(report_lines)
        result["report"] = plan.report
    except Exception as error:
        result["error"] = str(error)
    return result
