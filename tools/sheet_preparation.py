from __future__ import annotations

import math
from dataclasses import dataclass

Point = tuple[float, float]
Segment = tuple[Point, Point]
Rect = tuple[float, float, float, float]

_TOLERANCE = 1e-9


def sheet_rect(
    width: float,
    height: float,
    origin: Point = (0.0, 0.0),
) -> Rect:
    if width <= 0 or height <= 0:
        raise ValueError("Sheet width and height must be positive")
    return (
        float(origin[0]),
        float(origin[1]),
        float(origin[0]) + float(width),
        float(origin[1]) + float(height),
    )


def grid_lines(
    sheet: Rect,
    spacing: float,
    margin: float,
    major_every: int,
) -> dict[str, list[Segment]]:
    if spacing <= 0:
        return {"minor": [], "major": []}
    x0, y0, x1, y1 = sheet
    left = x0 + max(0.0, margin)
    right = x1 - max(0.0, margin)
    bottom = y0 + max(0.0, margin)
    top = y1 - max(0.0, margin)
    if left > right or bottom > top:
        return {"minor": [], "major": []}

    minor: list[Segment] = []
    major: list[Segment] = []
    step = float(spacing)
    major_step = max(1, int(major_every))
    estimated = int((right - left) / step) + int((top - bottom) / step) + 4
    if estimated > 20000:
        raise ValueError(
            "Grid spacing produces too many lines; increase spacing or reduce the sheet"
        )

    x = x0 + step
    index = 1
    while x <= right + _TOLERANCE:
        if x >= left - _TOLERANCE:
            segment = ((x, bottom), (x, top))
            minor.append(segment)
            if index % major_step == 0:
                major.append(segment)
        x += step
        index += 1

    y = y0 + step
    index = 1
    while y <= top + _TOLERANCE:
        if y >= bottom - _TOLERANCE:
            segment = ((left, y), (right, y))
            minor.append(segment)
            if index % major_step == 0:
                major.append(segment)
        y += step
        index += 1

    return {"minor": minor, "major": major}


def rect_outline(rect: Rect) -> list[Point]:
    x0, y0, x1, y1 = rect
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def rect_size(rect: Rect) -> tuple[float, float]:
    return (abs(rect[2] - rect[0]), abs(rect[3] - rect[1]))


@dataclass(frozen=True)
class RegistrationMark:
    role: str
    point: Point
    segments: tuple[Segment, ...]
    label: str


def _corner_mark(
    point: Point,
    direction_x: float,
    direction_y: float,
    size: float,
) -> tuple[Segment, ...]:
    return (
        (point, (point[0] + direction_x * size, point[1])),
        (point, (point[0], point[1] + direction_y * size)),
    )


def _cross_mark(point: Point, size: float) -> tuple[Segment, ...]:
    half = size * 0.5
    return (
        ((point[0] - half, point[1]), (point[0] + half, point[1])),
        ((point[0], point[1] - half), (point[0], point[1] + half)),
    )


def _circle_mark(
    point: Point, size: float, segments: int = 16
) -> tuple[Segment, ...]:
    radius = size * 0.5
    points = []
    for index in range(segments):
        angle = 2.0 * math.pi * index / segments
        points.append(
            (
                point[0] + radius * math.cos(angle),
                point[1] + radius * math.sin(angle),
            )
        )
    points.append(points[0])
    return tuple(zip(points, points[1:]))


def _mark(
    role: str,
    point: Point,
    style: str,
    size: float,
    direction_x: float,
    direction_y: float,
    label: str,
) -> RegistrationMark:
    if role == "origin" or style == "corner-l":
        segments = _corner_mark(point, direction_x, direction_y, size)
    elif style == "cross":
        segments = _cross_mark(point, size)
    elif style == "circle":
        segments = _circle_mark(point, size)
    else:
        raise ValueError(f"Unknown registration style: {style}")
    return RegistrationMark(role, point, segments, label)


def registration_marks(
    rect: Rect,
    style: str,
    mark_set: str,
    size: float,
    inset: float,
) -> list[RegistrationMark]:
    if size <= 0:
        raise ValueError("Registration size must be positive")
    x0, y0, x1, y1 = rect
    width, height = rect_size(rect)
    inset = min(max(0.0, inset), width * 0.5, height * 0.5)
    origin = (x0 + inset, y0 + inset)
    x_corner = (x1 - inset, y0 + inset)
    y_corner = (x0 + inset, y1 - inset)
    opposite = (x1 - inset, y1 - inset)
    center = ((x0 + x1) * 0.5, (y0 + y1) * 0.5)

    marks = [_mark("origin", origin, "corner-l", size, 1, 1, "O")]
    if mark_set == "three-point":
        marks.extend(
            [
                _mark("x", x_corner, style, size, -1, 1, "X"),
                _mark("y", y_corner, style, size, 1, -1, "Y"),
            ]
        )
    elif mark_set == "four-corner":
        marks.extend(
            [
                _mark("x", x_corner, style, size, -1, 1, "X"),
                _mark("y", y_corner, style, size, 1, -1, "Y"),
                _mark("opposite", opposite, style, size, -1, -1, "C"),
            ]
        )
    elif mark_set == "edge-midpoints":
        marks.extend(
            [
                _mark(
                    "bottom",
                    (center[0], y0 + inset),
                    style,
                    size,
                    1,
                    1,
                    "B",
                ),
                _mark(
                    "top",
                    (center[0], y1 - inset),
                    style,
                    size,
                    1,
                    -1,
                    "T",
                ),
                _mark(
                    "left",
                    (x0 + inset, center[1]),
                    style,
                    size,
                    1,
                    1,
                    "L",
                ),
                _mark(
                    "right",
                    (x1 - inset, center[1]),
                    style,
                    size,
                    -1,
                    1,
                    "R",
                ),
            ]
        )
    else:
        raise ValueError(f"Unknown registration set: {mark_set}")
    return marks


def segment_length(segment: Segment) -> float:
    return math.hypot(
        segment[1][0] - segment[0][0],
        segment[1][1] - segment[0][1],
    )


def segment_midpoint(segment: Segment) -> Point:
    return (
        (segment[0][0] + segment[1][0]) * 0.5,
        (segment[0][1] + segment[1][1]) * 0.5,
    )


@dataclass(frozen=True)
class FoldRecord:
    fold_id: str
    source: str
    source_index: int
    midpoint: Point
    start: Point
    end: Point


@dataclass(frozen=True)
class PreparationSettings:
    sheet_width_mm: float = 600.0
    sheet_height_mm: float = 300.0
    origin_x_mm: float = 0.0
    origin_y_mm: float = 0.0
    grid_spacing_mm: float = 100.0
    grid_major_every: int = 5
    grid_margin_mm: float = 10.0
    registration_style: str = "corner-l"
    registration_size_mm: float = 10.0
    registration_inset_mm: float = 15.0
    registration_set: str = "three-point"
    fold_prefix: str = "F"
    sequence_mode: str = "id"
    sequence_start: int = 1
    show_grid: bool = True
    show_registration: bool = True
    show_fold_ids: bool = True
    show_dimensions: bool = True


def _reading_key(point: Point) -> tuple[float, float]:
    return (point[1], point[0])


def assign_fold_ids(
    master_m: list[Segment],
    master_v: list[Segment],
    prefix: str,
) -> list[FoldRecord]:
    records: list[FoldRecord] = []
    for source, segments in (("M", master_m), ("V", master_v)):
        items = []
        for index, segment in enumerate(segments):
            midpoint = segment_midpoint(segment)
            items.append(
                (
                    _reading_key(midpoint),
                    index,
                    segment,
                    midpoint,
                )
            )
        items.sort(key=lambda item: (item[0], item[1]))
        for rank, (_, index, segment, midpoint) in enumerate(items, start=1):
            records.append(
                FoldRecord(
                    fold_id=f"{prefix}{source}{rank:04d}",
                    source=source,
                    source_index=index,
                    midpoint=midpoint,
                    start=segment[0],
                    end=segment[1],
                )
            )
    return records


def _sequence_anchor(record: FoldRecord) -> Point:
    return (
        record.start[0] + (record.end[0] - record.start[0]) * 0.25,
        record.start[1] + (record.end[1] - record.start[1]) * 0.25,
    )


def _sequence_label_point(record: FoldRecord, offset: float) -> Point:
    dx = record.end[0] - record.start[0]
    dy = record.end[1] - record.start[1]
    length = math.hypot(dx, dy)
    anchor = _sequence_anchor(record)
    if length <= _TOLERANCE:
        return anchor
    nx, ny = -dy / length, dx / length
    return (
        anchor[0] + nx * offset,
        anchor[1] + ny * offset,
    )


def _label_candidates(
    record: FoldRecord,
    radii=(4.0, 6.0, 8.0, 10.0),
):
    dx = record.end[0] - record.start[0]
    dy = record.end[1] - record.start[1]
    length = math.hypot(dx, dy)
    anchor = _sequence_anchor(record)
    if length <= _TOLERANCE:
        return [anchor]
    normal_angle = math.atan2(dx, -dy)
    candidates = []
    for radius in radii:
        for offset_index in (0, 1, -1, 2, -2, 3, -3, 4):
            angle = normal_angle + offset_index * math.pi / 4.0
            candidates.append(
                (
                    anchor[0] + radius * math.cos(angle),
                    anchor[1] + radius * math.sin(angle),
                )
            )
    return candidates


def _label_is_clear(
    point: Point,
    avoid_points: list[Point],
    placed: list[Point],
    bounds: Rect | None,
    clearance: float,
) -> bool:
    if bounds is not None:
        x0, y0, x1, y1 = bounds
        if not (
            x0 + 1.0 <= point[0] <= x1 - 1.0
            and y0 + 1.0 <= point[1] <= y1 - 1.0
        ):
            return False
    for other in avoid_points:
        if math.hypot(point[0] - other[0], point[1] - other[1]) < clearance:
            return False
    for other in placed:
        if math.hypot(point[0] - other[0], point[1] - other[1]) < clearance:
            return False
    return True


def sequence_labels(
    records: list[FoldRecord],
    mode: str,
    start: int,
    offset: float = 6.0,
    avoid_points: list[Point] | None = None,
    bounds: Rect | None = None,
    clearance: float = 6.0,
) -> list[tuple[str, Point]]:
    if mode == "off":
        return []
    if mode != "fold":
        raise ValueError(f"Unknown sequence mode: {mode}")
    avoid = list(avoid_points or [])
    ordered = sorted(
        records,
        key=lambda record: (
            record.midpoint[1],
            record.midpoint[0],
        ),
    )
    placed: list[Point] = []
    labels: list[tuple[str, Point]] = []
    for rank, record in enumerate(ordered):
        candidate = next(
            (
                point
                for point in _label_candidates(record)
                if _label_is_clear(
                    point, avoid, placed, bounds, clearance
                )
            ),
            None,
        )
        if candidate is None:
            candidate = _sequence_label_point(record, offset)
        placed.append(candidate)
        labels.append((str(int(start) + rank), candidate))
    return labels


def fold_labels(
    records: list[FoldRecord],
    show: bool,
) -> list[tuple[str, Point]]:
    if not show:
        return []
    return [(record.fold_id, record.midpoint) for record in records]


def preparation_report(
    settings: PreparationSettings,
    records: list[FoldRecord],
    warnings: list[str],
) -> str:
    mountain = sum(1 for record in records if record.source == "M")
    valley = sum(1 for record in records if record.source == "V")
    lines = [
        "SHEET PREPARATION",
        (
            f"Sheet: {settings.sheet_width_mm:.1f} x "
            f"{settings.sheet_height_mm:.1f} mm at "
            f"({settings.origin_x_mm:.1f}, {settings.origin_y_mm:.1f})"
        ),
        (
            f"Grid: {settings.grid_spacing_mm:.1f} mm; major every "
            f"{settings.grid_major_every}; margin {settings.grid_margin_mm:.1f} mm"
        ),
        (
            f"Registration: {settings.registration_set} / "
            f"{settings.registration_style}; "
            f"size {settings.registration_size_mm:.1f} mm"
        ),
        f"Label mode: {settings.sequence_mode}",
        f"Fold IDs: {len(records)} ({mountain} M, {valley} V)",
    ]
    if warnings:
        lines.append("Warnings:")
        lines.extend(f"- {warning}" for warning in warnings)
    return "\n".join(lines)


@dataclass(frozen=True)
class PreparationPlan:
    sheet_rect: Rect
    sheet_boundary: list[Point]
    grid_minor: list[Segment]
    grid_major: list[Segment]
    origin_point: Point
    origin_axes: list[Segment]
    registration_marks: list[RegistrationMark]
    registration_points: list[Point]
    dimension_segments: list[Segment]
    dimension_labels: list[tuple[str, Point]]
    fold_records: list[FoldRecord]
    fold_labels: list[tuple[str, Point]]
    sequence_labels: list[tuple[str, Point]]
    report: str
    warnings: list[str]


def _dimension_geometry(
    rect: Rect,
    label: str,
    offset: float = 20.0,
) -> tuple[list[Segment], list[tuple[str, Point]]]:
    x0, y0, x1, y1 = rect
    width = x1 - x0
    height = y1 - y0
    y = y0 - offset
    x = x0 - offset
    tick = 3.0
    segments = [
        ((x0, y0), (x0, y)),
        ((x1, y0), (x1, y)),
        ((x0, y), (x1, y)),
        ((x0, y - tick), (x0, y + tick)),
        ((x1, y - tick), (x1, y + tick)),
        ((x0, y0), (x, y0)),
        ((x0, y1), (x, y1)),
        ((x, y0), (x, y1)),
        ((x - tick, y0), (x + tick, y0)),
        ((x - tick, y1), (x + tick, y1)),
    ]
    labels = [
        (f"{label} W={width:.1f} mm", ((x0 + x1) * 0.5, y - 2 * tick)),
        (f"{label} H={height:.1f} mm", (x - 2 * tick, (y0 + y1) * 0.5)),
    ]
    return segments, labels


def build_plan(
    settings: PreparationSettings,
    master_m: list[Segment],
    master_v: list[Segment],
    fabrication_m: list[Segment],
    fabrication_v: list[Segment],
    tolerance: float = 1e-9,
) -> PreparationPlan:
    if settings.registration_style not in {"corner-l", "cross", "circle"}:
        raise ValueError(
            f"Unknown registration style: {settings.registration_style}"
        )
    if settings.registration_set not in {
        "three-point",
        "four-corner",
        "edge-midpoints",
    }:
        raise ValueError(
            f"Unknown registration set: {settings.registration_set}"
        )
    if settings.sequence_mode not in {"id", "sequence"}:
        raise ValueError(f"Unknown label mode: {settings.sequence_mode}")

    sheet = sheet_rect(
        settings.sheet_width_mm,
        settings.sheet_height_mm,
        (settings.origin_x_mm, settings.origin_y_mm),
    )
    grid = grid_lines(
        sheet,
        settings.grid_spacing_mm,
        settings.grid_margin_mm,
        settings.grid_major_every,
    )
    origin = (settings.origin_x_mm, settings.origin_y_mm)
    axis_length = min(
        50.0,
        settings.sheet_width_mm * 0.25,
        settings.sheet_height_mm * 0.25,
    )
    origin_axes = [
        (origin, (origin[0] + axis_length, origin[1])),
        (origin, (origin[0], origin[1] + axis_length)),
    ]

    registration: list[RegistrationMark] = []
    if settings.show_registration:
        registration = registration_marks(
            sheet,
            settings.registration_style,
            settings.registration_set,
            settings.registration_size_mm,
            settings.registration_inset_mm,
        )

    dimension_segments: list[Segment] = []
    dimension_labels: list[tuple[str, Point]] = []
    if settings.show_dimensions:
        dimension_segments, dimension_labels = _dimension_geometry(
            sheet, "SHEET"
        )

    records = assign_fold_ids(master_m, master_v, settings.fold_prefix)
    if settings.sequence_mode == "id":
        labels = fold_labels(records, settings.show_fold_ids)
        sequence = []
    else:
        labels = []
        sequence = sequence_labels(
            records,
            "fold",
            settings.sequence_start,
            avoid_points=[],
            bounds=sheet,
        )

    warnings: list[str] = []
    if not master_m and not master_v:
        warnings.append("No master crease geometry")
    if not fabrication_m and not fabrication_v:
        warnings.append("No fabrication crease geometry")

    report = preparation_report(settings, records, warnings)
    return PreparationPlan(
        sheet_rect=sheet,
        sheet_boundary=rect_outline(sheet),
        grid_minor=grid["minor"] if settings.show_grid else [],
        grid_major=grid["major"] if settings.show_grid else [],
        origin_point=origin,
        origin_axes=origin_axes,
        registration_marks=registration,
        registration_points=[mark.point for mark in registration],
        dimension_segments=dimension_segments,
        dimension_labels=dimension_labels,
        fold_records=records,
        fold_labels=labels,
        sequence_labels=sequence,
        report=report,
        warnings=warnings,
    )
