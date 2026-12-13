from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

Point = tuple[float, float]
_TOKEN_PATTERN = re.compile(
    r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
)
_EPSILON = 1e-9


@dataclass
class Rect:
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    def __post_init__(self) -> None:
        if self.max_x < self.min_x or self.max_y < self.min_y:
            raise ValueError("Rect maximum must not be less than minimum")

    def contains(self, point: Point, tolerance: float = _EPSILON) -> bool:
        x, y = point
        return (
            self.min_x - tolerance <= x <= self.max_x + tolerance
            and self.min_y - tolerance <= y <= self.max_y + tolerance
        )


@dataclass
class Subpath:
    points: list[Point]
    closed: bool = False


@dataclass
class Polyline:
    points: list[Point]
    closed: bool = False


@dataclass
class SvgPath:
    stroke: str
    subpaths: list[Subpath] = field(default_factory=list)


@dataclass
class SvgDocument:
    width: float
    height: float
    paths: list[SvgPath] = field(default_factory=list)


@dataclass
class PatternRecord:
    pattern_id: str
    name: str
    source_width: float
    source_height: float
    mountain: list[Polyline]
    valley: list[Polyline]
    boundary: Polyline
    unit_mountain: list[Polyline]
    unit_valley: list[Polyline]
    repeat_width: float
    repeat_height: float
    repeat_vector_a: Point
    repeat_vector_b: Point


def _number(value: str) -> float:
    return float(value)


def _tokenize_path(data: str) -> list[str]:
    tokens = _TOKEN_PATTERN.findall(data)
    if "".join(tokens).replace(" ", "") != re.sub(r"[\s,]+", "", data):
        raise ValueError("Unsupported SVG path syntax")
    return tokens


def _parse_path_data(data: str) -> list[Subpath]:
    tokens = _tokenize_path(data)
    subpaths: list[Subpath] = []
    current_points: list[Point] = []
    current: Point | None = None
    start: Point | None = None
    index = 0
    command: str | None = None

    def flush(closed: bool = False) -> None:
        nonlocal current_points
        if len(current_points) >= 2:
            points = list(current_points)
            if closed and len(points) > 2 and points[-1] == points[0]:
                points.pop()
            subpaths.append(Subpath(points, closed))
        current_points = []

    while index < len(tokens):
        token = tokens[index]
        if token.isalpha():
            command = token
            index += 1
            if command in "Zz":
                if current is None or start is None or len(current_points) < 2:
                    raise ValueError("SVG close command without an open subpath")
                flush(closed=True)
                current = start
                start = None
                command = None
            continue
        if command is None:
            raise ValueError("SVG path data must start with a command")

        relative = command.islower()
        upper = command.upper()
        if upper not in {"M", "L", "H", "V"}:
            raise ValueError(f"Unsupported SVG command: {command}")

        if upper == "M":
            if index + 1 >= len(tokens):
                raise ValueError("SVG M command requires two coordinates")
            x = _number(tokens[index])
            y = _number(tokens[index + 1])
            index += 2
            if relative and current is not None:
                x += current[0]
                y += current[1]
            flush()
            current = (x, y)
            start = current
            current_points = [current]
            command = "l" if relative else "L"
            continue

        if upper == "L":
            if index + 1 >= len(tokens):
                raise ValueError("SVG L command requires two coordinates")
            x = _number(tokens[index])
            y = _number(tokens[index + 1])
            index += 2
            if relative and current is not None:
                x += current[0]
                y += current[1]
            current = (x, y)
            current_points.append(current)
            continue

        if upper == "H":
            if index >= len(tokens):
                raise ValueError("SVG H command requires one coordinate")
            x = _number(tokens[index])
            index += 1
            if relative and current is not None:
                x += current[0]
            if current is None:
                raise ValueError("SVG H command requires an active point")
            current = (x, current[1])
            current_points.append(current)
            continue

        if index >= len(tokens):
            raise ValueError("SVG V command requires one coordinate")
        y = _number(tokens[index])
        index += 1
        if relative and current is not None:
            y += current[1]
        if current is None:
            raise ValueError("SVG V command requires an active point")
        current = (current[0], y)
        current_points.append(current)

    flush()
    return subpaths


def parse_svg(path: Path) -> SvgDocument:
    root = ET.parse(path).getroot()
    try:
        width = float(root.attrib["width"])
        height = float(root.attrib["height"])
    except KeyError as exc:
        raise ValueError("SVG must define width and height") from exc

    document = SvgDocument(width=width, height=height)
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] != "path":
            continue
        data = element.attrib.get("d", "")
        if not data.strip():
            continue
        document.paths.append(
            SvgPath(
                stroke=element.attrib.get("stroke", "black"),
                subpaths=_parse_path_data(data),
            )
        )
    return document


def _lerp(a: Point, b: Point, t: float) -> Point:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _clip_segment(a: Point, b: Point, rect: Rect) -> tuple[Point, Point, float, float] | None:
    x0, y0 = a
    x1, y1 = b
    dx = x1 - x0
    dy = y1 - y0
    p = (-dx, dx, -dy, dy)
    q = (
        x0 - rect.min_x,
        rect.max_x - x0,
        y0 - rect.min_y,
        rect.max_y - y0,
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
    start = _lerp(a, b, lower)
    end = _lerp(a, b, upper)
    return start, end, lower, upper


def _points_close(a: Point, b: Point) -> bool:
    return math.isclose(a[0], b[0], abs_tol=1e-7) and math.isclose(
        a[1], b[1], abs_tol=1e-7
    )


def clip_polyline(points: Sequence[Point], closed: bool, rect: Rect) -> list[Polyline]:
    source = list(points)
    if closed and len(source) > 2 and _points_close(source[0], source[-1]):
        source.pop()
    if len(source) < 2:
        return []

    if all(rect.contains(point) for point in source):
        return [Polyline(source, closed)]

    segment_count = len(source) if closed else len(source) - 1
    visible: list[tuple[Point, Point, float, float]] = []
    for index in range(segment_count):
        a = source[index]
        b = source[(index + 1) % len(source)]
        clipped = _clip_segment(a, b, rect)
        if clipped is not None:
            visible.append(clipped)
    if not visible:
        return []

    runs: list[list[Point]] = []
    current_run: list[Point] = []
    previous_upper = -1.0
    for start, end, lower, upper in visible:
        joins_previous = (
            current_run
            and math.isclose(previous_upper, 1.0, abs_tol=1e-7)
            and math.isclose(lower, 0.0, abs_tol=1e-7)
            and _points_close(current_run[-1], start)
        )
        if not joins_previous:
            if current_run:
                runs.append(current_run)
            current_run = [start, end]
        else:
            current_run.append(end)
        previous_upper = upper
    if current_run:
        runs.append(current_run)

    if closed and len(runs) > 1 and _points_close(runs[-1][-1], runs[0][0]):
        runs[0] = runs[-1] + runs[0]
        runs.pop()

    return [Polyline(run, False) for run in runs if len(run) >= 2]


_PATTERN_FILES = {
    "yoshimura": ("yoshimura-m.svg", "yoshimura-v.svg"),
    "waterbomb": ("waterbomb-m.svg", "waterbomb-v.svg"),
    "miura": ("miura-m.svg", "miura-v.svg"),
    "kresling": ("kresling-m.svg", "kresling-v.svg"),
}
_PATTERN_NAMES = {
    "yoshimura": "Yoshimura",
    "waterbomb": "Waterbomb",
    "miura": "Miura",
    "kresling": "Kresling",
}
_RED_ROLE = {
    "yoshimura": {"m": "unique", "v": "unique"},
    "waterbomb": {"m": "unique", "v": "marker"},
    "miura": {"m": "marker", "v": "marker"},
    "kresling": {"m": "marker", "v": "marker"},
}
_REPEAT_SOURCE = {
    "yoshimura": (20.0, 20.0, (20.0, 0.0), (0.0, 20.0)),
    "waterbomb": (40.0, 20.0, (40.0, 0.0), (0.0, 20.0)),
    "miura": (40.0, 40.0, (40.0, 0.0), (0.0, 40.0)),
    "kresling": (20.0, 40.0, (20.0, 0.0), (0.0, 40.0)),
}


def _is_red(stroke: str) -> bool:
    return stroke.strip().lower() in {"red", "#ff0000"}


def _map_to_millimetres(
    points: Iterable[Point],
    source_height: float,
    target_size_mm: float,
    source_width: float,
) -> list[Point]:
    scale = target_size_mm / source_width
    return [(x * scale, (source_height - y) * scale) for x, y in points]


def to_millimetres(
    subpath: Subpath,
    source_width: float,
    source_height: float,
    target_size_mm: float,
) -> Polyline:
    return Polyline(
        _map_to_millimetres(
            subpath.points, source_height, target_size_mm, source_width
        ),
        subpath.closed,
    )


def _register_fold_set(
    document: SvgDocument,
    role: str,
    target_size_mm: float,
) -> tuple[list[Polyline], list[Polyline]]:
    source_rect = Rect(0.0, 0.0, document.width, document.height)
    full_geometry: list[Polyline] = []
    unit_markers: list[Polyline] = []
    for svg_path in document.paths:
        red = _is_red(svg_path.stroke)
        if red:
            for subpath in svg_path.subpaths:
                unit_markers.append(
                    to_millimetres(
                        subpath,
                        document.width,
                        document.height,
                        target_size_mm,
                    )
                )
            if role == "marker":
                continue
        for subpath in svg_path.subpaths:
            for clipped in clip_polyline(
                subpath.points, subpath.closed, source_rect
            ):
                full_geometry.append(
                    to_millimetres(
                        Subpath(clipped.points, clipped.closed),
                        document.width,
                        document.height,
                        target_size_mm,
                    )
                )
    return full_geometry, unit_markers


def build_library(
    source_dir: Path, target_size_mm: float = 64.0
) -> dict[str, PatternRecord]:
    if target_size_mm <= 0:
        raise ValueError("target_size_mm must be positive")

    library: dict[str, PatternRecord] = {}
    for pattern_id, (mountain_file, valley_file) in _PATTERN_FILES.items():
        mountain_document = parse_svg(Path(source_dir) / mountain_file)
        valley_document = parse_svg(Path(source_dir) / valley_file)
        for document in (mountain_document, valley_document):
            if not (
                math.isclose(document.width, 80.0)
                and math.isclose(document.height, 80.0)
            ):
                raise ValueError(
                    f"{pattern_id} source must be 80 x 80 units, "
                    f"got {document.width} x {document.height}"
                )

        mountain, unit_mountain = _register_fold_set(
            mountain_document,
            _RED_ROLE[pattern_id]["m"],
            target_size_mm,
        )
        valley, unit_valley = _register_fold_set(
            valley_document,
            _RED_ROLE[pattern_id]["v"],
            target_size_mm,
        )

        boundary = Polyline(
            [
                (0.0, 0.0),
                (target_size_mm, 0.0),
                (target_size_mm, target_size_mm),
                (0.0, target_size_mm),
            ],
            True,
        )
        scale = target_size_mm / 80.0
        repeat_width, repeat_height, vector_a, vector_b = _REPEAT_SOURCE[
            pattern_id
        ]
        library[pattern_id] = PatternRecord(
            pattern_id=pattern_id,
            name=_PATTERN_NAMES[pattern_id],
            source_width=80.0,
            source_height=80.0,
            mountain=mountain,
            valley=valley,
            boundary=boundary,
            unit_mountain=unit_mountain,
            unit_valley=unit_valley,
            repeat_width=repeat_width * scale,
            repeat_height=repeat_height * scale,
            repeat_vector_a=(vector_a[0] * scale, vector_a[1] * scale),
            repeat_vector_b=(vector_b[0] * scale, vector_b[1] * scale),
        )
    return library


def polyline_length(polyline: Polyline) -> float:
    points = polyline.points
    if len(points) < 2:
        return 0.0
    length = sum(
        math.hypot(b[0] - a[0], b[1] - a[1])
        for a, b in zip(points, points[1:])
    )
    if polyline.closed:
        length += math.hypot(
            points[0][0] - points[-1][0], points[0][1] - points[-1][1]
        )
    return length


def library_report(pattern: PatternRecord) -> dict:
    xs = [point[0] for point in pattern.boundary.points]
    ys = [point[1] for point in pattern.boundary.points]
    return {
        "patternId": pattern.pattern_id,
        "name": pattern.name,
        "mountainCount": len(pattern.mountain),
        "valleyCount": len(pattern.valley),
        "mountainLengthMm": sum(
            polyline_length(curve) for curve in pattern.mountain
        ),
        "valleyLengthMm": sum(
            polyline_length(curve) for curve in pattern.valley
        ),
        "widthMm": max(xs) - min(xs),
        "heightMm": max(ys) - min(ys),
    }
