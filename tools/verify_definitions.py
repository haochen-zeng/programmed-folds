from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

from tools.layout_profile import load_entries
from tools.session_safety import validate_session_paths

EXPECTED_GROUPS = [
    "A Pattern Library",
    "B Pattern Selection",
    "C Pattern Transformation",
    "D Pattern Distribution",
    "F Geometric Validation",
    "G Intersection Processing",
    "J Sheet Layout",
    "H Simulation Output",
    "I Fabrication Output",
    "K Sheet Preparation",
    "M Material Profiles",
    "N Border Nesting",
    "Q Two-Sided Fabrication",
    "USER SETTINGS",
    "TWO-SIDED OUTPUT",
    "RENDERING",
]

FORBIDDEN_NICKNAMES = {
    "Section Mode",
    "Section Source",
    "Section Columns",
    "Section Rows",
    "Section Start",
    "Section Gap mm",
    "Number Order",
    "Fold ID Mode",
    "Show Sections",
    "Show Creases",
    "SECTION Boundaries",
    "SECTION Origins",
    "SECTION Labels",
    "SECTION M",
    "SECTION V",
    "NEIGHBOUR Refs",
    "NEIGHBOUR Labels",
}

SELECTOR_EXPRESSIONS = ["0", "1", "2", "3"]
DEFAULT_PATTERN = "Yoshimura"
LABEL_OPTIONS = ["Fold ID", "Sequence", "None"]
REGISTRATION_OPTIONS = ["Corner L", "Cross", "Circle", "None"]

REQUIRED_REPORT_KEYS = frozenset(
    {
        "mountain_count",
        "valley_count",
        "mountain_length_mm",
        "valley_length_mm",
        "bounds_mm",
        "solver_errors",
        "has_crane",
        "groups",
        "nicknames",
        "selector_names",
        "selector_values",
        "sequence_options",
        "registration_options",
        "simulation",
        "fabrication",
        "distribution",
        "validation",
        "sheet_preparation",
        "material_profiles",
        "nesting",
        "two_sided",
    }
)


def layout_mismatches(doc, tolerance: float = 0.05) -> list[dict]:
    entries = load_entries()
    if not entries:
        return []
    positions = defaultdict(list)
    for entry in entries:
        positions[(entry["nick"], entry["type"])].append(
            (entry["x"], entry["y"])
        )
    seen = defaultdict(int)
    mismatches = []
    for obj in doc.Objects:
        type_name = obj.GetType().Name
        if type_name == "GH_Group":
            continue
        key = (getattr(obj, "NickName", ""), type_name)
        index = seen[key]
        seen[key] += 1
        candidates = positions.get(key)
        if not candidates or index >= len(candidates):
            continue
        expected_x, expected_y = candidates[index]
        pivot = obj.Attributes.Pivot
        if (
            abs(pivot.X - expected_x) > tolerance
            or abs(pivot.Y - expected_y) > tolerance
        ):
            mismatches.append(
                {
                    "nick": key[0],
                    "type": type_name,
                    "expected": [expected_x, expected_y],
                    "actual": [round(pivot.X, 2), round(pivot.Y, 2)],
                }
            )
    return mismatches


def selector_contract(expressions: list[str], selected_name: str) -> list[str]:
    if expressions != SELECTOR_EXPRESSIONS:
        raise AssertionError(
            f"Selector values do not match the branch contract: {expressions}"
        )
    if selected_name != DEFAULT_PATTERN:
        raise AssertionError(
            f"Saved default selector must be {DEFAULT_PATTERN}, got {selected_name}"
        )
    return [f"{{{expression}}}" for expression in expressions]


def validate_report(report: dict) -> None:
    missing = sorted(REQUIRED_REPORT_KEYS.difference(report))
    if missing:
        raise AssertionError(f"Missing report keys: {', '.join(missing)}")

    if report["groups"] != EXPECTED_GROUPS:
        raise AssertionError(
            f"Canvas group contract failed: expected {EXPECTED_GROUPS}, "
            f"got {report['groups']}"
        )
    if report["selector_names"] != [
        "Yoshimura",
        "Waterbomb",
        "Miura",
        "Kresling",
    ]:
        raise AssertionError("Selector names do not match the library contract")
    if report["selector_values"] != ["{0}", "{1}", "{2}", "{3}"]:
        raise AssertionError("Selector values do not match the branch contract")
    if report["sequence_options"] != LABEL_OPTIONS:
        raise AssertionError(
            f"Label options must be {LABEL_OPTIONS}, "
            f"got {report['sequence_options']}"
        )
    if report["registration_options"] != REGISTRATION_OPTIONS:
        raise AssertionError(
            f"Registration options must be {REGISTRATION_OPTIONS}, "
            f"got {report['registration_options']}"
        )
    if report["has_crane"]:
        raise AssertionError("Crane components must not be present")
    if report["solver_errors"]:
        raise AssertionError(
            "Grasshopper solver errors: " + "; ".join(report["solver_errors"])
        )
    remaining = FORBIDDEN_NICKNAMES.intersection(report["nicknames"])
    if remaining:
        raise AssertionError(
            "Removed legacy objects must not be present: "
            + ", ".join(sorted(remaining))
        )
    level_names = sorted(
        name for name in report["nicknames"] if "level" in name.lower()
    )
    if level_names:
        raise AssertionError(
            "Numbered-stage objects must not be present: "
            + ", ".join(level_names)
        )
    for key in (
        "simulation",
        "fabrication",
        "distribution",
        "validation",
        "sheet_preparation",
        "material_profiles",
        "nesting",
        "two_sided",
    ):
        if report[key] is None:
            raise AssertionError(f"Report is missing {key}")
    if "Sections:" in report["sheet_preparation"]["report"]:
        raise AssertionError("Preparation report still contains section output")


def _flatten_curves(param):
    curves = []
    for tree_path in param.VolatileData.Paths:
        branch = param.VolatileData.get_Branch(tree_path)
        for value in branch:
            try:
                curves.append(value.Value)
            except Exception:
                pass
    return curves


def _count_items(param) -> int:
    count = 0
    for tree_path in param.VolatileData.Paths:
        count += len(param.VolatileData.get_Branch(tree_path))
    return count


def _measure(param, model_units_per_mm: float) -> dict:
    import Rhino

    curves = _flatten_curves(param)
    length_mm = sum(curve.GetLength() for curve in curves) / model_units_per_mm
    bbox = Rhino.Geometry.BoundingBox.Empty
    for curve in curves:
        bbox = Rhino.Geometry.BoundingBox.Union(
            bbox, curve.GetBoundingBox(True)
        )
    return {
        "count": len(curves),
        "lengthMm": length_mm,
        "boundsMm": [
            bbox.Min.X / model_units_per_mm,
            bbox.Min.Y / model_units_per_mm,
            bbox.Max.X / model_units_per_mm,
            bbox.Max.Y / model_units_per_mm,
        ],
    }


def _find_by_nickname(doc, nickname: str):
    for obj in doc.Objects:
        if getattr(obj, "NickName", None) == nickname:
            return obj
    raise AssertionError(f"Grasshopper object not found: {nickname}")


def _input_source_parent(component, input_name: str):
    for param in component.Params.Input:
        if param.NickName != input_name:
            continue
        for source in param.Sources:
            try:
                return source.Attributes.GetTopLevel.DocObject.NickName
            except Exception:
                continue
    return None


def _boolean_value(doc, nickname: str) -> bool:
    obj = _find_by_nickname(doc, nickname)
    if not hasattr(obj, "VolatileData"):
        if not hasattr(obj, "Params") or not obj.Params.Output:
            raise AssertionError(f"No output available on {nickname}")
        obj = obj.Params.Output[0]
    for tree_path in obj.VolatileData.Paths:
        branch = obj.VolatileData.get_Branch(tree_path)
        if branch:
            return bool(branch[0].Value)
    raise AssertionError(f"No boolean data available on {nickname}")


def _string_value(doc, nickname: str) -> str:
    obj = _find_by_nickname(doc, nickname)
    if not hasattr(obj, "VolatileData"):
        if not hasattr(obj, "Params") or not obj.Params.Output:
            raise AssertionError(f"No output available on {nickname}")
        obj = obj.Params.Output[0]
    for tree_path in obj.VolatileData.Paths:
        branch = obj.VolatileData.get_Branch(tree_path)
        if branch:
            return str(branch[0])
    return ""


def _number_value(doc, nickname: str):
    obj = _find_by_nickname(doc, nickname)
    if not hasattr(obj, "VolatileData"):
        if not hasattr(obj, "Params") or not obj.Params.Output:
            raise AssertionError(f"No output available on {nickname}")
        obj = obj.Params.Output[0]
    for tree_path in obj.VolatileData.Paths:
        branch = obj.VolatileData.get_Branch(tree_path)
        if branch:
            return float(branch[0].Value)
    return None


def _solve(doc) -> None:
    import Grasshopper

    Grasshopper.Instances.ActiveCanvas.Document = doc
    doc.NewSolution(True)


def _runtime_errors(doc) -> list[str]:
    import Grasshopper

    errors = []
    for obj in doc.Objects:
        try:
            messages = obj.RuntimeMessages(
                Grasshopper.Kernel.GH_RuntimeMessageLevel.Error
            )
            for message in messages:
                errors.append(f"{obj.NickName}: {message}")
        except Exception:
            pass
    return errors


def _verify_definition_impl(
    path: Path, model_units_per_mm: float = 0.1
) -> dict:
    import Grasshopper
    import Rhino

    if not Path(path).exists():
        raise FileNotFoundError(path)

    Rhino.RhinoDoc.ActiveDoc.ModelUnitSystem = Rhino.UnitSystem.Centimeters
    io = Grasshopper.Kernel.GH_DocumentIO()
    if not io.Open(str(path)) or not io.IsDocument:
        raise RuntimeError(f"Could not open Grasshopper definition: {path}")
    doc = io.Document
    _solve(doc)

    groups = [
        obj.Name
        for obj in doc.Objects
        if isinstance(obj, Grasshopper.Kernel.Special.GH_Group)
    ]
    selector = _find_by_nickname(doc, "Pattern")
    if not isinstance(selector, Grasshopper.Kernel.Special.GH_ValueList):
        raise AssertionError("Pattern selector is not a Value List")
    selector_names = [str(item.Name) for item in selector.ListItems]
    expressions = [str(item.Expression) for item in selector.ListItems]
    selected_item = selector.FirstSelectedItem
    if selected_item is None:
        raise AssertionError("Pattern selector has no saved default item")
    selector_values = selector_contract(expressions, str(selected_item.Name))

    sequence_source = _find_by_nickname(doc, "Label")
    registration_source = _find_by_nickname(doc, "Registration")
    sequence_options = [str(item.Name) for item in sequence_source.ListItems]
    registration_options = [
        str(item.Name) for item in registration_source.ListItems
    ]

    has_crane = any(
        "Crane" in str(getattr(obj, "Category", ""))
        or "Crane" in str(type(obj))
        for obj in doc.Objects
    )

    master = {
        "M": _measure(_find_by_nickname(doc, "MASTER M"), model_units_per_mm),
        "V": _measure(_find_by_nickname(doc, "MASTER V"), model_units_per_mm),
    }
    simulation = {
        "M": _measure(
            _find_by_nickname(doc, "SIMULATION M"), model_units_per_mm
        ),
        "V": _measure(
            _find_by_nickname(doc, "SIMULATION V"), model_units_per_mm
        ),
    }
    fabrication = {
        "M": _measure(
            _find_by_nickname(doc, "FABRICATION M Centerline"),
            model_units_per_mm,
        ),
        "V": _measure(
            _find_by_nickname(doc, "FABRICATION V Centerline"),
            model_units_per_mm,
        ),
    }
    region_boundary = _measure(
        _find_by_nickname(doc, "REGION Boundary"), model_units_per_mm
    )
    inset_boundary = _measure(
        _find_by_nickname(doc, "INSET Boundary"), model_units_per_mm
    )
    trim_circles = _measure(
        _find_by_nickname(doc, "TRIM Circles"), model_units_per_mm
    )
    hole_diameter = float(
        str(_find_by_nickname(doc, "Hole diameter mm").Slider.Value)
    )
    boundary_inset = float(
        str(_find_by_nickname(doc, "Boundary inset mm").Slider.Value)
    )
    measured_diameter = (
        trim_circles["lengthMm"] / trim_circles["count"] / math.pi
        if trim_circles["count"]
        else 0.0
    )
    distribution = {
        "unitField": True,
        "regionBoundaryCount": region_boundary["count"],
        "regionBoundsMm": region_boundary["boundsMm"],
        "insetBoundaryCount": inset_boundary["count"],
        "insetBoundsMm": inset_boundary["boundsMm"],
        "intersectionHoleDiameterMm": hole_diameter,
        "measuredHoleDiameterMm": measured_diameter,
        "boundaryInsetMm": boundary_inset,
        "intersectionCircleCount": trim_circles["count"],
        "error": _string_value(doc, "Error"),
    }

    validation_source = _find_by_nickname(doc, "Validate")
    validation = {
        "source": str(validation_source.FirstSelectedItem.Name),
        "report": _string_value(doc, "VALIDATION Report"),
        "error": _string_value(doc, "VALIDATION Error"),
        "shortSegmentCount": _count_items(
            _find_by_nickname(doc, "SHORT Segments")
        ),
        "longSegmentCount": _count_items(
            _find_by_nickname(doc, "LONG Segments")
        ),
        "closeSpacingCount": _count_items(
            _find_by_nickname(doc, "CLOSE Spacing")
        ),
        "tooManyCount": _count_items(
            _find_by_nickname(doc, "TOO MANY Lines")
        ),
        "acuteCount": _count_items(
            _find_by_nickname(doc, "ACUTE Intersections")
        ),
        "vertexClearanceCount": _count_items(
            _find_by_nickname(doc, "VERTEX Clearance")
        ),
        "thresholds": {
            "maximumLines": int(
                round(
                    float(
                        str(
                            _find_by_nickname(
                                doc, "Max Lines"
                            ).Slider.Value
                        )
                    )
                )
            ),
            "minimumAngleDegrees": float(
                str(
                    _find_by_nickname(
                        doc, "Min Angle deg"
                    ).Slider.Value
                )
            ),
            "minimumSegmentMm": float(
                str(
                    _find_by_nickname(
                        doc, "Min Seg mm"
                    ).Slider.Value
                )
            ),
            "maximumSegmentMm": float(
                str(
                    _find_by_nickname(
                        doc, "Max Seg mm"
                    ).Slider.Value
                )
            ),
            "minimumSpacingMm": float(
                str(
                    _find_by_nickname(
                        doc, "Min Space mm"
                    ).Slider.Value
                )
            ),
            "minimumVertexClearanceMm": float(
                str(
                    _find_by_nickname(
                        doc, "Min Vertex mm"
                    ).Slider.Value
                )
            ),
        },
    }

    sheet_preparation = {
        "report": _string_value(doc, "PREP Report"),
        "error": _string_value(doc, "PREP Error"),
        "sheetOutlineCount": _count_items(
            _find_by_nickname(doc, "SHEET Outline")
        ),
        "gridMinorCount": _count_items(
            _find_by_nickname(doc, "GRID Minor")
        ),
        "gridMajorCount": _count_items(
            _find_by_nickname(doc, "GRID Major")
        ),
        "registrationMarkCount": _count_items(
            _find_by_nickname(doc, "REGISTRATION Marks")
        ),
        "registrationPointCount": _count_items(
            _find_by_nickname(doc, "REGISTRATION Points")
        ),
        "foldLabelCount": _count_items(
            _find_by_nickname(doc, "FOLD IDs")
        ),
        "sequenceLabelCount": _count_items(
            _find_by_nickname(doc, "SEQUENCE Labels")
        ),
        "sheetWidthMm": float(
            str(_find_by_nickname(doc, "Sheet Width mm").Slider.Value)
        ),
        "sheetHeightMm": float(
            str(_find_by_nickname(doc, "Sheet Height mm").Slider.Value)
        ),
        "registration": str(
            _find_by_nickname(
                doc, "Registration"
            ).FirstSelectedItem.Name
        ),
        "label": str(
            _find_by_nickname(
                doc, "Label"
            ).FirstSelectedItem.Name
        ),
    }

    multi_field = _find_by_nickname(doc, "Multi-Border Field")
    for input_name, expected_parent in (
        ("units_m", "M Unit Rotate"),
        ("units_v", "V Unit Rotate"),
    ):
        actual_parent = _input_source_parent(multi_field, input_name)
        if actual_parent != expected_parent:
            raise AssertionError(
                "Multi-Border Field must use scaled/rotated units: "
                f"{input_name} is connected to {actual_parent}, "
                f"expected {expected_parent}"
            )

    material_profiles = {
        "selected": str(
            _find_by_nickname(doc, "Material").FirstSelectedItem.Name
        ),
        "name": _string_value(doc, "MATERIAL Name"),
        "tested": _boolean_value(doc, "MATERIAL Tested"),
        "thicknessMm": _number_value(doc, "MATERIAL Thickness mm"),
        "speedPct": _number_value(doc, "MATERIAL Speed %"),
        "powerPct": _number_value(doc, "MATERIAL Power %"),
        "frequencyPct": _number_value(doc, "MATERIAL Frequency %"),
        "passes": _number_value(doc, "MATERIAL Passes"),
        "report": _string_value(doc, "MATERIAL Report"),
        "error": _string_value(doc, "MATERIAL Error"),
    }

    nesting = {
        "placedCount": _number_value(doc, "NEST Placed Count"),
        "unplacedCount": _number_value(doc, "NEST Unplaced Count"),
        "utilizationPct": _number_value(doc, "NEST Utilisation"),
        "report": _string_value(doc, "NEST Report"),
        "error": _string_value(doc, "NEST Error"),
        "materialCount": _count_items(
            _find_by_nickname(doc, "NEST Material Out")
        ),
        "placedCurveCount": _count_items(
            _find_by_nickname(doc, "NEST Placed")
        ),
        "unplacedCurveCount": _count_items(
            _find_by_nickname(doc, "NEST Unplaced")
        ),
    }

    two_sided = {
        "report": _string_value(doc, "TWO-SIDED Report"),
        "error": _string_value(doc, "TWO-SIDED Error"),
        "frontCutCount": _count_items(
            _find_by_nickname(doc, "FRONT Cut")
        ),
        "backCutCount": _count_items(
            _find_by_nickname(doc, "BACK Cut")
        ),
        "frontMountainCount": _count_items(
            _find_by_nickname(doc, "FRONT Mountain")
        ),
        "backValleyCount": _count_items(
            _find_by_nickname(doc, "BACK Valley")
        ),
        "frontRegistrationCount": _count_items(
            _find_by_nickname(doc, "FRONT Registration")
        ),
        "backRegistrationCount": _count_items(
            _find_by_nickname(doc, "BACK Registration")
        ),
    }

    report = {
        "mountain_count": master["M"]["count"],
        "valley_count": master["V"]["count"],
        "mountain_length_mm": master["M"]["lengthMm"],
        "valley_length_mm": master["V"]["lengthMm"],
        "bounds_mm": region_boundary["boundsMm"],
        "solver_errors": _runtime_errors(doc),
        "has_crane": has_crane,
        "groups": groups,
        "nicknames": [
            getattr(obj, "NickName", "") for obj in doc.Objects
        ],
        "selector_names": selector_names,
        "selector_values": selector_values,
        "sequence_options": sequence_options,
        "registration_options": registration_options,
        "layout_mismatches": layout_mismatches(doc),
        "simulation": simulation,
        "fabrication": fabrication,
        "distribution": distribution,
        "validation": validation,
        "sheet_preparation": sheet_preparation,
        "material_profiles": material_profiles,
        "nesting": nesting,
        "two_sided": two_sided,
        "defaults": {},
        "_doc": doc,
        "_selector": selector,
        "_selected_outputs": None,
    }
    validate_report(report)

    target = _find_by_nickname(doc, "Target Size mm")
    rotation = _find_by_nickname(doc, "Rotation deg")
    report["defaults"] = {
        "targetSizeMm": float(str(target.Slider.Value)),
        "rotationDegrees": float(str(rotation.Slider.Value)),
        "selector": str(selector.FirstSelectedItem.Name),
    }
    return report


def verify_definition(
    path: Path, model_units_per_mm: float = 0.1
) -> dict:
    import Grasshopper
    import Rhino

    canvas = Grasshopper.Instances.ActiveCanvas
    if canvas is None or canvas.Document is None:
        raise RuntimeError("A Grasshopper 1 canvas must be open for verification")
    rhino_doc = Rhino.RhinoDoc.ActiveDoc
    validate_session_paths(
        getattr(rhino_doc, "Path", "") or "",
        getattr(canvas.Document, "FilePath", "") or "",
    )
    previous_document = canvas.Document
    previous_units = rhino_doc.ModelUnitSystem
    try:
        return _verify_definition_impl(path, model_units_per_mm)
    finally:
        rhino_doc.ModelUnitSystem = previous_units
        canvas.Document = previous_document
