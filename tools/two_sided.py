from __future__ import annotations

import math
from dataclasses import dataclass

Point = tuple[float, float]
Polygon = tuple[Point, ...]
Segment = tuple[Point, Point]

_EPSILON = 1e-9


@dataclass(frozen=True)
class RegistrationMark:
    center: Point
    radius: float
    shape: Polygon


@dataclass(frozen=True)
class TwoSidedResult:
    registration: list[RegistrationMark]
    front_cut: list[Polygon]
    back_cut: list[Polygon]
    front_mountain: list[Segment]
    back_valley: list[Segment]
    front_valley: list[Segment]
    back_mountain: list[Segment]
    report: str
    error: str = ""


def _point_in_polygon(point: Point, polygon: Polygon) -> bool:
    inside = False
    x, y = point
    for first, second in zip(polygon, polygon[1:] + polygon[:1]):
        x1, y1 = first
        x2, y2 = second
        if (y1 > y) != (y2 > y):
            intersection = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if intersection > x:
                inside = not inside
    return inside


def _point_segment_distance(point: Point, segment: Segment) -> float:
    a, b = segment
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    denominator = dx * dx + dy * dy
    if denominator <= _EPSILON:
        return math.hypot(point[0] - a[0], point[1] - a[1])
    t = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / denominator
    t = max(0.0, min(1.0, t))
    return math.hypot(
        point[0] - (a[0] + t * dx), point[1] - (a[1] + t * dy)
    )


def _polygon_edges(polygon: Polygon) -> list[Segment]:
    return list(zip(polygon, polygon[1:] + polygon[:1]))


def _distance_to_polygon(point: Point, polygon: Polygon) -> float:
    return min(
        _point_segment_distance(point, edge)
        for edge in _polygon_edges(polygon)
    )


def _triangle_area(a: Point, b: Point, c: Point) -> float:
    return abs(
        (b[0] - a[0]) * (c[1] - a[1])
        - (b[1] - a[1]) * (c[0] - a[0])
    ) * 0.5


def _circle(center: Point, radius: float, segments: int = 24) -> Polygon:
    points = []
    for index in range(segments):
        angle = 2.0 * math.pi * index / segments
        points.append(
            (
                center[0] + radius * math.cos(angle),
                center[1] + radius * math.sin(angle),
            )
        )
    return tuple(points)


def _cross(center: Point, size: float) -> Polygon:
    half = size * 0.5
    bar = size * 0.18
    local = [
        (-half, -bar),
        (-bar, -bar),
        (-bar, -half),
        (bar, -half),
        (bar, -bar),
        (half, -bar),
        (half, bar),
        (bar, bar),
        (bar, half),
        (-bar, half),
        (-bar, bar),
        (-half, bar),
    ]
    return tuple(
        (center[0] + x, center[1] + y) for x, y in local
    )


def _corner_l(center: Point, size: float) -> Polygon:
    bar = size * 0.2
    local = [
        (0.0, 0.0),
        (size, 0.0),
        (size, bar),
        (bar, bar),
        (bar, size),
        (0.0, size),
    ]
    return tuple(
        (center[0] + x, center[1] + y) for x, y in local
    )


def _mark_shape(
    style: str,
    center: Point,
    size: float,
    radius: float,
) -> Polygon:
    if style == "circle":
        return _circle(center, radius)
    if style == "cross":
        return _cross(center, size)
    if style == "corner-l":
        return _corner_l(center, size)
    raise ValueError(f"Unknown registration style: {style}")


def _select_four_corner(candidates: list[Point]) -> list[Point]:
    chosen: list[Point] = []
    directions = (
        lambda point: (point[0], point[1]),
        lambda point: (-point[0], point[1]),
        lambda point: (point[0], -point[1]),
        lambda point: (-point[0], -point[1]),
    )
    for key in directions:
        point = min(candidates, key=key)
        if point not in chosen:
            chosen.append(point)
    return chosen


def _select_edge_midpoints(
    candidates: list[Point],
    material: Polygon,
    margin: float,
) -> list[Point]:
    min_x = min(point[0] for point in material)
    min_y = min(point[1] for point in material)
    max_x = max(point[0] for point in material)
    max_y = max(point[1] for point in material)
    mid_x = (min_x + max_x) * 0.5
    mid_y = (min_y + max_y) * 0.5
    targets = [
        (mid_x, min_y + margin),
        (mid_x, max_y - margin),
        (min_x + margin, mid_y),
        (max_x - margin, mid_y),
    ]
    chosen: list[Point] = []
    for target in targets:
        available = [point for point in candidates if point not in chosen]
        if not available:
            break
        point = min(
            available,
            key=lambda candidate: math.hypot(
                candidate[0] - target[0], candidate[1] - target[1]
            ),
        )
        chosen.append(point)
    return chosen


def place_registration(
    material: Polygon,
    borders: list[Polygon],
    size: float,
    margin: float,
    style: str = "circle",
    mark_set: str = "three-point",
) -> list[RegistrationMark]:
    if size <= 0:
        raise ValueError("Registration size must be positive")
    min_x = min(point[0] for point in material)
    min_y = min(point[1] for point in material)
    max_x = max(point[0] for point in material)
    max_y = max(point[1] for point in material)
    step = max(5.0, size)
    candidates: list[Point] = []
    x = min_x + margin
    while x <= max_x - margin + _EPSILON:
        y = min_y + margin
        while y <= max_y - margin + _EPSILON:
            point = (x, y)
            if _point_in_polygon(point, material) and all(
                not _point_in_polygon(point, border)
                and _distance_to_polygon(point, border) >= margin
                for border in borders
            ):
                candidates.append(point)
            y += step
        x += step
    if style not in {"circle", "cross", "corner-l", "none"}:
        raise ValueError(f"Unknown registration style: {style}")
    if mark_set not in {"three-point", "four-corner", "edge-midpoints"}:
        raise ValueError(f"Unknown registration set: {mark_set}")
    if style == "none":
        return []

    if mark_set == "three-point":
        if len(candidates) < 3:
            raise ValueError(
                "No material waste room for three registration marks outside the border"
            )
        first = min(candidates, key=lambda point: (point[1], point[0]))
        second = max(
            candidates,
            key=lambda point: math.hypot(
                point[0] - first[0], point[1] - first[1]
            ),
        )
        third = max(
            candidates,
            key=lambda point: _triangle_area(first, second, point),
        )
        if _triangle_area(first, second, third) <= _EPSILON:
            raise ValueError("Registration points are collinear")
        points = [first, second, third]
        radii = (size * 0.5, size * 0.65, size * 0.8)
    elif mark_set == "four-corner":
        points = _select_four_corner(candidates)
        if len(points) < 4:
            raise ValueError(
                "No material waste room for four registration marks outside the border"
            )
        radii = (size * 0.5, size * 0.6, size * 0.7, size * 0.8)
    else:
        points = _select_edge_midpoints(candidates, material, margin)
        if len(points) < 4:
            raise ValueError(
                "No material waste room for four registration marks outside the border"
            )
        radii = (size * 0.5, size * 0.6, size * 0.7, size * 0.8)

    return [
        RegistrationMark(
            point,
            radius,
            _mark_shape(style, point, size, radius),
        )
        for point, radius in zip(points, radii)
    ]


def mirror_point(point: Point, axis_x: float, offset_x: float = 0.0) -> Point:
    return (2.0 * axis_x - point[0] + offset_x, point[1])


def mirror_polygon(
    polygon: Polygon, axis_x: float, offset_x: float = 0.0
) -> Polygon:
    return tuple(mirror_point(point, axis_x, offset_x) for point in polygon)


def mirror_segments(
    segments: list[Segment], axis_x: float, offset_x: float = 0.0
) -> list[Segment]:
    return [
        (
            mirror_point(segment[0], axis_x, offset_x),
            mirror_point(segment[1], axis_x, offset_x),
        )
        for segment in segments
    ]


def build_two_sided(
    material: Polygon,
    borders: list[Polygon],
    fabrication_m: list[Segment],
    fabrication_v: list[Segment],
    registration_size: float = 3.0,
    registration_margin: float = 5.0,
    registration_style: str = "circle",
    registration_set: str = "three-point",
    view_gap: float = 50.0,
) -> TwoSidedResult:
    if not borders:
        raise ValueError("No placed borders")
    marks = place_registration(
        material,
        borders,
        registration_size,
        registration_margin,
        style=registration_style,
        mark_set=registration_set,
    )
    registration_shapes = [mark.shape for mark in marks]
    front_cut = list(borders) + registration_shapes
    material_bounds = (
        min(point[0] for point in material),
        min(point[1] for point in material),
        max(point[0] for point in material),
        max(point[1] for point in material),
    )
    axis_x = (material_bounds[0] + material_bounds[2]) * 0.5
    width = material_bounds[2] - material_bounds[0]
    offset_x = width + view_gap
    back_cut = [
        mirror_polygon(polygon, axis_x, offset_x)
        for polygon in front_cut
    ]
    front_mountain = list(fabrication_m)
    back_valley = mirror_segments(fabrication_v, axis_x, offset_x)
    front_valley = list(fabrication_v)
    back_mountain = mirror_segments(fabrication_m, axis_x, offset_x)
    report_lines = [
        "TWO-SIDED FABRICATION",
        f"Registration marks: {len(marks)} cut-through marks in waste",
        (
            f"Registration: {registration_style} / {registration_set}; "
            f"size {registration_size:.1f} mm"
        ),
        f"Flip axis: vertical centreline at X={axis_x:.1f} mm",
        f"Front cut polygons: {len(front_cut)}",
        f"Back cut polygons: {len(back_cut)}",
        f"Front mountain segments: {len(front_mountain)}",
        f"Back valley segments: {len(back_valley)}",
        f"Front valley segments: {len(front_valley)}",
        f"Back mountain segments: {len(back_mountain)}",
        "Cut layer: border + registration. Score layer: crease lines.",
        "Back view is mirrored about the vertical centreline and translated for side-by-side display.",
    ]
    return TwoSidedResult(
        registration=marks,
        front_cut=front_cut,
        back_cut=back_cut,
        front_mountain=front_mountain,
        back_valley=back_valley,
        front_valley=front_valley,
        back_mountain=back_mountain,
        report="\n".join(report_lines),
    )
