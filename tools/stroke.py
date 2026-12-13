"""Closed stroke outlines for fabrication score lines.

The master crease field stays as centerlines. Fabrication scores can be
represented as closed outlines with either square or round end caps.
"""

from __future__ import annotations

import math

Point = tuple[float, float]
Segment = tuple[Point, Point]
Polygon = list[Point]

END_STYLES = {"none", "square", "round"}


def _unit(segment: Segment) -> tuple[float, float, float]:
    dx = segment[1][0] - segment[0][0]
    dy = segment[1][1] - segment[0][1]
    length = math.hypot(dx, dy)
    if length <= 1e-12:
        return 0.0, 0.0, 0.0
    return dx / length, dy / length, length


def _arc_points(
    center: Point,
    ux: float,
    uy: float,
    nx: float,
    ny: float,
    radius: float,
    start_angle: float,
    end_angle: float,
    segments: int,
) -> list[Point]:
    points = []
    for index in range(segments + 1):
        angle = start_angle + (end_angle - start_angle) * index / segments
        cos_angle = math.cos(angle)
        sin_angle = math.sin(angle)
        points.append(
            (
                center[0] + radius * (cos_angle * ux + sin_angle * nx),
                center[1] + radius * (cos_angle * uy + sin_angle * ny),
            )
        )
    return points


def stroke_polygon(
    segment: Segment,
    width: float,
    end_style: str,
    arc_segments: int = 12,
) -> Polygon:
    """Return a closed outline around one segment.

    ``width`` is the full stroke width. A square stroke extends half the
    width past each endpoint. A round stroke uses semicircular end caps.
    A zero-width or zero-length segment returns an empty polygon.
    """
    if width < 0:
        raise ValueError("Stroke width must not be negative")
    if end_style not in END_STYLES:
        raise ValueError(f"Unknown stroke end style: {end_style}")
    if width <= 0:
        return []

    ux, uy, length = _unit(segment)
    if length <= 1e-12:
        return []
    nx, ny = -uy, ux
    half = width * 0.5

    if end_style in {"none", "square"}:
        start = segment[0]
        end = segment[1]
        extension = half if end_style == "square" else 0.0
        return [
            (
                start[0] - ux * extension - nx * half,
                start[1] - uy * extension - ny * half,
            ),
            (
                end[0] + ux * extension - nx * half,
                end[1] + uy * extension - ny * half,
            ),
            (
                end[0] + ux * extension + nx * half,
                end[1] + uy * extension + ny * half,
            ),
            (
                start[0] - ux * extension + nx * half,
                start[1] - uy * extension + ny * half,
            ),
        ]

    arc_segments = max(2, int(arc_segments))
    start_cap = _arc_points(
        segment[0],
        ux,
        uy,
        nx,
        ny,
        half,
        math.pi * 0.5,
        math.pi * 1.5,
        arc_segments,
    )
    end_cap = _arc_points(
        segment[1],
        ux,
        uy,
        nx,
        ny,
        half,
        -math.pi * 0.5,
        math.pi * 0.5,
        arc_segments,
    )
    return start_cap + end_cap


def stroke_segments(
    segments: list[Segment],
    width: float,
    end_style: str,
    arc_segments: int = 12,
) -> list[Polygon]:
    if width <= 0:
        return []
    return [
        polygon
        for polygon in (
            stroke_polygon(segment, width, end_style, arc_segments)
            for segment in segments
        )
        if polygon
    ]
