from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path

import Rhino
from Rhino.Geometry import LineCurve, Point3d, PolylineCurve

try:
    from tools.nesting import (
        place_borders,
        polygon_bounds,
        polygon_from_points,
        translate_polygon,
    )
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


def _boolean(value, default=False):
    values = _flatten(value)
    if not values:
        return default
    return bool(_unwrap(values[0]))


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
    points = _polyline_points(curve)
    if points is None:
        parameters = curve.DivideByCount(samples, True)
        if parameters is None or len(parameters) < 3:
            raise ValueError("Could not sample a closed curve")
        points = [curve.PointAt(parameter) for parameter in parameters]
    clean = []
    for point in points:
        if abs(point.Z) > 1e-6:
            raise ValueError("Material and border curves must lie on world XY")
        clean.append((point.X / units_per_mm, point.Y / units_per_mm))
    return polygon_from_points(clean)


def _curves_from_polygons(polygons, units_per_mm):
    output = []
    for polygon in polygons:
        points = [
            Point3d(point[0] * units_per_mm, point[1] * units_per_mm, 0.0)
            for point in polygon
        ]
        points.append(points[0])
        output.append(PolylineCurve(Rhino.Geometry.Polyline(points)))
    return output


def _rectangle(width, height):
    return [
        (0.0, 0.0),
        (width, 0.0),
        (width, height),
        (0.0, height),
        (0.0, 0.0),
    ]


def _state_path():
    return Path(tempfile.gettempdir()) / "programmed_folds_nesting_last.json"


def _save_state(nest):
    try:
        payload = {
            "placements": [
                {
                    "points": [list(point) for point in placement.points],
                    "area": placement.area,
                    "angle": placement.angle_degrees,
                    "offset": list(placement.offset),
                }
                for placement in nest.placements
            ],
            "unplaced": list(nest.unplaced),
            "utilization": nest.utilization,
            "report": nest.report,
        }
        _state_path().write_text(
            json.dumps(payload), encoding="utf-8"
        )
    except Exception:
        pass


def _load_state():
    try:
        return json.loads(_state_path().read_text(encoding="utf-8"))
    except Exception:
        return None


_LAST_VALID = None


def process_nesting(
    material,
    borders,
    bed_width,
    bed_height,
    spacing,
    angle_step,
    grid_step,
    cancel,
    units_per_mm,
):
    global _LAST_VALID
    result = {
        "placed": [],
        "unplaced": [],
        "placed_count": 0,
        "unplaced_count": 0,
        "utilization_pct": 0.0,
        "report": "",
        "error": "",
        "material": [],
    }
    try:
        units = _scalar(units_per_mm)
        if units <= 0:
            raise ValueError("Model units per mm must be positive")
        material_curves = _curves(material)
        if len(material_curves) != 1:
            raise ValueError("Select exactly one closed material curve")
        border_curves = _curves(borders)
        if not border_curves:
            raise ValueError("Select at least one closed border curve")
        material_polygon = _polygon(material_curves[0], 128, units)
        border_polygons = [
            _polygon(curve, 64, units) for curve in border_curves
        ]
        material_bounds = polygon_bounds(material_polygon)
        offset = (-material_bounds[0], -material_bounds[1])
        material_polygon = translate_polygon(material_polygon, offset)
        border_polygons = [
            translate_polygon(polygon, offset)
            for polygon in border_polygons
        ]
        normalized_material = _curves_from_polygons(
            [material_polygon], units
        )
        if _boolean(cancel, False):
            state = _load_state()
            if state:
                placed_polygons = [
                    tuple(tuple(point) for point in item["points"])
                    for item in state.get("placements", [])
                ]
                result["placed"] = _curves_from_polygons(
                    placed_polygons, units
                )
                result["unplaced"] = [
                    border_curves[index]
                    for index in state.get("unplaced", [])
                    if 0 <= index < len(border_curves)
                ]
                result["placed_count"] = len(placed_polygons)
                result["unplaced_count"] = len(result["unplaced"])
                result["utilization_pct"] = (
                    float(state.get("utilization", 0.0)) * 100.0
                )
                result["report"] = (
                    str(state.get("report", ""))
                    + "\nCancelled; last valid layout retained."
                )
                result["error"] = "Cancelled"
                result["material"] = normalized_material
                return result
            result["error"] = "Cancelled; no valid layout to retain"
            return result
        nest = place_borders(
            material_polygon,
            border_polygons,
            bed_width=_scalar(bed_width),
            bed_height=_scalar(bed_height),
            spacing=_scalar(spacing),
            angle_step=_scalar(angle_step),
            grid_step=_scalar(grid_step),
            cancel=False,
        )
        placed_polygons = [placement.points for placement in nest.placements]
        result["placed"] = _curves_from_polygons(placed_polygons, units)
        result["unplaced"] = [
            border_curves[index] for index in nest.unplaced
        ]
        result["placed_count"] = len(nest.placements)
        result["unplaced_count"] = len(nest.unplaced)
        result["utilization_pct"] = nest.utilization * 100.0
        result["report"] = nest.report
        result["error"] = nest.error
        result["material"] = normalized_material
        if not result["error"] and result["placed_count"]:
            _save_state(nest)
            _LAST_VALID = dict(result)
    except Exception as error:
        result["error"] = str(error)
    return result
