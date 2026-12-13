from __future__ import annotations

import math
from collections import defaultdict

Point = tuple[float, float]
Segment = tuple[Point, Point]

_EPSILON = 1e-9


def _points_close(a: Point, b: Point, tolerance: float = 1e-7) -> bool:
    return math.isclose(a[0], b[0], abs_tol=tolerance) and math.isclose(
        a[1], b[1], abs_tol=tolerance
    )


def marker_segments(markers) -> list[Segment]:
    segments: list[Segment] = []
    for curve in markers:
        points = curve.points
        count = len(points) if curve.closed else len(points) - 1
        for index in range(count):
            a = points[index]
            b = points[(index + 1) % len(points)]
            if not _points_close(a, b):
                segments.append((a, b))
    return segments


def _clip_segment(a: Point, b: Point, region) -> Segment | None:
    x0, y0 = a
    x1, y1 = b
    dx = x1 - x0
    dy = y1 - y0
    p = (-dx, dx, -dy, dy)
    q = (
        x0 - region.min_x,
        region.max_x - x0,
        y0 - region.min_y,
        region.max_y - y0,
    )
    lower = 0.0
    upper = 1.0
    for p_value, q_value in zip(p, q):
        if abs(p_value) <= _EPSILON:
            if q_value < 0:
                return None
            continue
        ratio = q_value / p_value
        if p_value < 0:
            lower = max(lower, ratio)
        else:
            upper = min(upper, ratio)
        if lower > upper:
            return None
    return (
        (x0 + dx * lower, y0 + dy * lower),
        (x0 + dx * upper, y0 + dy * upper),
    )


def _merge_with_metadata(segments: list[Segment]):
    groups = defaultdict(list)
    for a, b in segments:
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        if abs(dx) <= _EPSILON and abs(dy) <= _EPSILON:
            continue
        angle = math.atan2(dy, dx)
        if angle < 0:
            angle += math.pi
        if angle >= math.pi:
            angle -= math.pi
        cosine = math.cos(angle)
        sine = math.sin(angle)
        offset = -sine * a[0] + cosine * a[1]
        t0 = cosine * a[0] + sine * a[1]
        t1 = cosine * b[0] + sine * b[1]
        key = (round(angle, 6), round(offset, 5))
        groups[key].append((min(t0, t1), max(t0, t1)))

    merged = []
    for (angle, offset), intervals in groups.items():
        intervals.sort()
        start, end = intervals[0]
        for next_start, next_end in intervals[1:]:
            if next_start <= end + 1e-6:
                end = max(end, next_end)
            else:
                merged.append((angle, offset, start, end))
                start, end = next_start, next_end
        merged.append((angle, offset, start, end))
    return merged


def _span_points(angle: float, offset: float, start: float, end: float) -> Segment:
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (
        (cosine * start - sine * offset, sine * start + cosine * offset),
        (cosine * end - sine * offset, sine * end + cosine * offset),
    )


def merge_collinear_segments(segments: list[Segment]) -> list[Segment]:
    return [
        _span_points(angle, offset, start, end)
        for angle, offset, start, end in _merge_with_metadata(segments)
    ]


def _is_rect_boundary_span(angle, offset, region) -> bool:
    cosine = math.cos(angle)
    sine = math.sin(angle)
    if math.isclose(sine, 0.0, abs_tol=1e-6):
        return math.isclose(offset, region.min_y, abs_tol=1e-6) or math.isclose(
            offset, region.max_y, abs_tol=1e-6
        )
    if math.isclose(cosine, 0.0, abs_tol=1e-6):
        x_coord = -offset
        return math.isclose(x_coord, region.min_x, abs_tol=1e-6) or math.isclose(
            x_coord, region.max_x, abs_tol=1e-6
        )
    return False


def tile_segments(
    markers: list[Segment], u: Point, v: Point, region
) -> list[Segment]:
    if not markers:
        return []
    marker_x = [point[0] for segment in markers for point in segment]
    marker_y = [point[1] for segment in markers for point in segment]
    min_x, max_x = min(marker_x), max(marker_x)
    min_y, max_y = min(marker_y), max(marker_y)

    determinant = u[0] * v[1] - u[1] * v[0]
    if abs(determinant) <= _EPSILON:
        raise ValueError("Lattice vectors must not be parallel")

    corners = [
        (region.min_x - max_x, region.min_y - max_y),
        (region.min_x - max_x, region.max_y - min_y),
        (region.max_x - min_x, region.min_y - max_y),
        (region.max_x - min_x, region.max_y - min_y),
    ]
    indices = []
    for x, y in corners:
        i = (x * v[1] - y * v[0]) / determinant
        j = (u[0] * y - u[1] * x) / determinant
        indices.append((i, j))
    i_min = math.floor(min(i for i, _ in indices)) - 1
    i_max = math.ceil(max(i for i, _ in indices)) + 1
    j_min = math.floor(min(j for _, j in indices)) - 1
    j_max = math.ceil(max(j for _, j in indices)) + 1

    clipped: list[Segment] = []
    for i in range(i_min, i_max + 1):
        for j in range(j_min, j_max + 1):
            dx = i * u[0] + j * v[0]
            dy = i * u[1] + j * v[1]
            for a, b in markers:
                piece = _clip_segment(
                    (a[0] + dx, a[1] + dy),
                    (b[0] + dx, b[1] + dy),
                    region,
                )
                if piece is not None:
                    clipped.append(piece)
    return clipped


def generate_rect_field(
    markers: list[Segment], u: Point, v: Point, region
) -> list[Segment]:
    merged = _merge_with_metadata(tile_segments(markers, u, v, region))
    filtered = [
        (angle, offset, start, end)
        for angle, offset, start, end in merged
        if not _is_rect_boundary_span(angle, offset, region)
    ]
    return [
        _span_points(angle, offset, start, end)
        for angle, offset, start, end in filtered
    ]


def segment_intersection(
    first: Segment, second: Segment, tolerance: float = 1e-7
) -> Point | None:
    p, p2 = first
    q, q2 = second
    r = (p2[0] - p[0], p2[1] - p[1])
    s = (q2[0] - q[0], q2[1] - q[1])
    denominator = r[0] * s[1] - r[1] * s[0]
    if abs(denominator) <= _EPSILON:
        return None
    qp = (q[0] - p[0], q[1] - p[1])
    t = (qp[0] * s[1] - qp[1] * s[0]) / denominator
    u = (qp[0] * r[1] - qp[1] * r[0]) / denominator
    if (
        -tolerance <= t <= 1.0 + tolerance
        and -tolerance <= u <= 1.0 + tolerance
    ):
        return (p[0] + t * r[0], p[1] + t * r[1])
    return None


def unique_intersection_centers(
    segments: list[Segment], tolerance: float = 1e-6
) -> list[Point]:
    centers: list[Point] = []
    for first_index in range(len(segments)):
        for second_index in range(first_index + 1, len(segments)):
            point = segment_intersection(
                segments[first_index], segments[second_index], tolerance
            )
            if point is None:
                continue
            if not any(_points_close(point, other, tolerance) for other in centers):
                centers.append(point)
    return centers


def _subtract_intervals(
    length: float, intervals: list[tuple[float, float]]
) -> list[tuple[float, float]]:
    if not intervals:
        return [(0.0, length)]
    intervals.sort()
    merged = []
    start, end = intervals[0]
    for next_start, next_end in intervals[1:]:
        if next_start <= end + 1e-9:
            end = max(end, next_end)
        else:
            merged.append((start, end))
            start, end = next_start, next_end
    merged.append((start, end))

    residual = []
    cursor = 0.0
    for start, end in merged:
        start = max(0.0, start)
        end = min(length, end)
        if start > cursor + 1e-9:
            residual.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < length - 1e-9:
        residual.append((cursor, length))
    return residual


def trim_segments_by_circles(
    segments: list[Segment], centers: list[Point], radius: float
) -> list[Segment]:
    if radius <= 0 or not centers:
        return list(segments)
    radius_squared = radius * radius
    output: list[Segment] = []
    for a, b in segments:
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        length = math.hypot(dx, dy)
        if length <= _EPSILON:
            continue
        ux = dx / length
        uy = dy / length
        intervals = []
        for center in centers:
            vx = center[0] - a[0]
            vy = center[1] - a[1]
            projection = vx * ux + vy * uy
            perpendicular = vx * vx + vy * vy - projection * projection
            if perpendicular >= radius_squared - 1e-12:
                continue
            half_chord = math.sqrt(max(0.0, radius_squared - perpendicular))
            start = projection - half_chord
            end = projection + half_chord
            if end < 0.0 or start > length:
                continue
            intervals.append((start, end))
        for start, end in _subtract_intervals(length, intervals):
            if end - start <= 1e-8:
                continue
            output.append(
                (
                    (a[0] + ux * start, a[1] + uy * start),
                    (a[0] + ux * end, a[1] + uy * end),
                )
            )
    return output
