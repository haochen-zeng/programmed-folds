from __future__ import annotations

import Rhino

try:
    from tools.rhino_periodic_field import process_field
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


def process_multi_border_field(
    boundaries,
    units_m,
    units_v,
    m_cell_x,
    m_cell_y,
    v_cell_x,
    v_cell_y,
    scale_factor,
    rotation,
    units_per_mm,
    hole_diameter_mm,
    boundary_inset_mm,
    tolerance,
):
    result = {
        "master_m": [],
        "master_v": [],
        "simulation_m": [],
        "simulation_v": [],
        "fabrication_m": [],
        "fabrication_v": [],
        "trim_circles": [],
        "inset_boundary": [],
        "report": "",
        "error": "",
    }
    try:
        border_curves = _curves(boundaries)
        if not border_curves:
            raise ValueError("No placed borders to fill")
        master_m = []
        master_v = []
        simulation_m = []
        simulation_v = []
        fabrication_m = []
        fabrication_v = []
        trim_circles = []
        inset_boundaries = []
        errors = []
        for index, boundary in enumerate(border_curves):
            field = process_field(
                units_m,
                units_v,
                boundary,
                _scalar(m_cell_x),
                _scalar(m_cell_y),
                _scalar(v_cell_x),
                _scalar(v_cell_y),
                _scalar(scale_factor),
                _scalar(rotation),
                _scalar(units_per_mm),
                _scalar(hole_diameter_mm),
                _scalar(boundary_inset_mm),
                _scalar(tolerance),
            )
            if field["error"]:
                errors.append(f"Border {index + 1}: {field['error']}")
                continue
            master_m.extend(field["master_m"])
            master_v.extend(field["master_v"])
            simulation_m.extend(field["simulation_m"])
            simulation_v.extend(field["simulation_v"])
            fabrication_m.extend(field["fabrication_m"])
            fabrication_v.extend(field["fabrication_v"])
            trim_circles.extend(field["trim_circles"])
            inset_boundaries.extend(field["inset_boundary"])
        result.update(
            {
                "master_m": master_m,
                "master_v": master_v,
                "simulation_m": simulation_m,
                "simulation_v": simulation_v,
                "fabrication_m": fabrication_m,
                "fabrication_v": fabrication_v,
                "trim_circles": trim_circles,
                "inset_boundary": inset_boundaries,
                "report": (
                    f"Filled {len(border_curves)} placed border(s); "
                    f"{len(master_m)} M / {len(master_v)} V master curves."
                ),
                "error": "; ".join(errors),
            }
        )
    except Exception as error:
        result["error"] = str(error)
    return result
