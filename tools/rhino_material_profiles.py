from __future__ import annotations

try:
    from tools.material_profiles import (
        format_report,
        parse_profiles,
        select_profile,
    )
except ImportError:
    # Embedded in a Grasshopper script after the pure profile module.
    pass


def _scalar(value, default=None):
    if hasattr(value, "Value"):
        return float(value.Value)
    if value is None:
        if default is not None:
            return default
        raise ValueError("Missing numeric input")
    return float(value)


def _text(value, default=""):
    if value is None:
        return default
    if hasattr(value, "Value"):
        return str(value.Value)
    return str(value)


def process_material_profiles(profiles_json, material_index):
    result = {
        "name": "",
        "tested": False,
        "thickness_mm": [],
        "speed_pct": [],
        "power_pct": [],
        "frequency_pct": [],
        "passes": [],
        "report": "",
        "error": "",
    }
    try:
        data = parse_profiles(_text(profiles_json))
        index = int(round(_scalar(material_index)))
        profile = select_profile(data, index)
        result["name"] = profile.name
        result["tested"] = profile.tested
        result["report"] = format_report(data, profile)
        if profile.tested:
            result["thickness_mm"] = [profile.thickness_mm]
            result["speed_pct"] = [profile.speed_pct]
            result["power_pct"] = [profile.power_pct]
            result["frequency_pct"] = [profile.frequency_pct]
            result["passes"] = [profile.passes]
    except Exception as error:
        result["error"] = str(error)
    return result
