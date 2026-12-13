from __future__ import annotations

import json
from dataclasses import dataclass

PROFILE_ORDER = ("brass", "tin", "copper", "mild_steel", "aluminium")
PROFILE_LABELS = {
    "brass": "Brass",
    "tin": "Tin",
    "copper": "Copper",
    "mild_steel": "Mild steel",
    "aluminium": "Aluminium",
}
TESTED_THICKNESS_MM = 0.2
EXPERIMENT_NOTE = (
    "Experimental Epilog Fusion Maker CO2 laser settings, approximately "
    "0.2 mm sheet. Not universal; machine, optics, assist gas and thickness "
    "can change results."
)

DEFAULT_PROFILES = {
    "schema": 1,
    "thickness_mm": TESTED_THICKNESS_MM,
    "note": EXPERIMENT_NOTE,
    "profiles": {
        "brass": {
            "tested": True,
            "thickness_mm": 0.2,
            "speed_pct": 25.0,
            "power_pct": 100.0,
            "frequency_pct": 1.0,
            "passes": 5,
        },
        "tin": {
            "tested": True,
            "thickness_mm": 0.2,
            "speed_pct": 5.0,
            "power_pct": 100.0,
            "frequency_pct": 1.0,
            "passes": 10,
        },
        "copper": {
            "tested": True,
            "thickness_mm": 0.2,
            "speed_pct": 25.0,
            "power_pct": 100.0,
            "frequency_pct": 1.0,
            "passes": 10,
        },
        "mild_steel": {"tested": False},
        "aluminium": {"tested": False},
    },
}

DEFAULT_PROFILE_JSON = json.dumps(DEFAULT_PROFILES, indent=2)


@dataclass(frozen=True)
class MaterialProfile:
    key: str
    name: str
    tested: bool
    thickness_mm: float | None
    speed_pct: float | None
    power_pct: float | None
    frequency_pct: float | None
    passes: int | None


def _number(profile: dict, key: str, label: str) -> float | None:
    value = profile.get(key)
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label}: {key} must be numeric") from None
    return number


def _validate_percentage(value: float | None, label: str) -> None:
    if value is not None and not 0.0 <= value <= 100.0:
        raise ValueError(f"{label}: percentage must be between 0 and 100")


def parse_profiles(text: str) -> dict:
    if not str(text).strip():
        raise ValueError("Profile data is empty")
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"Profile data is not valid JSON: {error}") from None
    profiles = raw.get("profiles")
    if not isinstance(profiles, dict):
        raise ValueError("Profile data must contain a profiles object")
    parsed = {}
    for key in PROFILE_ORDER:
        if key not in profiles:
            raise ValueError(f"Missing profile: {PROFILE_LABELS[key]}")
        entry = profiles[key]
        if not isinstance(entry, dict):
            raise ValueError(f"{PROFILE_LABELS[key]}: profile must be an object")
        tested = bool(entry.get("tested", False))
        label = PROFILE_LABELS[key]
        if not tested:
            for field in (
                "thickness_mm",
                "speed_pct",
                "power_pct",
                "frequency_pct",
                "passes",
            ):
                if entry.get(field) is not None:
                    raise ValueError(
                        f"{label}: untested profiles must leave {field} undefined"
                    )
            parsed[key] = MaterialProfile(
                key, label, False, None, None, None, None, None
            )
            continue

        thickness = _number(entry, "thickness_mm", label)
        speed = _number(entry, "speed_pct", label)
        power = _number(entry, "power_pct", label)
        frequency = _number(entry, "frequency_pct", label)
        raw_passes = entry.get("passes")
        try:
            passes = int(raw_passes)
        except (TypeError, ValueError):
            raise ValueError(f"{label}: passes must be an integer") from None
        if thickness is None or thickness <= 0:
            raise ValueError(f"{label}: thickness must be positive")
        if speed is None or power is None or frequency is None:
            raise ValueError(f"{label}: tested profiles need all machine settings")
        _validate_percentage(speed, label)
        _validate_percentage(power, label)
        _validate_percentage(frequency, label)
        if passes < 1:
            raise ValueError(f"{label}: passes must be at least 1")
        parsed[key] = MaterialProfile(
            key,
            label,
            True,
            thickness,
            speed,
            power,
            frequency,
            passes,
        )
    return {
        "schema": raw.get("schema", 1),
        "thickness_mm": raw.get("thickness_mm"),
        "note": str(raw.get("note", EXPERIMENT_NOTE)),
        "profiles": parsed,
    }


def select_profile(data: dict, index: int) -> MaterialProfile:
    if index < 0 or index >= len(PROFILE_ORDER):
        raise ValueError("Material index must be 0..4")
    return data["profiles"][PROFILE_ORDER[index]]


def format_profile(profile: MaterialProfile) -> str:
    if not profile.tested:
        return (
            f"{profile.name} | Not tested | machine settings undefined | "
            f"thickness undefined"
        )
    return (
        f"{profile.name} | {profile.thickness_mm:g} mm | "
        f"Speed {profile.speed_pct:g}% | Power {profile.power_pct:g}% | "
        f"Frequency {profile.frequency_pct:g}% | Passes {profile.passes}"
    )


def format_report(data: dict, selected: MaterialProfile) -> str:
    lines = [
        "MATERIAL PROFILES",
        f"Selected: {format_profile(selected)}",
        f"Thickness basis: {TESTED_THICKNESS_MM:g} mm",
        f"Recorded settings are experimental and not universal.",
        f"Note: {data['note']}",
        "ALL PROFILES",
    ]
    for key in PROFILE_ORDER:
        lines.append(format_profile(data["profiles"][key]))
    return "\n".join(lines)
