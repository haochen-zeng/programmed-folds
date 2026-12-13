from __future__ import annotations

import math

Point = tuple[float, float]
Segment = tuple[Point, Point]

_EPSILON = 1e-9


def _points_close(a: Point, b: Point, tolerance: float) -> bool:
    return math.isclose(a[0], b[0], abs_tol=tolerance) and math.isclose(
        a[1], b[1], abs_tol=tolerance
    )


def _intersection_detail(first: Segment, second: Segment, tolerance: float):
    p, p2 = first
    q, q2 = second
    dx1 = p2[0] - p[0]
    dy1 = p2[1] - p[1]
    dx2 = q2[0] - q[0]
    dy2 = q2[1] - q[1]
    denominator = dx1 * dy2 - dy1 * dx2
    if abs(denominator) <= _EPSILON:
        return None
    qpx = q[0] - p[0]
    qpy = q[1] - p[1]
    t = (qpx * dy2 - qpy * dx2) / denominator
    u = (qpx * dy1 - qpy * dx1) / denominator
    if (
        -tolerance <= t <= 1.0 + tolerance
        and -tolerance <= u <= 1.0 + tolerance
    ):
        return (p[0] + t * dx1, p[1] + t * dy1), t, u
    return None


def split_segments(
    segments: list[Segment], tolerance: float = 1e-7
) -> list[tuple[Segment, int]]:
    parameters = [[0.0, 1.0] for _ in segments]
    for first_index in range(len(segments)):
        for second_index in range(first_index + 1, len(segments)):
            detail = _intersection_detail(
                segments[first_index], segments[second_index], tolerance
            )
            if detail is None:
                continue
            _, t, u = detail
            parameters[first_index].append(min(1.0, max(0.0, t)))
            parameters[second_index].append(min(1.0, max(0.0, u)))

    output = []
    for index, (segment, values) in enumerate(zip(segments, parameters)):
        unique = []
        for value in sorted(values):
            if not unique or abs(value - unique[-1]) > 1e-9:
                unique.append(value)
        a, b = segment
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        for start_parameter, end_parameter in zip(unique, unique[1:]):
            if end_parameter - start_parameter <= 1e-9:
                continue
            start = (
                a[0] + dx * start_parameter,
                a[1] + dy * start_parameter,
            )
            end = (a[0] + dx * end_parameter, a[1] + dy * end_parameter)
            if math.hypot(end[0] - start[0], end[1] - start[1]) > tolerance:
                output.append(((start, end), index))
    return output


def _segment_angle(segment: Segment) -> float:
    a, b = segment
    angle = math.atan2(b[1] - a[1], b[0] - a[0])
    if angle < 0:
        angle += math.pi
    if angle >= math.pi:
        angle -= math.pi
    return angle


def _add_center(records, point, indices, tolerance):
    for record in records:
        if _points_close(record["point"], point, tolerance):
            record["indices"].update(indices)
            return
    records.append({"point": point, "indices": set(indices)})


def analyze_intersections(
    segments: list[Segment],
    max_lines: int,
    min_angle_degrees: float,
    tolerance: float = 1e-6,
) -> dict:
    records = []
    for first_index in range(len(segments)):
        for second_index in range(first_index + 1, len(segments)):
            detail = _intersection_detail(
                segments[first_index], segments[second_index], tolerance
            )
            if detail is None:
                continue
            point, _, _ = detail
            _add_center(
                records,
                point,
                (first_index, second_index),
                tolerance,
            )

    for record in records:
        angles = sorted(
            {
                round(_segment_angle(segments[index]), 10)
                for index in record["indices"]
            }
        )
        minimum = None
        for first in range(len(angles)):
            for second in range(first + 1, len(angles)):
                difference = math.degrees(abs(angles[first] - angles[second]))
                if difference > 90.0:
                    difference = 180.0 - difference
                minimum = difference if minimum is None else min(minimum, difference)
        record["valence"] = len(record["indices"])
        record["minimumAngleDegrees"] = minimum

    for record in records:
        others = [
            segment
            for index, segment in enumerate(segments)
            if index not in record["indices"]
        ]
        minimum_distance = min(
            (point_segment_distance(record["point"], segment) for segment in others),
            default=float("inf"),
        )
        record["vertexClearance"] = minimum_distance

    too_many = [record for record in records if record["valence"] > max_lines]
    acute = [
        record
        for record in records
        if record["valence"] >= 2
        and record["minimumAngleDegrees"] is not None
        and record["minimumAngleDegrees"] <= min_angle_degrees
    ]
    vertex_close = [
        record
        for record in records
        if record["vertexClearance"] != float("inf")
    ]
    return {
        "intersectionCount": len(records),
        "records": records,
        "maxValence": max((record["valence"] for record in records), default=0),
        "tooManyCount": len(too_many),
        "tooManyPoints": [record["point"] for record in too_many],
        "acuteCount": len(acute),
        "acutePoints": [record["point"] for record in acute],
        "vertexCloseRecords": vertex_close,
    }


def point_segment_distance(point: Point, segment: Segment) -> float:
    a, b = segment
    abx = b[0] - a[0]
    aby = b[1] - a[1]
    denominator = abx * abx + aby * aby
    if denominator <= _EPSILON:
        return math.hypot(point[0] - a[0], point[1] - a[1])
    t = ((point[0] - a[0]) * abx + (point[1] - a[1]) * aby) / denominator
    t = max(0.0, min(1.0, t))
    closest = (a[0] + abx * t, a[1] + aby * t)
    return math.hypot(point[0] - closest[0], point[1] - closest[1])


def _closest_point_on_segment(point: Point, segment: Segment) -> Point:
    a, b = segment
    abx = b[0] - a[0]
    aby = b[1] - a[1]
    denominator = abx * abx + aby * aby
    if denominator <= _EPSILON:
        return a
    t = ((point[0] - a[0]) * abx + (point[1] - a[1]) * aby) / denominator
    t = max(0.0, min(1.0, t))
    return (a[0] + abx * t, a[1] + aby * t)


def closest_segment_candidates(
    first: Segment, second: Segment
) -> list[tuple[Point, Point, float]]:
    candidates = [
        (first[0], _closest_point_on_segment(first[0], second)),
        (first[1], _closest_point_on_segment(first[1], second)),
        (_closest_point_on_segment(second[0], first), second[0]),
        (_closest_point_on_segment(second[1], first), second[1]),
    ]
    distances = [
        math.hypot(pair[0][0] - pair[1][0], pair[0][1] - pair[1][1])
        for pair in candidates
    ]
    best = min(distances)
    return [
        (point, other, distance)
        for (point, other), distance in zip(candidates, distances)
        if distance <= best + 1e-9
    ]


def closest_segment_points(
    first: Segment, second: Segment
) -> tuple[Point, Point, float]:
    return closest_segment_candidates(first, second)[0]


def segment_distance(first: Segment, second: Segment) -> float:
    return closest_segment_points(first, second)[2]


def _is_endpoint(point: Point, segment: Segment, tolerance: float) -> bool:
    return (
        math.hypot(point[0] - segment[0][0], point[1] - segment[0][1])
        <= tolerance
        or math.hypot(point[0] - segment[1][0], point[1] - segment[1][1])
        <= tolerance
    )


def _near_boundary(
    point: Point,
    boundaries: list[Segment] | None,
    tolerance: float,
) -> bool:
    if not boundaries:
        return False
    return any(
        point_segment_distance(point, boundary) <= tolerance
        for boundary in boundaries
    )


def _acute_direction_angle_degrees(first: Segment, second: Segment) -> float:
    ax = first[1][0] - first[0][0]
    ay = first[1][1] - first[0][1]
    bx = second[1][0] - second[0][0]
    by = second[1][1] - second[0][1]
    first_length = math.hypot(ax, ay)
    second_length = math.hypot(bx, by)
    if first_length <= _EPSILON or second_length <= _EPSILON:
        return 0.0
    cosine = abs(
        (ax * bx + ay * by) / (first_length * second_length)
    )
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def _trimmed_at_boundary(
    first: Segment,
    second: Segment,
    first_point: Point,
    second_point: Point,
    boundaries: list[Segment] | None,
    tolerance: float,
) -> bool:
    """True when the closest approach is two crease ends on the trim boundary.

    Fabrication trimming shortens creases that cross the inward boundary.
    Two separate creases can then end a fraction of a millimetre apart at
    that boundary without being a spacing risk. Only ignore the pair when
    both closest points are segment endpoints lying on the boundary and the
    creases diverge into the region; nearly parallel creases are measured
    because they stay close along their length.
    """
    if not boundaries:
        return False
    if _acute_direction_angle_degrees(first, second) <= 10.0:
        return False
    return (
        _is_endpoint(first_point, first, tolerance)
        and _is_endpoint(second_point, second, tolerance)
        and _near_boundary(first_point, boundaries, tolerance)
        and _near_boundary(second_point, boundaries, tolerance)
    )


class _ExclusionIndex:
    def __init__(self, centers, radius, tolerance):
        self.limit = radius + tolerance if centers and radius > 0 else 0.0
        self.cells = {}
        self.cell_size = self.limit
        if self.limit <= 0:
            return
        for center in centers:
            self.cells.setdefault(self._key(center), []).append(center)

    def _key(self, point):
        return (
            int(math.floor(point[0] / self.cell_size)),
            int(math.floor(point[1] / self.cell_size)),
        )

    def contains(self, point):
        if not self.cells:
            return False
        x, y = self._key(point)
        for offset_x in (-1, 0, 1):
            for offset_y in (-1, 0, 1):
                for center in self.cells.get(
                    (x + offset_x, y + offset_y), ()
                ):
                    if (
                        math.hypot(
                            point[0] - center[0], point[1] - center[1]
                        )
                        <= self.limit
                    ):
                        return True
        return False


def _near_exclusion(
    point: Point,
    exclusions: _ExclusionIndex | None,
) -> bool:
    return bool(exclusions and exclusions.contains(point))


def _pair_excluded(
    first: Segment,
    second: Segment,
    candidates: list[tuple[Point, Point, float]],
    exclusions: _ExclusionIndex,
    boundaries: list[Segment] | None,
    tolerance: float,
) -> bool:
    """True only when every closest-approach pair is an intentional gap.

    Parallel creases can have several equally close point pairs. If even one
    of them is not explained by a trim void or a boundary-cut tip, the pair
    is a real close approach and must be reported.
    """
    for point, other, _ in candidates:
        if _near_exclusion(point, exclusions) or _near_exclusion(
            other, exclusions
        ):
            continue
        if _trimmed_at_boundary(
            first, second, point, other, boundaries, tolerance
        ):
            continue
        return False
    return True


def _segment_bounds(segment: Segment) -> tuple[float, float, float, float]:
    ax, ay = segment[0]
    bx, by = segment[1]
    return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))


def nearest_spacing(
    segments: list[Segment],
    tolerance: float = 1e-7,
    exclusion_centers: list[Point] | None = None,
    exclusion_radius: float = 0.0,
    exclusion_boundaries: list[Segment] | None = None,
) -> float | None:
    best = None
    exclusions = _ExclusionIndex(
        exclusion_centers or [], exclusion_radius, tolerance
    )
    bounds = [_segment_bounds(segment) for segment in segments]
    order = sorted(range(len(segments)), key=lambda index: bounds[index][0])
    for position, first_index in enumerate(order):
        first_min_x, first_min_y, first_max_x, first_max_y = bounds[
            first_index
        ]
        for offset in range(position + 1, len(order)):
            second_index = order[offset]
            second_min_x, second_min_y, second_max_x, second_max_y = bounds[
                second_index
            ]
            if best is not None and second_min_x - first_max_x >= best:
                break
            if (
                second_min_y - first_max_y >= (best or float("inf"))
                or first_min_y - second_max_y >= (best or float("inf"))
            ):
                continue
            first = segments[first_index]
            second = segments[second_index]
            if _intersection_detail(first, second, tolerance) is not None:
                continue
            candidates = closest_segment_candidates(first, second)
            distance = candidates[0][2]
            if distance <= tolerance:
                continue
            if _pair_excluded(
                first,
                second,
                candidates,
                exclusions,
                exclusion_boundaries,
                tolerance,
            ):
                continue
            best = distance if best is None else min(best, distance)
    return best


minimum_spacing = nearest_spacing


def close_spacing_pairs(
    segments: list[Segment],
    minimum_spacing: float,
    tolerance: float = 1e-7,
    exclusion_centers: list[Point] | None = None,
    exclusion_radius: float = 0.0,
    exclusion_boundaries: list[Segment] | None = None,
) -> list[tuple[Segment, Segment, float]]:
    pairs = []
    exclusions = _ExclusionIndex(
        exclusion_centers or [], exclusion_radius, tolerance
    )
    bounds = [_segment_bounds(segment) for segment in segments]
    order = sorted(range(len(segments)), key=lambda index: bounds[index][0])
    for position, first_index in enumerate(order):
        first_min_x, first_min_y, first_max_x, first_max_y = bounds[
            first_index
        ]
        for offset in range(position + 1, len(order)):
            second_index = order[offset]
            second_min_x, second_min_y, second_max_x, second_max_y = bounds[
                second_index
            ]
            if second_min_x - first_max_x >= minimum_spacing:
                break
            if (
                second_min_y - first_max_y >= minimum_spacing
                or first_min_y - second_max_y >= minimum_spacing
            ):
                continue
            first = segments[first_index]
            second = segments[second_index]
            if (
                _intersection_detail(first, second, tolerance) is not None
            ):
                continue
            candidates = closest_segment_candidates(first, second)
            distance = candidates[0][2]
            if not (tolerance < distance < minimum_spacing):
                continue
            if _pair_excluded(
                first,
                second,
                candidates,
                exclusions,
                exclusion_boundaries,
                tolerance,
            ):
                continue
            pairs.append((first, second, distance))
    return pairs


def validate_segments(
    segments: list[Segment],
    max_lines: int,
    min_angle_degrees: float,
    minimum_segment_length: float,
    maximum_segment_length: float,
    minimum_spacing: float,
    minimum_vertex_clearance: float,
    tolerance: float = 1e-6,
    analysis_segments: list[Segment] | None = None,
    exclusion_centers: list[Point] | None = None,
    exclusion_radius: float = 0.0,
    exclusion_boundaries: list[Segment] | None = None,
) -> dict:
    pieces = split_segments(segments, tolerance)
    intersection_segments = (
        segments if analysis_segments is None else analysis_segments
    )
    lengths = [
        math.hypot(segment[1][0] - segment[0][0], segment[1][1] - segment[0][1])
        for segment, _ in pieces
    ]
    short_segments = [
        segment
        for segment, _ in pieces
        if math.hypot(
            segment[1][0] - segment[0][0], segment[1][1] - segment[0][1]
        )
        < minimum_segment_length
    ]
    long_segments = [
        segment
        for segment, _ in pieces
        if math.hypot(
            segment[1][0] - segment[0][0], segment[1][1] - segment[0][1]
        )
        > maximum_segment_length
    ]
    intersection = analyze_intersections(
        intersection_segments, max_lines, min_angle_degrees, tolerance
    )
    spacing = close_spacing_pairs(
        segments,
        minimum_spacing,
        tolerance,
        exclusion_centers=exclusion_centers,
        exclusion_radius=exclusion_radius,
        exclusion_boundaries=exclusion_boundaries,
    )
    close_segments = []
    for first, second, _ in spacing:
        if first not in close_segments:
            close_segments.append(first)
        if second not in close_segments:
            close_segments.append(second)

    vertex_close = [
        record
        for record in intersection["vertexCloseRecords"]
        if record["vertexClearance"] < minimum_vertex_clearance
    ]
    stress_points = []
    for point in (
        intersection["tooManyPoints"] + intersection["acutePoints"]
    ):
        if not any(_points_close(point, other, tolerance) for other in stress_points):
            stress_points.append(point)

    return {
        "segments": segments,
        "splitPieces": pieces,
        "intersectionCount": intersection["intersectionCount"],
        "intersectionRecords": intersection["records"],
        "maxValence": intersection["maxValence"],
        "tooManyCount": intersection["tooManyCount"],
        "tooManyPoints": intersection["tooManyPoints"],
        "acuteCount": intersection["acuteCount"],
        "acutePoints": intersection["acutePoints"],
        "stressCount": len(stress_points),
        "stressPoints": stress_points,
        "shortSegments": short_segments,
        "longSegments": long_segments,
        "closeSpacingPairs": spacing,
        "closeSegments": close_segments,
        "vertexClearanceCount": len(vertex_close),
        "vertexClearancePoints": [record["point"] for record in vertex_close],
        "minimumVertexClearance": min(
            (
                record["vertexClearance"]
                for record in intersection["vertexCloseRecords"]
            ),
            default=None,
        ),
        "minimumSegmentLength": min(lengths) if lengths else 0.0,
        "maximumSegmentLength": max(lengths) if lengths else 0.0,
        "minimumSpacing": nearest_spacing(
            segments,
            tolerance,
            exclusion_centers=exclusion_centers,
            exclusion_radius=exclusion_radius,
            exclusion_boundaries=exclusion_boundaries,
        ),
    }
