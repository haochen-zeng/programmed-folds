from __future__ import annotations

import math
from dataclasses import dataclass

Point = tuple[float, float]
Polygon = tuple[Point, ...]

_EPSILON = 1e-9


@dataclass(frozen=True)
class NestPlacement:
    border_index: int
    points: Polygon
    angle_degrees: float
    offset: Point
    area: float


@dataclass(frozen=True)
class NestResult:
    placements: list[NestPlacement]
    unplaced: list[int]
    utilization: float
    report: str
    error: str = ""


def polygon_from_points(points: list[Point]) -> Polygon:
    cleaned: list[Point] = []
    for point in points:
        if not cleaned or not _points_close(point, cleaned[-1]):
            cleaned.append((float(point[0]), float(point[1])))
    if len(cleaned) > 1 and _points_close(cleaned[0], cleaned[-1]):
        cleaned.pop()
    if len(cleaned) < 3:
        raise ValueError("Polygon needs at least three distinct points")
    return tuple(cleaned)


def _points_close(a: Point, b: Point, tolerance: float = 1e-7) -> bool:
    return math.isclose(a[0], b[0], abs_tol=tolerance) and math.isclose(
        a[1], b[1], abs_tol=tolerance
    )


def polygon_area(points: Polygon) -> float:
    area = 0.0
    for first, second in zip(points, points[1:] + points[:1]):
        area += first[0] * second[1] - second[0] * first[1]
    return abs(area) * 0.5


def polygon_bounds(points: Polygon) -> tuple[float, float, float, float]:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (min(xs), min(ys), max(xs), max(ys))


def point_in_polygon(point: Point, polygon: Polygon) -> bool:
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


def _orientation(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: Point, b: Point, c: Point) -> bool:
    return (
        min(a[0], b[0]) - _EPSILON <= c[0] <= max(a[0], b[0]) + _EPSILON
        and min(a[1], b[1]) - _EPSILON <= c[1] <= max(a[1], b[1]) + _EPSILON
    )


def segments_intersect(
    first: tuple[Point, Point],
    second: tuple[Point, Point],
) -> bool:
    a, b = first
    c, d = second
    o1 = _orientation(a, b, c)
    o2 = _orientation(a, b, d)
    o3 = _orientation(c, d, a)
    o4 = _orientation(c, d, b)
    if o1 * o2 < -_EPSILON and o3 * o4 < -_EPSILON:
        return True
    if abs(o1) <= _EPSILON and _on_segment(a, b, c):
        return True
    if abs(o2) <= _EPSILON and _on_segment(a, b, d):
        return True
    if abs(o3) <= _EPSILON and _on_segment(c, d, a):
        return True
    if abs(o4) <= _EPSILON and _on_segment(c, d, b):
        return True
    return False


def _segment_distance(first: tuple[Point, Point], second: tuple[Point, Point]) -> float:
    def point_segment(point: Point, segment: tuple[Point, Point]) -> float:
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

    return min(
        point_segment(first[0], second),
        point_segment(first[1], second),
        point_segment(second[0], first),
        point_segment(second[1], first),
    )


def _polygon_edges(points: Polygon) -> list[tuple[Point, Point]]:
    return list(zip(points, points[1:] + points[:1]))


def _rotate(point: Point, angle: float) -> Point:
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (
        point[0] * cosine - point[1] * sine,
        point[0] * sine + point[1] * cosine,
    )


def rotate_polygon(points: Polygon, angle_degrees: float) -> Polygon:
    angle = math.radians(angle_degrees)
    return tuple(_rotate(point, angle) for point in points)


def translate_polygon(points: Polygon, offset: Point) -> Polygon:
    return tuple((point[0] + offset[0], point[1] + offset[1]) for point in points)


def _inside_material(
    border: Polygon,
    material: Polygon,
    spacing: float,
) -> bool:
    if not all(point_in_polygon(point, material) for point in border):
        return False
    border_edges = _polygon_edges(border)
    material_edges = _polygon_edges(material)
    for border_edge in border_edges:
        for material_edge in material_edges:
            if segments_intersect(border_edge, material_edge):
                return False
            if _segment_distance(border_edge, material_edge) < spacing:
                return False
    return True


def _overlaps_placed(
    border: Polygon,
    placed: list[Polygon],
    spacing: float,
) -> bool:
    border_edges = _polygon_edges(border)
    for other in placed:
        other_edges = _polygon_edges(other)
        if any(point_in_polygon(point, other) for point in border):
            return True
        if any(point_in_polygon(point, border) for point in other):
            return True
        for border_edge in border_edges:
            for other_edge in other_edges:
                if segments_intersect(border_edge, other_edge):
                    return True
                if _segment_distance(border_edge, other_edge) < spacing:
                    return True
    return False


def _inset_bed(bed: tuple[float, float, float, float], margin: float):
    x0, y0, x1, y1 = bed
    return (x0 + margin, y0 + margin, x1 - margin, y1 - margin)


def place_borders(
    material: Polygon,
    borders: list[Polygon],
    bed_width: float,
    bed_height: float,
    spacing: float = 1.5,
    angle_step: float = 15.0,
    grid_step: float = 5.0,
    cancel: bool = False,
) -> NestResult:
    if cancel:
        return NestResult([], list(range(len(borders))), 0.0, "", "Cancelled")
    if bed_width <= 0 or bed_height <= 0:
        raise ValueError("Bed width and height must be positive")
    material_bounds = polygon_bounds(material)
    if (
        material_bounds[0] < -_EPSILON
        or material_bounds[1] < -_EPSILON
        or material_bounds[2] > bed_width + _EPSILON
        or material_bounds[3] > bed_height + _EPSILON
    ):
        raise ValueError("Material curve does not fit inside the machine bed")
    if spacing < 0:
        raise ValueError("Spacing must not be negative")
    if angle_step <= 0 or grid_step <= 0:
        raise ValueError("Angle step and grid step must be positive")

    order = sorted(
        range(len(borders)),
        key=lambda index: polygon_area(borders[index]),
        reverse=True,
    )
    placements: list[NestPlacement] = []
    placed_polygons: list[Polygon] = []
    unplaced: list[int] = []
    angles = [
        index * angle_step for index in range(int(round(360.0 / angle_step)))
    ]
    if 0.0 not in angles:
        angles.insert(0, 0.0)

    for border_index in order:
        source = borders[border_index]
        best = None
        for angle in angles:
            rotated = rotate_polygon(source, angle)
            x0, y0, x1, y1 = polygon_bounds(rotated)
            width = x1 - x0
            height = y1 - y0
            if width > bed_width or height > bed_height:
                continue
            start_x = math.ceil(material_bounds[0] / grid_step) * grid_step
            start_y = math.ceil(material_bounds[1] / grid_step) * grid_step
            max_x = material_bounds[2] - width
            max_y = material_bounds[3] - height
            y = start_y
            while y <= max_y + _EPSILON:
                x = start_x
                while x <= max_x + _EPSILON:
                    candidate = translate_polygon(rotated, (x - x0, y - y0))
                    if _inside_material(candidate, material, spacing) and not _overlaps_placed(
                        candidate, placed_polygons, spacing
                    ):
                        best = NestPlacement(
                            border_index,
                            candidate,
                            angle,
                            (x - x0, y - y0),
                            polygon_area(source),
                        )
                        break
                    x += grid_step
                if best is not None:
                    break
                y += grid_step
            if best is not None:
                break
        if best is None:
            unplaced.append(border_index)
        else:
            placements.append(best)
            placed_polygons.append(best.points)

    material_area = polygon_area(material)
    placed_area = sum(placement.area for placement in placements)
    utilization = placed_area / material_area if material_area > 0 else 0.0
    report_lines = [
        f"Material area: {material_area:.1f} mm2",
        f"Placed borders: {len(placements)} / {len(borders)}",
        f"Unplaced borders: {len(unplaced)}",
        f"Utilisation: {utilization * 100.0:.1f}%",
        f"Bed: {bed_width:.1f} x {bed_height:.1f} mm",
        f"Spacing: {spacing:.2f} mm; rotation step {angle_step:g} deg; grid step {grid_step:g} mm",
    ]
    if unplaced:
        report_lines.append(
            "Unplaced indices: " + ", ".join(str(index + 1) for index in unplaced)
        )
        report_lines.append(
            "Feedback: enlarge material, reduce border count, allow more rotation, "
            "reduce spacing, or cancel the solve to keep the last valid layout."
        )
    return NestResult(
        placements=placements,
        unplaced=unplaced,
        utilization=utilization,
        report="\n".join(report_lines),
    )
