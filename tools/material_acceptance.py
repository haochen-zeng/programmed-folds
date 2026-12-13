from __future__ import annotations

import json
from pathlib import Path

from tools.material_profiles import DEFAULT_PROFILE_JSON
from tools.verify_definitions import (
    _count_items,
    _find_by_nickname,
    _measure,
    _number_value,
    _runtime_errors,
    _string_value,
    _boolean_value,
    verify_definition,
)


def _solve(doc):
    doc.NewSolution(True)
    errors = _runtime_errors(doc)
    if errors:
        raise AssertionError("Solver errors: " + "; ".join(errors))
    error = _string_value(doc, "MATERIAL Error")
    if error:
        raise AssertionError("Material profile error: " + error)


def _select_material(doc, index):
    _find_by_nickname(doc, "Material").SelectItem(index)
    _solve(doc)


def _profile(doc):
    return {
        "name": _string_value(doc, "MATERIAL Name"),
        "tested": _boolean_value(doc, "MATERIAL Tested"),
        "thicknessMm": _number_value(doc, "MATERIAL Thickness mm"),
        "speedPct": _number_value(doc, "MATERIAL Speed %"),
        "powerPct": _number_value(doc, "MATERIAL Power %"),
        "frequencyPct": _number_value(doc, "MATERIAL Frequency %"),
        "passes": _number_value(doc, "MATERIAL Passes"),
        "report": _string_value(doc, "MATERIAL Report"),
    }


def run_material_acceptance(path: Path, model_units_per_mm: float = 0.1) -> dict:
    report = verify_definition(path, model_units_per_mm)
    doc = report["_doc"]
    import Grasshopper

    canvas = Grasshopper.Instances.ActiveCanvas
    previous = canvas.Document
    canvas.Document = doc
    try:
        material = report["material_profiles"]
        if material is None:
            raise AssertionError("Material profile report is missing")
        if material["error"]:
            raise AssertionError("Default material error: " + material["error"])
        if material["selected"] != "Brass":
            raise AssertionError("Default material should be Brass")

        expected = [
            ("Brass", True, 25.0, 100.0, 1.0, 5),
            ("Tin", True, 5.0, 100.0, 1.0, 10),
            ("Copper", True, 25.0, 100.0, 1.0, 10),
            ("Mild steel", False, None, None, None, None),
            ("Aluminium", False, None, None, None, None),
        ]
        tested_profiles = {}
        for index, (name, tested, speed, power, frequency, passes) in enumerate(
            expected
        ):
            _select_material(doc, index)
            profile = _profile(doc)
            if profile["name"] != name:
                raise AssertionError(
                    f"Material {index}: expected {name}, got {profile['name']}"
                )
            if profile["tested"] != tested:
                raise AssertionError(f"{name}: tested flag mismatch")
            if tested:
                values = (
                    profile["speedPct"],
                    profile["powerPct"],
                    profile["frequencyPct"],
                    profile["passes"],
                )
                if values != (speed, power, frequency, passes):
                    raise AssertionError(
                        f"{name}: expected {(speed, power, frequency, passes)}, got {values}"
                    )
                if profile["thicknessMm"] != 0.2:
                    raise AssertionError(f"{name}: thickness must be 0.2 mm")
            else:
                if any(
                    profile[key] is not None
                    for key in (
                        "thicknessMm",
                        "speedPct",
                        "powerPct",
                        "frequencyPct",
                        "passes",
                    )
                ):
                    raise AssertionError(
                        f"{name}: untested material has machine values"
                    )
                if "Not tested" not in profile["report"]:
                    raise AssertionError(f"{name}: report must say Not tested")
            tested_profiles[name] = profile

        master_before = {
            "M": _measure(_find_by_nickname(doc, "MASTER M"), model_units_per_mm),
            "V": _measure(_find_by_nickname(doc, "MASTER V"), model_units_per_mm),
        }
        validation_before = _string_value(doc, "VALIDATION Report")

        profile_panel = _find_by_nickname(doc, "PROFILE DATA — EDIT JSON")
        original_text = profile_panel.UserText
        edited = json.loads(DEFAULT_PROFILE_JSON)
        edited["profiles"]["brass"]["passes"] = 6
        profile_panel.UserText = json.dumps(edited, indent=2)
        _select_material(doc, 0)
        brass = _profile(doc)
        if brass["passes"] != 6:
            raise AssertionError("Editing profile JSON did not update Brass passes")
        profile_panel.UserText = original_text
        _select_material(doc, 0)
        if _profile(doc)["passes"] != 5:
            raise AssertionError("Restoring profile JSON did not restore Brass")

        master_after = {
            "M": _measure(_find_by_nickname(doc, "MASTER M"), model_units_per_mm),
            "V": _measure(_find_by_nickname(doc, "MASTER V"), model_units_per_mm),
        }
        if master_before != master_after:
            raise AssertionError("Material profiles altered MASTER geometry")
        if _string_value(doc, "VALIDATION Report") != validation_before:
            raise AssertionError(
                "Material profiles altered the geometric validation thresholds/report"
            )
    finally:
        canvas.Document = previous

    return {
        "component": "materials",
        "status": "pass",
        "materialProfiles": {
            "default": "Brass",
            "thicknessMm": 0.2,
            "profiles": {
                name: {
                    "tested": values["tested"],
                    "thicknessMm": values["thicknessMm"],
                    "speedPct": values["speedPct"],
                    "powerPct": values["powerPct"],
                    "frequencyPct": values["frequencyPct"],
                    "passes": values["passes"],
                }
                for name, values in tested_profiles.items()
            },
            "editingRoundTrip": True,
            "geometryUnchanged": True,
            "validationUnchanged": True,
        },
        "verification": {
            "groups": report["groups"],
            "solverErrors": report["solver_errors"],
            "hasCrane": report["has_crane"],
            "defaults": report["defaults"],
        },
    }
