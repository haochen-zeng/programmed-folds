from __future__ import annotations

import json
import re
from pathlib import Path

import clr

clr.AddReference("RhinoCodePluginGH")
from RhinoCodePluginGH.Components import Python3Component
from RhinoCodePluginGH.Parameters import ScriptVariableParam

import Grasshopper
import Rhino
from System import Decimal
from System.Collections.Generic import List
from System.Drawing import Color, PointF
from System.Globalization import CultureInfo
from Grasshopper.Kernel import (
    GH_DocumentObject,
    GH_ParamAccess,
    GH_ParameterSide,
    IGH_PreviewObject,
)
from Grasshopper.Kernel.Data import GH_Path
from Grasshopper.Kernel.Types import GH_Curve, GH_Number, GH_String

from tools.layout_profile import apply_entries, load_entries
from tools.session_safety import validate_session_paths
from tools.material_profiles import DEFAULT_PROFILE_JSON
from tools.svg_pattern_library import PatternRecord, Polyline

ALLOWED_OUTPUTS = {
    "Programmed Folds.gh",
}
SELECTOR_NAMES = ["Yoshimura", "Waterbomb", "Miura", "Kresling"]
SELECTOR_ORDER = ["yoshimura", "waterbomb", "miura", "kresling"]
LATTICE_MM = {
    "yoshimura": (16.0, 16.0, 16.0, 8.0),
    "waterbomb": (32.0, 16.0, 16.0, 8.0),
    "miura": (32.0, 32.0, 32.0, 32.0),
    "kresling": (16.0, 32.0, 16.0, 32.0),
}
COMPONENT_GUIDS = {
    "Rotate": "b7798b74-037e-4f0c-8ac7-dc1043d093e0",
    "Rectangle": "d93100b6-d50b-40b2-831a-814659dc38e3",
    "Rectangular Array": "e521f7c8-92f4-481c-888b-eea109e3d6e9",
}
GROUP_COLOURS = {
    "A Pattern Library": Color.FromArgb(35, 66, 133, 244),
    "B Pattern Selection": Color.FromArgb(35, 0, 150, 136),
    "C Pattern Transformation": Color.FromArgb(22, 156, 39, 176),
    "D Pattern Distribution": Color.FromArgb(28, 76, 175, 80),
    "F Geometric Validation": Color.FromArgb(26, 244, 67, 54),
    "G Intersection Processing": Color.FromArgb(28, 255, 152, 0),
    "J Sheet Layout": Color.FromArgb(28, 96, 125, 139),
    "H Simulation Output": Color.FromArgb(28, 233, 30, 99),
    "I Fabrication Output": Color.FromArgb(28, 33, 150, 243),
    "K Sheet Preparation": Color.FromArgb(28, 0, 172, 193),
    "M Material Profiles": Color.FromArgb(28, 121, 85, 72),
    "N Border Nesting": Color.FromArgb(28, 46, 125, 50),
    "Q Two-Sided Fabrication": Color.FromArgb(28, 123, 31, 162),
    "USER SETTINGS": Color.FromArgb(28, 255, 193, 7),
    "FINAL OUTPUT": Color.FromArgb(28, 0, 200, 120),
    "TWO-SIDED OUTPUT": Color.FromArgb(28, 0, 150, 136),
    "RENDERING": Color.FromArgb(28, 255, 120, 0),
}
SETTINGS_OBJECTS = []


def _track_setting(obj):
    if obj is not None:
        SETTINGS_OBJECTS.append(obj)
    return obj


class BuildError(RuntimeError):
    pass


def _gh_curve(polyline: Polyline, model_units_per_mm: float):
    points = [
        Rhino.Geometry.Point3d(x * model_units_per_mm, y * model_units_per_mm, 0.0)
        for x, y in polyline.points
    ]
    if polyline.closed and points:
        points.append(points[0])
    return Rhino.Geometry.PolylineCurve(Rhino.Geometry.Polyline(points))


def _set_pivot(obj, x: float, y: float) -> None:
    obj.CreateAttributes()
    obj.Attributes.Pivot = PointF(float(x), float(y))


def _apply_saved_layout(doc) -> int:
    entries = load_entries()
    if not entries:
        return 0
    return apply_entries(
        list(doc.Objects),
        entries,
        key_fn=lambda obj: (
            getattr(obj, "NickName", ""),
            obj.GetType().Name,
        ),
        set_pivot=_set_pivot,
    )


def _add_param(doc, param, x: float, y: float, name: str, nickname: str):
    _set_pivot(param, x, y)
    param.Name = name
    param.NickName = nickname
    if not doc.AddObject(param, False):
        raise BuildError(f"Could not add parameter {nickname}")
    return param


def _add_curve_tree(
    doc,
    records: dict[str, PatternRecord],
    records_attr: str,
    model_units_per_mm: float,
    x: float,
    y: float,
    name: str,
    nickname: str,
):
    param = Grasshopper.Kernel.Parameters.Param_Curve()
    for index, pattern_id in enumerate(SELECTOR_ORDER):
        record = records[pattern_id]
        geometries = getattr(record, records_attr)
        if isinstance(geometries, Polyline):
            geometries = [geometries]
        for polyline in geometries:
            curve = _gh_curve(polyline, model_units_per_mm)
            param.PersistentData.Append(GH_Curve(curve), GH_Path(index))
    return _add_param(doc, param, x, y, name, nickname)


def _add_curve_branch(doc, records, records_attr, model_units_per_mm, x, y, name, nickname):
    return _add_curve_tree(
        doc, records, records_attr, model_units_per_mm, x, y, name, nickname
    )


def _decimal(value) -> Decimal:
    return Decimal.Parse(str(value), CultureInfo.InvariantCulture)


def _add_slider(doc, x, y, name, nickname, value, minimum, maximum, decimals=3):
    slider = Grasshopper.Kernel.Special.GH_NumberSlider()
    _set_pivot(slider, x, y)
    slider.Name = name
    slider.NickName = nickname
    slider.Slider.Minimum = _decimal(minimum)
    slider.Slider.Maximum = _decimal(maximum)
    slider.Slider.Value = _decimal(value)
    slider.Slider.DecimalPlaces = decimals
    if not doc.AddObject(slider, False):
        raise BuildError(f"Could not add slider {nickname}")
    return _track_setting(slider)


def _add_number(doc, x, y, name, nickname, value):
    param = Grasshopper.Kernel.Parameters.Param_Number()
    param.PersistentData.Append(GH_Number(float(value)), GH_Path(0))
    return _track_setting(_add_param(doc, param, x, y, name, nickname))


def _add_number_tree(doc, x, y, name, nickname, values):
    param = Grasshopper.Kernel.Parameters.Param_Number()
    for index, value in enumerate(values):
        param.PersistentData.Append(GH_Number(float(value)), GH_Path(index))
    return _add_param(doc, param, x, y, name, nickname)


def _add_python_component(doc, x, y, nickname, source, inputs, outputs):
    component = Python3Component.Create(nickname, source)
    _set_pivot(component, x, y)
    component.NickName = nickname
    component.MarshGuids = False
    component.MarshInputs = True
    component.MarshOutputs = True
    component.UsingStandardOutputParam = False
    component.Params.Input.Clear()
    component.Params.Output.Clear()

    for name, access, type_hint in inputs:
        parameter = ScriptVariableParam(name)
        parameter.PrettyName = name
        parameter.NickName = name
        parameter.VariableName = name
        parameter.Access = access
        parameter.AllowTreeAccess = access == GH_ParamAccess.tree
        if type_hint:
            parameter.TypeHints.Select(type_hint)
        parameter.CreateAttributes()
        component.Params.RegisterInputParam(parameter)

    for name in outputs:
        parameter = ScriptVariableParam(name)
        parameter.PrettyName = name
        parameter.NickName = name
        parameter.VariableName = name
        parameter.Access = GH_ParamAccess.list
        parameter.CreateAttributes()
        component.Params.RegisterOutputParam(parameter)

    component.VariableParameterMaintenance()
    component.Params.OnParametersChanged()
    if not doc.AddObject(component, False):
        raise BuildError(f"Could not add Python component {nickname}")
    return component


def _add_boundary_param(doc, x, y, width, height, name, nickname):
    points = [
        Rhino.Geometry.Point3d(0.0, 0.0, 0.0),
        Rhino.Geometry.Point3d(width, 0.0, 0.0),
        Rhino.Geometry.Point3d(width, height, 0.0),
        Rhino.Geometry.Point3d(0.0, height, 0.0),
        Rhino.Geometry.Point3d(0.0, 0.0, 0.0),
    ]
    curve = Rhino.Geometry.PolylineCurve(Rhino.Geometry.Polyline(points))
    param = Grasshopper.Kernel.Parameters.Param_Curve()
    param.PersistentData.Append(GH_Curve(curve), GH_Path(0))
    return _track_setting(_add_param(doc, param, x, y, name, nickname))


def _add_curve_list(doc, x, y, name, nickname, rectangles):
    param = Grasshopper.Kernel.Parameters.Param_Curve()
    for width, height in rectangles:
        points = [
            Rhino.Geometry.Point3d(0.0, 0.0, 0.0),
            Rhino.Geometry.Point3d(width, 0.0, 0.0),
            Rhino.Geometry.Point3d(width, height, 0.0),
            Rhino.Geometry.Point3d(0.0, height, 0.0),
            Rhino.Geometry.Point3d(0.0, 0.0, 0.0),
        ]
        curve = Rhino.Geometry.PolylineCurve(Rhino.Geometry.Polyline(points))
        param.PersistentData.Append(GH_Curve(curve), GH_Path(0))
    return _track_setting(_add_param(doc, param, x, y, name, nickname))


def _add_value_list(doc, x, y):
    value_list = Grasshopper.Kernel.Special.GH_ValueList()
    _set_pivot(value_list, x, y)
    value_list.Name = "Pattern Selector"
    value_list.NickName = "Pattern"
    value_list.ListItems.Clear()
    for index, name in enumerate(SELECTOR_NAMES):
        value_list.ListItems.Add(
            Grasshopper.Kernel.Special.GH_ValueListItem(name, str(index))
        )
    if value_list.ListItems.Count:
        value_list.SelectItem(0)
    if not doc.AddObject(value_list, False):
        raise BuildError("Could not add pattern selector")
    return _track_setting(value_list)


def _add_boolean(doc, x, y, name, nickname, value):
    toggle = Grasshopper.Kernel.Special.GH_BooleanToggle()
    _set_pivot(toggle, x, y)
    toggle.Name = name
    toggle.NickName = nickname
    toggle.Value = bool(value)
    if not doc.AddObject(toggle, False):
        raise BuildError(f"Could not add boolean toggle {nickname}")
    return _track_setting(toggle)


def _add_text(doc, x, y, name, nickname, value):
    param = Grasshopper.Kernel.Parameters.Param_String()
    param.PersistentData.Append(GH_String(str(value)), GH_Path(0))
    return _track_setting(_add_param(doc, param, x, y, name, nickname))


def _add_component(doc, name, x, y, nickname):
    server = Grasshopper.Instances.ComponentServer
    if name in COMPONENT_GUIDS:
        target_guid = COMPONENT_GUIDS[name]
        proxy = next(
            (
                candidate
                for candidate in server.ObjectProxies
                if str(candidate.Guid).lower() == target_guid.lower()
            ),
            None,
        )
    else:
        proxy = server.FindObjectByName(name, False, True)
    if proxy is None:
        raise BuildError(f"Grasshopper component not found: {name}")
    component = proxy.CreateInstance()
    _set_pivot(component, x, y)
    component.NickName = nickname
    if not doc.AddObject(component, False):
        raise BuildError(f"Could not add component {nickname}")
    return component


def _connect(component, input_index: int, source) -> None:
    if isinstance(source, (int, float, bool)):
        component.Params.Input[input_index].PersistentData.Append(
            GH_Number(float(source)), GH_Path(0)
        )
        return
    if hasattr(source, "Params") and hasattr(source.Params, "Output"):
        if len(source.Params.Output) == 0:
            raise BuildError(
                f"Component {getattr(source, 'NickName', source)} has no output"
            )
        source = source.Params.Output[0]
    component.Params.Input[input_index].AddSource(source)


def _is_preview_object(obj):
    nickname = getattr(obj, "NickName", "")
    type_name = type(obj).__name__
    return (
        nickname.startswith("Preview ")
        or "CustomPreview" in type_name
        or "ColourSwatch" in type_name
    )


TWO_SIDED_OUTPUT_NICKNAMES = {
    "MASTER Bed",
    "MASTER Material",
    "MASTER Cut",
    "MASTER M",
    "MASTER V",
    "FRONT Cut",
    "FRONT Mountain",
    "FRONT Valley",
    "BACK Cut",
    "BACK Valley",
    "BACK Mountain",
    "FRONT Registration",
    "BACK Registration",
    "FRONT Bed",
    "BACK Bed",
    "FRONT Material",
    "BACK Material",
    "FRONT Border",
    "BACK Border",
    "TWO-SIDED Labels",
    "TWO-SIDED Report",
    "TWO-SIDED Error",
}


def _source_parent_nickname(obj):
    for source in getattr(obj, "Sources", []):
        try:
            return getattr(
                source.Attributes.GetTopLevel.DocObject,
                "NickName",
                "",
            )
        except Exception:
            continue
    return ""


def _is_two_sided_output(obj):
    return (
        getattr(obj, "NickName", "") in TWO_SIDED_OUTPUT_NICKNAMES
        and _source_parent_nickname(obj) == "Two-Sided Fabrication"
    )


def _add_group(doc, name, objects):
    group = Grasshopper.Kernel.Special.GH_Group()
    group.Name = name
    group.NickName = name
    group.Colour = GROUP_COLOURS.get(
        name, Color.FromArgb(40, 120, 120, 120)
    )
    if name != "USER SETTINGS":
        objects = [obj for obj in objects if obj not in SETTINGS_OBJECTS]
    if name != "RENDERING":
        objects = [obj for obj in objects if not _is_preview_object(obj)]
    if name != "TWO-SIDED OUTPUT":
        objects = [obj for obj in objects if not _is_two_sided_output(obj)]
    for obj in objects:
        if obj is not None:
            group.ObjectIDs.Add(obj.InstanceGuid)
    if not doc.AddObject(group, False):
        raise BuildError(f"Could not add group {name}")
    return group


def _include_preview_swatches(doc, groups):
    for group in groups:
        additions = []
        for object_id in list(group.ObjectIDs):
            obj = doc.FindObject(object_id, True)
            if obj is None:
                continue
            try:
                sources = obj.Params.Input[1].Sources
            except Exception:
                continue
            for source in sources:
                if (
                    getattr(source, "NickName", "") == "Swatch"
                    and source.InstanceGuid not in group.ObjectIDs
                ):
                    additions.append(source.InstanceGuid)
        for object_id in additions:
            group.ObjectIDs.Add(object_id)


def _add_static_panel(doc, x, y, title, text):
    panel = Grasshopper.Kernel.Special.GH_Panel()
    _set_pivot(panel, x, y)
    panel.Name = title
    panel.NickName = title
    panel.UserText = text
    panel.Properties.Multiline = True
    if not doc.AddObject(panel, False):
        raise BuildError(f"Could not add panel {title}")
    return panel


def _add_report_panel(doc, x, y, title, source=None):
    panel = Grasshopper.Kernel.Special.GH_Panel()
    _set_pivot(panel, x, y)
    panel.Name = title
    panel.NickName = title
    if source is not None:
        panel.AddSource(source)
    if not doc.AddObject(panel, False):
        raise BuildError(f"Could not add report panel {title}")
    return panel


def _add_colour_swatch(doc, x, y, colour):
    swatch = Grasshopper.Kernel.Special.GH_ColourSwatch()
    _set_pivot(swatch, x, y)
    swatch.SwatchColour = colour
    if not doc.AddObject(swatch, False):
        raise BuildError("Could not add colour swatch")
    return swatch


def _hide_preview(doc, objects) -> None:
    preview_objects = List[IGH_PreviewObject]()
    for obj in objects:
        if isinstance(obj, IGH_PreviewObject):
            preview_objects.Add(obj)
    for obj in preview_objects:
        obj.Hidden = True


def _show_preview(doc, objects) -> None:
    for obj in objects:
        if isinstance(obj, IGH_PreviewObject):
            obj.Hidden = False


def _add_preview(doc, source, colour, x, y, nickname):
    swatch = _add_colour_swatch(doc, x - 140, y + 45, colour)
    preview = _add_component(doc, "Custom Preview", x, y, nickname)
    _connect(preview, 0, source)
    _connect(preview, 1, swatch)
    return preview


def _build_library_group(doc, records, units, objects):
    mountain = _add_curve_tree(
        doc,
        records,
        "mountain",
        units,
        20,
        40,
        "Library Mountain Curves",
        "M Library",
    )
    valley = _add_curve_tree(
        doc,
        records,
        "valley",
        units,
        20,
        120,
        "Library Valley Curves",
        "V Library",
    )
    boundary = _add_curve_tree(
        doc,
        records,
        "boundary",
        units,
        20,
        200,
        "Library Boundary Curves",
        "Boundary Library",
    )
    unit_m = _add_curve_tree(
        doc,
        records,
        "unit_mountain",
        units,
        20,
        280,
        "Library Mountain Unit Markers",
        "M Unit",
    )
    unit_v = _add_curve_tree(
        doc,
        records,
        "unit_valley",
        units,
        20,
        360,
        "Library Valley Unit Markers",
        "V Unit",
    )
    title = _add_static_panel(
        doc,
        20,
        -60,
        "A. PATTERN LIBRARY",
        "Yoshimura | Waterbomb | Miura | Kresling\n"
        "80 source units normalised to 64 mm.\n"
        "Red unit markers show the source unit orientation.",
    )
    objects.extend([mountain, valley, boundary, unit_m, unit_v, title])
    return mountain, valley, boundary, unit_m, unit_v


def _build_transform(
    doc,
    mountain,
    valley,
    boundary,
    unit_m,
    unit_v,
    objects,
    include_units=False,
):
    selector = _add_value_list(doc, 330, 30)
    branches = []
    for label, source, y in [
        ("M Branch", mountain, 120),
        ("V Branch", valley, 200),
        ("Boundary Branch", boundary, 280),
    ]:
        branch = _add_component(doc, "Tree Branch", 330, y, label)
        _connect(branch, 0, source)
        _connect(branch, 1, selector)
        branches.append(branch)
    mountain_branch, valley_branch, boundary_branch = branches

    target = _add_slider(
        doc, 330, -120, "Target Size mm", "Target Size mm", 64, 16, 256, 3
    )
    base_size = _add_number(doc, 330, -40, "Library Base Size mm", "Base 64", 64.0)
    scale_factor = _add_component(doc, "Division", 510, -80, "Scale Factor")
    _connect(scale_factor, 0, target)
    _connect(scale_factor, 1, base_size)

    rotation = _add_slider(
        doc, 330, -260, "Rotation degrees", "Rotation deg", 0, -180, 180, 2
    )
    radians = _add_component(doc, "Radians", 510, -260, "Rotation Radians")
    _connect(radians, 0, rotation)

    zero_x = _add_number(doc, 510, -400, "Origin X", "0x", 0.0)
    zero_y = _add_number(doc, 510, -330, "Origin Y", "0y", 0.0)
    zero_z = _add_number(doc, 510, -260, "Origin Z", "0z", 0.0)
    origin = _add_component(doc, "Construct Point", 650, -360, "Origin")
    _connect(origin, 0, zero_x)
    _connect(origin, 1, zero_y)
    _connect(origin, 2, zero_z)
    plane = _add_component(doc, "XY Plane", 760, -360, "World XY")
    _connect(plane, 0, origin)

    scaled = []
    for index, (label, branch) in enumerate(
        [
            ("M Scale", mountain_branch),
            ("V Scale", valley_branch),
            ("Boundary Scale", boundary_branch),
        ]
    ):
        component = _add_component(doc, "Scale", 650, 100 + index * 100, label)
        _connect(component, 0, branch)
        _connect(component, 1, origin)
        _connect(component, 2, scale_factor)
        scaled.append(component)

    rotated = []
    for index, (label, scale_component) in enumerate(
        zip(["M Rotate", "V Rotate", "Boundary Rotate"], scaled)
    ):
        component = _add_component(
            doc, "Rotate", 820, 100 + index * 100, label
        )
        _connect(component, 0, scale_component.Params.Output[0])
        _connect(component, 1, radians)
        _connect(component, 2, plane)
        rotated.append(component)

    rotated_units = []
    unit_branches = []
    if include_units:
        unit_branches = []
        for label, unit_source, y in [
            ("M Unit Branch", unit_m, 440),
            ("V Unit Branch", unit_v, 520),
        ]:
            branch = _add_component(doc, "Tree Branch", 330, y, label)
            _connect(branch, 0, unit_source)
            _connect(branch, 1, selector)
            unit_branches.append(branch)
        unit_scaled = []
        for index, (label, branch) in enumerate(
            zip(["M Unit Scale", "V Unit Scale"], unit_branches)
        ):
            component = _add_component(
                doc, "Scale", 650, 440 + index * 80, label
            )
            _connect(component, 0, branch)
            _connect(component, 1, origin)
            _connect(component, 2, scale_factor)
            unit_scaled.append(component)
        for index, (label, scale_component) in enumerate(
            zip(["M Unit Rotate", "V Unit Rotate"], unit_scaled)
        ):
            component = _add_component(
                doc, "Rotate", 820, 440 + index * 80, label
            )
            _connect(component, 0, scale_component.Params.Output[0])
            _connect(component, 1, radians)
            _connect(component, 2, plane)
            rotated_units.append(component)
        objects.extend(unit_branches + unit_scaled + rotated_units)

    objects.extend(
        [
            selector,
            *branches,
            target,
            base_size,
            scale_factor,
            rotation,
            radians,
            zero_x,
            zero_y,
            zero_z,
            origin,
            plane,
            *scaled,
            *rotated,
        ]
    )
    return (
        selector,
        target,
        rotation,
        rotated,
        origin,
        plane,
        scale_factor,
        radians,
        rotated_units,
        unit_branches,
    )


def _build_reports(doc, rotate_components, boundary_branch, units, objects):
    mm_factor = _add_number(
        doc, 820, -120, "Millimetres per Model Unit", "mm/model", 1.0 / units
    )
    for index, (label, component) in enumerate(
        zip(["M Length", "V Length"], rotate_components[:2])
    ):
        length = _add_component(doc, "Length", 1010, 60 + index * 90, label)
        _connect(length, 0, component.Params.Output[0])
        total = _add_component(
            doc, "Mass Addition", 1140, 60 + index * 90, f"{label} Total"
        )
        _connect(total, 0, length.Params.Output[0])
        to_mm = _add_component(
            doc, "Multiplication", 1270, 60 + index * 90, f"{label} mm"
        )
        _connect(to_mm, 0, total.Params.Output[0])
        _connect(to_mm, 1, mm_factor)
        panel = _add_report_panel(
            doc, 1400, 40 + index * 90, f"{label} mm panel", to_mm.Params.Output[0]
        )
        objects.extend([length, total, to_mm, panel])

    for index, (label, component) in enumerate(
        zip(["M Count", "V Count"], rotate_components[:2])
    ):
        count = _add_component(doc, "List Length", 1010, 260 + index * 70, label)
        _connect(count, 0, component.Params.Output[0])
        panel = _add_report_panel(
            doc, 1140, 240 + index * 70, f"{label} panel", count.Params.Output[0]
        )
        objects.extend([count, panel])

    origin_plane = _add_component(doc, "XY Plane", 1010, 440, "Bounds Plane")
    zero = _add_number(doc, 880, 440, "Bounds X", "bounds0", 0.0)
    # XY Plane needs one origin; reuse the shared origin output if available.
    # A world origin is supplied explicitly so the report stays independent.
    point = _add_component(doc, "Construct Point", 900, 500, "Bounds Origin")
    zero_y = _add_number(doc, 780, 560, "Bounds Y", "bounds0y", 0.0)
    zero_z = _add_number(doc, 780, 620, "Bounds Z", "bounds0z", 0.0)
    _connect(point, 0, zero)
    _connect(point, 1, zero_y)
    _connect(point, 2, zero_z)
    _connect(origin_plane, 0, point.Params.Output[0])
    bounds = _add_component(doc, "Bounding Box", 1150, 440, "Selected Bounds")
    _connect(bounds, 0, boundary_branch)
    _connect(bounds, 1, origin_plane.Params.Output[0])
    corners = _add_component(doc, "Box Corners", 1310, 440, "Bounds Corners")
    _connect(corners, 0, bounds.Params.Output[0])
    width = _add_component(doc, "Distance", 1460, 400, "Width model")
    height = _add_component(doc, "Distance", 1460, 500, "Height model")
    _connect(width, 0, corners.Params.Output[0])
    _connect(width, 1, corners.Params.Output[1])
    _connect(height, 0, corners.Params.Output[0])
    _connect(height, 1, corners.Params.Output[3])
    width_mm = _add_component(doc, "Multiplication", 1600, 400, "Width mm")
    height_mm = _add_component(doc, "Multiplication", 1600, 500, "Height mm")
    _connect(width_mm, 0, width.Params.Output[0])
    _connect(width_mm, 1, mm_factor)
    _connect(height_mm, 0, height.Params.Output[0])
    _connect(height_mm, 1, mm_factor)
    width_panel = _add_report_panel(
        doc, 1740, 380, "Width mm panel", width_mm.Params.Output[0]
    )
    height_panel = _add_report_panel(
        doc, 1740, 480, "Height mm panel", height_mm.Params.Output[0]
    )
    minimum = _add_component(
        doc, "Deconstruct", 1460, 580, "Bounds Minimum"
    )
    _connect(minimum, 0, corners.Params.Output[0])
    min_x_mm = _add_component(
        doc, "Multiplication", 1600, 580, "Minimum X mm"
    )
    min_y_mm = _add_component(
        doc, "Multiplication", 1600, 660, "Minimum Y mm"
    )
    _connect(min_x_mm, 0, minimum.Params.Output[0])
    _connect(min_x_mm, 1, mm_factor)
    _connect(min_y_mm, 0, minimum.Params.Output[1])
    _connect(min_y_mm, 1, mm_factor)
    labels = _add_static_panel(
        doc,
        1010,
        700,
        "Geometry reports",
        "Counts and marking lengths update with pattern selection.\n"
        "Dimensions default to 64 x 64 mm.",
    )
    objects.extend(
        [
            mm_factor,
            origin_plane,
            zero,
            point,
            zero_y,
            zero_z,
            bounds,
            corners,
            width,
            height,
            width_mm,
            height_mm,
            width_panel,
            height_panel,
            minimum,
            min_x_mm,
            min_y_mm,
            labels,
        ]
    )
    return width_mm, height_mm, min_x_mm, min_y_mm


def _add_operator(doc, name, x, y, nickname, sources):
    component = _add_component(doc, name, x, y, nickname)
    for index, source in enumerate(sources):
        _connect(component, index, source)
    return component


def _add_toggle(doc, x, y, name, nickname, value):
    toggle = Grasshopper.Kernel.Special.GH_BooleanToggle()
    _set_pivot(toggle, x, y)
    toggle.Name = name
    toggle.NickName = nickname
    toggle.Value = bool(value)
    if not doc.AddObject(toggle, False):
        raise BuildError(f"Could not add toggle {nickname}")
    return toggle


def _add_named_value_list(doc, x, y, name, nickname, items):
    value_list = Grasshopper.Kernel.Special.GH_ValueList()
    _set_pivot(value_list, x, y)
    value_list.Name = name
    value_list.NickName = nickname
    value_list.ListItems.Clear()
    for label, expression in items:
        value_list.ListItems.Add(
            Grasshopper.Kernel.Special.GH_ValueListItem(label, expression)
        )
    if not doc.AddObject(value_list, False):
        raise BuildError(f"Could not add value list {nickname}")
    if value_list.ListItems.Count:
        value_list.SelectItem(0)
    return _track_setting(value_list)


def _add_rectangle(doc, x, y, nickname, plane, width_source, height_source, zero_source):
    domain_x = _add_operator(
        doc, "Construct Domain", x, y - 90, f"{nickname} Domain X", [zero_source, width_source]
    )
    domain_y = _add_operator(
        doc, "Construct Domain", x, y - 180, f"{nickname} Domain Y", [zero_source, height_source]
    )
    rectangle = _add_component(doc, "Rectangle", x, y, nickname)
    _connect(rectangle, 0, plane)
    _connect(rectangle, 1, domain_x.Params.Output[0])
    _connect(rectangle, 2, domain_y.Params.Output[0])
    _connect(rectangle, 3, zero_source)
    return rectangle, [domain_x, domain_y, rectangle]


def _add_array(doc, x, y, nickname, geometry, cell, columns, rows):
    array = _add_component(doc, "Rectangular Array", x, y, nickname)
    _connect(array, 0, geometry)
    _connect(array, 1, cell)
    _connect(array, 2, columns)
    _connect(array, 3, rows)
    return array


def _embedded_field_source():
    project_dir = Path(__file__).resolve().parent
    pure_source = (project_dir / "periodic_field.py").read_text(encoding="utf-8")
    rhino_source = (project_dir / "rhino_periodic_field.py").read_text(
        encoding="utf-8"
    )
    pure_source = re.sub(
        r"^from __future__ import .*$", "", pure_source, flags=re.MULTILINE
    )
    rhino_source = re.sub(
        r"^from __future__ import .*$", "", rhino_source, flags=re.MULTILINE
    )
    driver = """

field_result = process_field(
    units_m,
    units_v,
    boundary,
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
)
master_m = field_result["master_m"]
master_v = field_result["master_v"]
simulation_m = field_result["simulation_m"]
simulation_v = field_result["simulation_v"]
fabrication_m = field_result["fabrication_m"]
fabrication_v = field_result["fabrication_v"]
trim_circles = field_result["trim_circles"]
inset_boundary = field_result["inset_boundary"]
error = field_result["error"]
"""
    return pure_source + "\n\n" + rhino_source + driver


def _selected_number(doc, x, y, name, nickname, values, selector):
    tree = _add_number_tree(
        doc, x, y, f"{name} Library", f"{nickname} Library", values
    )
    branch = _add_component(doc, "Tree Branch", x + 130, y, f"{nickname} Branch")
    _connect(branch, 0, tree)
    _connect(branch, 1, selector)
    return tree, branch


def _embedded_score_stroke_source():
    project_dir = Path(__file__).resolve().parent
    pure_source = (project_dir / "stroke.py").read_text(encoding="utf-8")
    rhino_source = (project_dir / "rhino_stroke.py").read_text(
        encoding="utf-8"
    )
    pure_source = re.sub(
        r"^from __future__ import .*$", "", pure_source, flags=re.MULTILINE
    )
    rhino_source = re.sub(
        r"^from __future__ import .*$", "", rhino_source, flags=re.MULTILINE
    )
    driver = """

stroke_result = process_score_strokes(
    fabrication_m,
    fabrication_v,
    score_boundary,
    stroke_width_mm,
    stroke_end,
    units_per_mm,
    tolerance,
)
fabrication_m_stroke = stroke_result["fabrication_m_stroke"]
fabrication_v_stroke = stroke_result["fabrication_v_stroke"]
report = stroke_result["report"]
error = stroke_result["error"]
"""
    return pure_source + "\n\n" + rhino_source + driver


def _build_unit_field_layout(
    doc,
    selector,
    scale_factor,
    radians,
    rotated_units,
    model_units_per_mm,
    all_objects,
    hole_diameter_default=0.15,
    boundary_inset_default=0.15,
):
    distribution_objects = []
    intersection_objects = []
    sheet_objects = []

    boundary = _add_boundary_param(
        doc,
        2020,
        -520,
        240.0 * model_units_per_mm,
        240.0 * model_units_per_mm,
        "Pattern Region",
        "Region",
    )
    boundary_panel = _add_static_panel(
        doc,
        2020,
        -620,
        "REGION BOUNDARY",
        "Replace with any closed planar curve.\n"
        "Default: 240 x 240 mm rectangle.\n"
        "The 1000 x 2000 mm sheet is marked separately in K.\n"
        "To fill the sheet manually, wire SHEET Boundary to Region;\n"
        "Module 2 will compose/fill regions without blind tiling.",
    )
    region_boundary = _add_param(
        doc,
        Grasshopper.Kernel.Parameters.Param_Curve(),
        2230,
        -520,
        "REGION Boundary",
        "REGION Boundary",
    )
    region_boundary.AddSource(boundary)
    sheet_objects.extend([boundary, boundary_panel, region_boundary])

    lattice_trees = []
    lattice_branches = []
    for index, key in enumerate(
        ["m_cell_x", "m_cell_y", "v_cell_x", "v_cell_y"]
    ):
        values = [LATTICE_MM[pattern][index] for pattern in SELECTOR_ORDER]
        tree, branch = _selected_number(
            doc,
            2020 - 520 + (index % 2) * 170,
            420 + (index // 2) * 100 + (index % 2) * 180,
            key,
            key,
            values,
            selector,
        )
        lattice_trees.extend([tree, branch])
        lattice_branches.append(branch)
        distribution_objects.extend([tree, branch])

    hole_diameter = _add_slider(
        doc,
        2020,
        760,
        "Intersection hole diameter mm",
        "Hole diameter mm",
        hole_diameter_default,
        0.01,
        5.0,
        3,
    )
    boundary_inset = _add_slider(
        doc,
        2020,
        850,
        "Boundary inset mm",
        "Boundary inset mm",
        boundary_inset_default,
        0.0,
        5.0,
        3,
    )
    tolerance = _add_number(
        doc, 1760, 760, "Model tolerance", "Tolerance", 0.0001
    )
    units = _add_number(
        doc,
        1760,
        840,
        "Model Units per mm",
        "units/mm",
        model_units_per_mm,
    )
    stroke_width = _add_slider(
        doc,
        3000,
        40,
        "Score stroke width mm",
        "Score Stroke mm",
        0.2,
        0.0,
        5.0,
        2,
    )
    stroke_end = _add_named_value_list(
        doc,
        3000,
        120,
        "Score stroke end",
        "Score Stroke End",
        [("None", "0"), ("Square", "1"), ("Round", "2")],
    )
    intersection_objects.extend(
        [hole_diameter, boundary_inset, tolerance, units]
    )

    inputs = [
        ("units_m", GH_ParamAccess.list, "Curve"),
        ("units_v", GH_ParamAccess.list, "Curve"),
        ("boundary", GH_ParamAccess.item, "Curve"),
        ("m_cell_x", GH_ParamAccess.item, "double"),
        ("m_cell_y", GH_ParamAccess.item, "double"),
        ("v_cell_x", GH_ParamAccess.item, "double"),
        ("v_cell_y", GH_ParamAccess.item, "double"),
        ("scale_factor", GH_ParamAccess.item, "double"),
        ("rotation", GH_ParamAccess.item, "double"),
        ("units_per_mm", GH_ParamAccess.item, "double"),
        ("hole_diameter_mm", GH_ParamAccess.item, "double"),
        ("boundary_inset_mm", GH_ParamAccess.item, "double"),
        ("tolerance", GH_ParamAccess.item, "double"),
    ]
    outputs = [
        "master_m",
        "master_v",
        "simulation_m",
        "simulation_v",
        "fabrication_m",
        "fabrication_v",
        "trim_circles",
        "inset_boundary",
        "error",
    ]
    script = _add_python_component(
        doc,
        2280,
        120,
        "Periodic Unit Field",
        _embedded_field_source(),
        inputs,
        outputs,
    )
    distribution_objects.append(script)

    sources = [
        rotated_units[0].Params.Output[0],
        rotated_units[1].Params.Output[0],
        boundary,
        lattice_trees[1],
        lattice_trees[3],
        lattice_trees[5],
        lattice_trees[7],
        scale_factor,
        radians,
        units,
        hole_diameter,
        boundary_inset,
        tolerance,
    ]
    for index, source in enumerate(sources):
        _connect(script, index, source)

    output_lookup = {parameter.Name: parameter for parameter in script.Params.Output}
    output_params = {}
    output_specs = [
        ("master_m", "MASTER Mountain", "MASTER M", "curve"),
        ("master_v", "MASTER Valley", "MASTER V", "curve"),
        ("simulation_m", "SIMULATION Mountain", "SIMULATION M", "curve"),
        ("simulation_v", "SIMULATION Valley", "SIMULATION V", "curve"),
        ("fabrication_m", "FABRICATION Mountain Centerline", "FABRICATION M Centerline", "curve"),
        ("fabrication_v", "FABRICATION Valley Centerline", "FABRICATION V Centerline", "curve"),
        ("trim_circles", "TRIM Circumferences", "TRIM Circles", "curve"),
        ("inset_boundary", "FABRICATION Inset Boundary", "INSET Boundary", "curve"),
    ]
    for key, name, nickname, kind in output_specs:
        param = Grasshopper.Kernel.Parameters.Param_Curve()
        output_param = _add_param(
            doc, param, 2500, 40 + len(output_params) * 90, name, nickname
        )
        output_param.AddSource(output_lookup[key])
        output_params[key] = output_param
        all_objects.append(output_param)

    stroke_inputs = [
        ("fabrication_m", GH_ParamAccess.list, "Curve"),
        ("fabrication_v", GH_ParamAccess.list, "Curve"),
        ("score_boundary", GH_ParamAccess.list, "Curve"),
        ("stroke_width_mm", GH_ParamAccess.item, "double"),
        ("stroke_end", GH_ParamAccess.item, "double"),
        ("units_per_mm", GH_ParamAccess.item, "double"),
        ("tolerance", GH_ParamAccess.item, "double"),
    ]
    stroke_outputs = [
        "fabrication_m_stroke",
        "fabrication_v_stroke",
        "report",
        "error",
    ]
    stroke_script = _add_python_component(
        doc,
        3000,
        200,
        "Score Strokes",
        _embedded_score_stroke_source(),
        stroke_inputs,
        stroke_outputs,
    )
    stroke_sources = [
        output_params["fabrication_m"],
        output_params["fabrication_v"],
        output_params["inset_boundary"],
        stroke_width,
        stroke_end,
        units,
        tolerance,
    ]
    for index, source_value in enumerate(stroke_sources):
        _connect(stroke_script, index, source_value)
    stroke_lookup = {
        parameter.Name: parameter
        for parameter in stroke_script.Params.Output
    }
    stroke_output_params = {}
    for key, name, nickname in [
        (
            "fabrication_m_stroke",
            "FABRICATION Mountain",
            "FABRICATION M",
        ),
        (
            "fabrication_v_stroke",
            "FABRICATION Valley",
            "FABRICATION V",
        ),
    ]:
        output_param = _add_param(
            doc,
            Grasshopper.Kernel.Parameters.Param_Curve(),
            3200,
            200 + len(stroke_output_params) * 70,
            name,
            nickname,
        )
        output_param.AddSource(stroke_lookup[key])
        stroke_output_params[key] = output_param
        all_objects.append(output_param)
    stroke_report = _add_param(
        doc,
        Grasshopper.Kernel.Parameters.Param_String(),
        3200,
        340,
        "STROKE Report",
        "STROKE Report",
    )
    stroke_report.AddSource(stroke_lookup["report"])
    stroke_error = _add_param(
        doc,
        Grasshopper.Kernel.Parameters.Param_String(),
        3200,
        410,
        "STROKE Error",
        "STROKE Error",
    )
    stroke_error.AddSource(stroke_lookup["error"])
    all_objects.extend([stroke_script, stroke_report, stroke_error])

    error_param = Grasshopper.Kernel.Parameters.Param_String()
    error_param = _add_param(
        doc, error_param, 2500, 820, "Processor Error", "Error"
    )
    error_param.AddSource(output_lookup["error"])
    all_objects.append(error_param)
    intersection_objects.append(error_param)

    simulation_objects = [
        output_params["simulation_m"],
        output_params["simulation_v"],
    ]
    fabrication_objects = [
        output_params["fabrication_m"],
        output_params["fabrication_v"],
        *stroke_output_params.values(),
        stroke_script,
        stroke_report,
        stroke_error,
    ]
    master_objects = [output_params["master_m"], output_params["master_v"]]

    sim_previews = [
        _add_preview(
            doc, output_params["simulation_m"], Color.Red, 2720, 120, "Preview SIM M"
        ),
        _add_preview(
            doc, output_params["simulation_v"], Color.Blue, 2720, 220, "Preview SIM V"
        ),
        _add_preview(
            doc,
            region_boundary,
            Color.DimGray,
            2720,
            320,
            "Preview Region Boundary",
        ),
    ]
    sheet_objects.append(sim_previews[-1])
    all_objects.extend(sim_previews)
    intersection_objects.extend(
        [output_params["trim_circles"], output_params["inset_boundary"]]
    )
    all_objects.extend(distribution_objects + sheet_objects)

    return {
        "distribution": distribution_objects,
        "intersection": intersection_objects,
        "sheet": sheet_objects,
        "master": master_objects,
        "simulation": simulation_objects,
        "fabrication": fabrication_objects,
        "trimCircles": output_params["trim_circles"],
        "insetBoundary": output_params["inset_boundary"],
        "previews": sim_previews,
        "regionBoundary": region_boundary,
        "error": error_param,
        "cells": lattice_branches,
        "scaleFactor": scale_factor,
        "radians": radians,
        "units": units,
        "holeDiameter": hole_diameter,
        "boundaryInset": boundary_inset,
        "tolerance": tolerance,
        "strokeWidth": stroke_width,
        "strokeEnd": stroke_end,
        "fabricationStroke": stroke_output_params,
    }


def _embedded_validation_source():
    project_dir = Path(__file__).resolve().parent
    pure_source = (project_dir / "geometry_validation.py").read_text(
        encoding="utf-8"
    )
    rhino_source = (project_dir / "rhino_geometry_validation.py").read_text(
        encoding="utf-8"
    )
    pure_source = re.sub(
        r"^from __future__ import .*$", "", pure_source, flags=re.MULTILINE
    )
    rhino_source = re.sub(
        r"^from __future__ import .*$", "", rhino_source, flags=re.MULTILINE
    )
    driver = """

validation_result = process_validation(
    master_m,
    master_v,
    fabrication_m,
    fabrication_v,
    trim_circles,
    inset_boundary,
    validation_source,
    max_lines,
    min_angle_degrees,
    minimum_segment_mm,
    maximum_segment_mm,
    minimum_spacing_mm,
    minimum_vertex_clearance_mm,
    units_per_mm,
    tolerance,
)
report = validation_result["report"]
short_segments = validation_result["short_segments"]
long_segments = validation_result["long_segments"]
close_segments = validation_result["close_segments"]
too_many_points = validation_result["too_many_points"]
acute_points = validation_result["acute_points"]
vertex_points = validation_result["vertex_points"]
error = validation_result["error"]
"""
    return pure_source + "\n\n" + rhino_source + driver


def _build_validation_group(doc, layout, model_units_per_mm):
    objects = []
    master_m = layout["master"][0]
    master_v = layout["master"][1]
    fabrication_m = layout["fabrication"][0]
    fabrication_v = layout["fabrication"][1]
    trim_circles = layout["trimCircles"]
    inset_boundary = layout["insetBoundary"]

    source = _add_named_value_list(
        doc,
        1760,
        980,
        "Validation Source",
        "Validate",
        [("MASTER (connected)", "0"), ("FABRICATION (interrupted)", "1")],
    )
    max_lines = _add_slider(
        doc, 2020, 980, "Maximum lines at intersection", "Max Lines", 6, 1, 20, 0
    )
    min_angle = _add_slider(
        doc,
        2020,
        1060,
        "Minimum intersection angle degrees",
        "Min Angle deg",
        30,
        0,
        90,
        1,
    )
    min_segment = _add_slider(
        doc, 2020, 1140, "Minimum segment length mm", "Min Seg mm", 5, 0, 100, 2
    )
    max_segment = _add_slider(
        doc, 2020, 1220, "Maximum segment length mm", "Max Seg mm", 30, 0, 500, 2
    )
    min_spacing = _add_slider(
        doc,
        2020,
        1300,
        "Minimum line spacing mm",
        "Min Space mm",
        1.5,
        0,
        50,
        3,
    )
    min_vertex = _add_slider(
        doc,
        2020,
        1380,
        "Minimum vertex clearance mm",
        "Min Vertex mm",
        1.5,
        0,
        50,
        3,
    )
    tolerance = _add_number(
        doc, 1760, 1460, "Validation tolerance", "Val Tolerance", 0.0001
    )
    units = _add_number(
        doc,
        1760,
        1540,
        "Validation Units per mm",
        "Val units/mm",
        model_units_per_mm,
    )

    inputs = [
        ("master_m", GH_ParamAccess.list, "Curve"),
        ("master_v", GH_ParamAccess.list, "Curve"),
        ("fabrication_m", GH_ParamAccess.list, "Curve"),
        ("fabrication_v", GH_ParamAccess.list, "Curve"),
        ("trim_circles", GH_ParamAccess.list, "Curve"),
        ("inset_boundary", GH_ParamAccess.list, "Curve"),
        ("validation_source", GH_ParamAccess.item, "double"),
        ("max_lines", GH_ParamAccess.item, "double"),
        ("min_angle_degrees", GH_ParamAccess.item, "double"),
        ("minimum_segment_mm", GH_ParamAccess.item, "double"),
        ("maximum_segment_mm", GH_ParamAccess.item, "double"),
        ("minimum_spacing_mm", GH_ParamAccess.item, "double"),
        ("minimum_vertex_clearance_mm", GH_ParamAccess.item, "double"),
        ("units_per_mm", GH_ParamAccess.item, "double"),
        ("tolerance", GH_ParamAccess.item, "double"),
    ]
    outputs = [
        "report",
        "short_segments",
        "long_segments",
        "close_segments",
        "too_many_points",
        "acute_points",
        "vertex_points",
        "error",
    ]
    script = _add_python_component(
        doc,
        2280,
        980,
        "Geometric Validator",
        _embedded_validation_source(),
        inputs,
        outputs,
    )
    sources = [
        master_m,
        master_v,
        fabrication_m,
        fabrication_v,
        trim_circles,
        inset_boundary,
        source,
        max_lines,
        min_angle,
        min_segment,
        max_segment,
        min_spacing,
        min_vertex,
        units,
        tolerance,
    ]
    for index, source_value in enumerate(sources):
        _connect(script, index, source_value)

    lookup = {parameter.Name: parameter for parameter in script.Params.Output}
    report = _add_param(
        doc,
        Grasshopper.Kernel.Parameters.Param_String(),
        2500,
        940,
        "VALIDATION Report",
        "VALIDATION Report",
    )
    report.AddSource(lookup["report"])
    report_panel = _add_report_panel(
        doc, 2980, 900, "VALIDATION Report Panel", report
    )
    error = _add_param(
        doc,
        Grasshopper.Kernel.Parameters.Param_String(),
        2500,
        1020,
        "VALIDATION Error",
        "VALIDATION Error",
    )
    error.AddSource(lookup["error"])
    output_params = {}
    for key, name, nickname, x, y, param_type in [
        (
            "short_segments",
            "VALIDATION Short Segments",
            "SHORT Segments",
            2500,
            1100,
            "curve",
        ),
        (
            "long_segments",
            "VALIDATION Long Segments",
            "LONG Segments",
            2500,
            1180,
            "curve",
        ),
        (
            "close_segments",
            "VALIDATION Close Spacing",
            "CLOSE Spacing",
            2500,
            1260,
            "curve",
        ),
        (
            "too_many_points",
            "VALIDATION Too Many Lines",
            "TOO MANY Lines",
            2500,
            1340,
            "point",
        ),
        (
            "acute_points",
            "VALIDATION Acute Intersections",
            "ACUTE Intersections",
            2500,
            1420,
            "point",
        ),
        (
            "vertex_points",
            "VALIDATION Vertex Clearance",
            "VERTEX Clearance",
            2500,
            1500,
            "point",
        ),
    ]:
        cls = (
            Grasshopper.Kernel.Parameters.Param_Curve
            if param_type == "curve"
            else Grasshopper.Kernel.Parameters.Param_Point
        )
        parameter = _add_param(doc, cls(), x, y, name, nickname)
        parameter.AddSource(lookup[key])
        output_params[key] = parameter

    previews = [
        _add_preview(
            doc, output_params["short_segments"], Color.Magenta, 2720, 1080, "Preview Short Segments"
        ),
        _add_preview(
            doc, output_params["long_segments"], Color.Cyan, 2720, 1160, "Preview Long Segments"
        ),
        _add_preview(
            doc, output_params["close_segments"], Color.LimeGreen, 2720, 1240, "Preview Close Spacing"
        ),
        _add_preview(
            doc, output_params["too_many_points"], Color.Red, 2720, 1320, "Preview Too Many Lines"
        ),
        _add_preview(
            doc, output_params["acute_points"], Color.Orange, 2720, 1400, "Preview Acute Intersections"
        ),
        _add_preview(
            doc, output_params["vertex_points"], Color.DarkViolet, 2720, 1480, "Preview Vertex Clearance"
        ),
    ]
    legend = _add_static_panel(
        doc,
        2280,
        1620,
        "VALIDATION",
        "Read-only. Does not modify MASTER, SIMULATION or FABRICATION.\n"
        "Highlights: short=magenta, long=cyan, spacing=green,\n"
        "too many lines=red, acute=orange, vertex clearance=violet.",
    )
    objects.extend(
        [
            source,
            max_lines,
            min_angle,
            min_segment,
            max_segment,
            min_spacing,
            min_vertex,
            tolerance,
            units,
            script,
            report,
            report_panel,
            error,
            *output_params.values(),
            *previews,
            legend,
        ]
    )
    return {"objects": objects, "previews": previews, "report": report}


def _runtime_messages(doc):
    messages = []
    for obj in doc.Objects:
        try:
            for message in obj.RuntimeMessages(
                Grasshopper.Kernel.GH_RuntimeMessageLevel.Error
            ):
                messages.append(f"{obj.NickName}: {message}")
        except Exception:
            pass
    return messages


def _embedded_sheet_preparation_source():
    project_dir = Path(__file__).resolve().parent
    pure_source = (project_dir / "sheet_preparation.py").read_text(
        encoding="utf-8"
    )
    rhino_source = (project_dir / "rhino_sheet_preparation.py").read_text(
        encoding="utf-8"
    )
    pure_source = re.sub(
        r"^from __future__ import .*$", "", pure_source, flags=re.MULTILINE
    )
    rhino_source = re.sub(
        r"^from __future__ import .*$", "", rhino_source, flags=re.MULTILINE
    )
    driver = """

prep_result = process_sheet_preparation(
    master_m,
    master_v,
    fabrication_m,
    fabrication_v,
    units_per_mm,
    tolerance,
    sheet_width_mm,
    sheet_height_mm,
    origin_x_mm,
    origin_y_mm,
    grid_spacing_mm,
    grid_major_every,
    grid_margin_mm,
    registration_style,
    registration_size_mm,
    registration_inset_mm,
    registration_set,
    fold_prefix,
    sequence_mode,
    sequence_start,
    show_grid,
    show_dimensions,
    offset_x_mm,
    offset_y_mm,
)
sheet_outline = prep_result["sheet_outline"]
sheet_boundary = prep_result["sheet_boundary"]
grid_minor = prep_result["grid_minor"]
grid_major = prep_result["grid_major"]
origin_point = prep_result["origin_point"]
origin_axes = prep_result["origin_axes"]
registration_marks = prep_result["registration_marks"]
registration_points = prep_result["registration_points"]
dimensions = prep_result["dimensions"]
dimension_labels = prep_result["dimension_labels"]
fold_ids = prep_result["fold_ids"]
fold_id_report = prep_result["fold_id_report"]
sequence_labels = prep_result["sequence_labels"]
report = prep_result["report"]
error = prep_result["error"]
"""
    return pure_source + "\n\n" + rhino_source + driver


def _build_sheet_preparation_group(doc, layout, model_units_per_mm):
    objects = []
    master_m = layout["master"][0]
    master_v = layout["master"][1]
    fabrication_m = layout["fabrication"][0]
    fabrication_v = layout["fabrication"][1]

    sequence_mode = _add_named_value_list(
        doc,
        1760,
        1800,
        "Label",
        "Label",
        [("Fold ID", "0"), ("Sequence", "1"), ("None", "2")],
    )
    registration_style = _add_named_value_list(
        doc,
        1760,
        2200,
        "Registration",
        "Registration",
        [
            ("Corner L", "0"),
            ("Cross", "1"),
            ("Circle", "2"),
            ("None", "3"),
        ],
    )
    registration_set = _add_named_value_list(
        doc,
        1760,
        2280,
        "Registration Set",
        "Registration Set",
        [
            ("Three-point", "0"),
            ("Four-corner", "1"),
            ("Edge-midpoints", "2"),
        ],
    )

    sheet_width = _add_slider(
        doc, 2020, 1800, "Sheet width mm", "Sheet Width mm", 600, 100, 2000, 2
    )
    sheet_height = _add_slider(
        doc,
        2020,
        1870,
        "Sheet height mm",
        "Sheet Height mm",
        300,
        100,
        2000,
        2,
    )
    origin_x = _add_slider(
        doc,
        2020,
        1940,
        "Sheet origin X mm",
        "Sheet Origin X mm",
        0,
        -5000,
        5000,
        2,
    )
    origin_y = _add_slider(
        doc,
        2020,
        2010,
        "Sheet origin Y mm",
        "Sheet Origin Y mm",
        0,
        -5000,
        5000,
        2,
    )
    grid_spacing = _add_slider(
        doc,
        2020,
        2080,
        "Grid spacing mm",
        "Grid Spacing mm",
        100,
        0,
        1000,
        2,
    )
    grid_major = _add_slider(
        doc, 2020, 2150, "Grid major every", "Grid Major Every", 5, 1, 20, 0
    )
    grid_margin = _add_slider(
        doc, 2020, 2220, "Grid margin mm", "Grid Margin mm", 10, 0, 500, 2
    )
    registration_size = _add_slider(
        doc,
        2020,
        2570,
        "Registration size mm",
        "Registration Size mm",
        10,
        1,
        100,
        2,
    )
    registration_inset = _add_slider(
        doc,
        2020,
        2640,
        "Registration inset mm",
        "Registration Inset mm",
        15,
        0,
        500,
        2,
    )
    sequence_start = _add_slider(
        doc, 2020, 2710, "Sequence start", "Sequence Start", 1, 1, 9999, 0
    )
    tolerance = _add_number(
        doc, 2020, 2780, "Preparation tolerance", "Prep Tolerance", 0.0001
    )
    units = _add_number(
        doc,
        2020,
        2850,
        "Preparation Units per mm",
        "Prep units/mm",
        model_units_per_mm,
    )
    fold_prefix = _add_text(
        doc, 1760, 2860, "Fold ID prefix", "Fold Prefix", "F"
    )

    show_grid = _add_boolean(doc, 1760, 2940, "Show grid", "Show Grid", True)
    show_dimensions = _add_boolean(
        doc, 1760, 3000, "Show dimensions", "Show Dimensions", True
    )

    inputs = [
        ("master_m", GH_ParamAccess.list, "Curve"),
        ("master_v", GH_ParamAccess.list, "Curve"),
        ("fabrication_m", GH_ParamAccess.list, "Curve"),
        ("fabrication_v", GH_ParamAccess.list, "Curve"),
        ("units_per_mm", GH_ParamAccess.item, "double"),
        ("tolerance", GH_ParamAccess.item, "double"),
        ("sheet_width_mm", GH_ParamAccess.item, "double"),
        ("sheet_height_mm", GH_ParamAccess.item, "double"),
        ("origin_x_mm", GH_ParamAccess.item, "double"),
        ("origin_y_mm", GH_ParamAccess.item, "double"),
        ("grid_spacing_mm", GH_ParamAccess.item, "double"),
        ("grid_major_every", GH_ParamAccess.item, "double"),
        ("grid_margin_mm", GH_ParamAccess.item, "double"),
        ("registration_style", GH_ParamAccess.item, "double"),
        ("registration_size_mm", GH_ParamAccess.item, "double"),
        ("registration_inset_mm", GH_ParamAccess.item, "double"),
        ("registration_set", GH_ParamAccess.item, "double"),
        ("fold_prefix", GH_ParamAccess.item, "string"),
        ("sequence_mode", GH_ParamAccess.item, "double"),
        ("sequence_start", GH_ParamAccess.item, "double"),
        ("show_grid", GH_ParamAccess.item, "bool"),
        ("show_dimensions", GH_ParamAccess.item, "bool"),
        ("offset_x_mm", GH_ParamAccess.item, "double"),
        ("offset_y_mm", GH_ParamAccess.item, "double"),
    ]
    outputs = [
        "sheet_outline",
        "sheet_boundary",
        "grid_minor",
        "grid_major",
        "origin_point",
        "origin_axes",
        "registration_marks",
        "registration_points",
        "dimensions",
        "dimension_labels",
        "fold_ids",
        "fold_id_report",
        "sequence_labels",
        "report",
        "error",
    ]
    script = _add_python_component(
        doc,
        2280,
        1800,
        "Sheet Preparation",
        _embedded_sheet_preparation_source(),
        inputs,
        outputs,
    )
    sources = [
        master_m,
        master_v,
        fabrication_m,
        fabrication_v,
        units,
        tolerance,
        sheet_width,
        sheet_height,
        origin_x,
        origin_y,
        grid_spacing,
        grid_major,
        grid_margin,
        registration_style,
        registration_size,
        registration_inset,
        registration_set,
        fold_prefix,
        sequence_mode,
        sequence_start,
        show_grid,
        show_dimensions,
    ]
    for index, source_value in enumerate(sources):
        _connect(script, index, source_value)

    lookup = {parameter.Name: parameter for parameter in script.Params.Output}
    output_params = {}
    output_specs = [
        ("sheet_outline", "SHEET Outline", "SHEET Outline", "curve", 2500, 1800),
        ("sheet_boundary", "SHEET Boundary", "SHEET Boundary", "curve", 2500, 1870),
        ("grid_minor", "GRID Minor", "GRID Minor", "curve", 2500, 1940),
        ("grid_major", "GRID Major", "GRID Major", "curve", 2500, 2010),
        ("origin_point", "ORIGIN Point", "ORIGIN Point", "point", 2500, 2080),
        ("origin_axes", "ORIGIN Axes", "ORIGIN Axes", "curve", 2500, 2150),
        ("registration_marks", "REGISTRATION Marks", "REGISTRATION Marks", "curve", 2500, 2220),
        ("registration_points", "REGISTRATION Points", "REGISTRATION Points", "point", 2500, 2290),
        ("dimensions", "DIMENSIONS", "DIMENSIONS", "curve", 2500, 2360),
        ("dimension_labels", "DIMENSION Labels", "DIMENSION Labels", "geometry", 2500, 2430),
        ("fold_ids", "FOLD IDs", "FOLD IDs", "geometry", 2500, 2500),
        ("fold_id_report", "FOLD ID Report", "FOLD ID Report", "string", 2500, 2570),
        ("sequence_labels", "SEQUENCE Labels", "SEQUENCE Labels", "geometry", 2500, 2640),
        ("report", "PREP Report", "PREP Report", "string", 2500, 2710),
        ("error", "PREP Error", "PREP Error", "string", 2500, 2780),
    ]
    for key, name, nickname, kind, x, y in output_specs:
        if kind == "curve":
            cls = Grasshopper.Kernel.Parameters.Param_Curve
        elif kind == "point":
            cls = Grasshopper.Kernel.Parameters.Param_Point
        elif kind == "string":
            cls = Grasshopper.Kernel.Parameters.Param_String
        else:
            cls = Grasshopper.Kernel.Parameters.Param_Geometry
        parameter = _add_param(doc, cls(), x, y, name, nickname)
        parameter.AddSource(lookup[key])
        output_params[key] = parameter

    previews = [
        _add_preview(doc, output_params["sheet_outline"], Color.DimGray, 2900, 1800, "Preview Sheet Outline"),
        _add_preview(doc, output_params["grid_minor"], Color.LightGray, 2900, 1880, "Preview Grid Minor"),
        _add_preview(doc, output_params["grid_major"], Color.Gray, 2900, 1960, "Preview Grid Major"),
        _add_preview(doc, output_params["registration_marks"], Color.Orange, 2900, 2040, "Preview Registration"),
        _add_preview(doc, output_params["dimensions"], Color.MidnightBlue, 2900, 2120, "Preview Dimensions"),
        _add_preview(doc, output_params["fold_ids"], Color.Black, 2900, 2200, "Preview Fold IDs"),
        _add_preview(doc, output_params["sequence_labels"], Color.DarkMagenta, 2900, 2280, "Preview Sequence"),
    ]
    for preview in previews:
        if getattr(preview, "NickName", "") not in {
            "Preview Fold IDs",
            "Preview Sequence",
        }:
            preview.Hidden = True
    legend = _add_static_panel(
        doc,
        2280,
        3380,
        "SHEET PREPARATION",
        "Read-only. Does not modify MASTER, SIMULATION or FABRICATION.\n"
        "Sheet boundary, grid, registration, dimensions and fold IDs are separate\n"
        "preparation outputs. Wire SHEET Boundary to Region manually if needed.\n"
        "The sheet is a single part region; no section grid is produced.",
    )
    objects.extend(
        [
            sequence_mode,
            registration_style,
            registration_set,
            sheet_width,
            sheet_height,
            origin_x,
            origin_y,
            grid_spacing,
            grid_major,
            grid_margin,
            registration_size,
            registration_inset,
            sequence_start,
            tolerance,
            units,
            fold_prefix,
            show_grid,
            show_dimensions,
            script,
            *output_params.values(),
            *previews,
            legend,
        ]
    )
    return {
        "objects": objects,
        "previews": [p for p in previews if not getattr(p, "Hidden", False)],
        "report": output_params["report"],
        "error": output_params["error"],
        "registrationStyle": registration_style,
        "registrationSet": registration_set,
        "component": script,
    }


def _embedded_material_profiles_source():
    project_dir = Path(__file__).resolve().parent
    pure_source = (project_dir / "material_profiles.py").read_text(
        encoding="utf-8"
    )
    rhino_source = (project_dir / "rhino_material_profiles.py").read_text(
        encoding="utf-8"
    )
    pure_source = re.sub(
        r"^from __future__ import .*$", "", pure_source, flags=re.MULTILINE
    )
    rhino_source = re.sub(
        r"^from __future__ import .*$", "", rhino_source, flags=re.MULTILINE
    )
    driver = """

profile_result = process_material_profiles(profiles_json, material_index)
material_name = profile_result["name"]
material_tested = profile_result["tested"]
material_thickness_mm = profile_result["thickness_mm"]
material_speed_pct = profile_result["speed_pct"]
material_power_pct = profile_result["power_pct"]
material_frequency_pct = profile_result["frequency_pct"]
material_passes = profile_result["passes"]
material_report = profile_result["report"]
material_error = profile_result["error"]
"""
    return pure_source + "\n\n" + rhino_source + driver


def _build_material_profiles_group(doc, model_units_per_mm):
    objects = []
    material = _add_named_value_list(
        doc,
        1760,
        3600,
        "Material",
        "Material",
        [
            ("Brass", "0"),
            ("Tin", "1"),
            ("Copper", "2"),
            ("Mild steel", "3"),
            ("Aluminium", "4"),
        ],
    )
    profile_data = _add_static_panel(
        doc,
        1760,
        3700,
        "PROFILE DATA — EDIT JSON",
        DEFAULT_PROFILE_JSON,
    )
    profile_data.Properties.Multiline = True
    profile_data.Properties.ScrollBar = True
    _track_setting(profile_data)
    component = _add_python_component(
        doc,
        2280,
        3600,
        "Material Profiles",
        _embedded_material_profiles_source(),
        [
            ("profiles_json", GH_ParamAccess.item, "string"),
            ("material_index", GH_ParamAccess.item, "double"),
        ],
        [
            "material_name",
            "material_tested",
            "material_thickness_mm",
            "material_speed_pct",
            "material_power_pct",
            "material_frequency_pct",
            "material_passes",
            "material_report",
            "material_error",
        ],
    )
    _connect(component, 0, profile_data)
    _connect(component, 1, material)
    lookup = {parameter.Name: parameter for parameter in component.Params.Output}
    output_params = {}
    output_specs = [
        ("material_name", "MATERIAL Name", "MATERIAL Name", "string", 2500, 3600),
        ("material_tested", "MATERIAL Tested", "MATERIAL Tested", "boolean", 2500, 3670),
        ("material_thickness_mm", "MATERIAL Thickness mm", "MATERIAL Thickness mm", "number", 2500, 3740),
        ("material_speed_pct", "MATERIAL Speed %", "MATERIAL Speed %", "number", 2500, 3810),
        ("material_power_pct", "MATERIAL Power %", "MATERIAL Power %", "number", 2500, 3880),
        ("material_frequency_pct", "MATERIAL Frequency %", "MATERIAL Frequency %", "number", 2500, 3950),
        ("material_passes", "MATERIAL Passes", "MATERIAL Passes", "number", 2500, 4020),
        ("material_report", "MATERIAL Report", "MATERIAL Report", "string", 2500, 4090),
        ("material_error", "MATERIAL Error", "MATERIAL Error", "string", 2500, 4160),
    ]
    for key, name, nickname, kind, x, y in output_specs:
        if kind == "string":
            cls = Grasshopper.Kernel.Parameters.Param_String
        elif kind == "boolean":
            cls = Grasshopper.Kernel.Parameters.Param_Boolean
        else:
            cls = Grasshopper.Kernel.Parameters.Param_Number
        parameter = _add_param(doc, cls(), x, y, name, nickname)
        parameter.AddSource(lookup[key])
        output_params[key] = parameter
    objects.extend(
        [
            material,
            profile_data,
            component,
            *output_params.values(),
        ]
    )
    return {"objects": objects, "previews": [], "report": output_params["material_report"], "error": output_params["material_error"]}


def _embedded_nesting_source():
    project_dir = Path(__file__).resolve().parent
    pure_source = (project_dir / "nesting.py").read_text(encoding="utf-8")
    rhino_source = (project_dir / "rhino_nesting.py").read_text(
        encoding="utf-8"
    )
    pure_source = re.sub(
        r"^from __future__ import .*$", "", pure_source, flags=re.MULTILINE
    )
    rhino_source = re.sub(
        r"^from __future__ import .*$", "", rhino_source, flags=re.MULTILINE
    )
    driver = """

nest_result = process_nesting(
    material,
    borders,
    bed_width_mm,
    bed_height_mm,
    spacing_mm,
    angle_step_deg,
    grid_step_mm,
    cancel,
    units_per_mm,
)
placed_borders = nest_result["placed"]
unplaced_borders = nest_result["unplaced"]
placed_count = nest_result["placed_count"]
unplaced_count = nest_result["unplaced_count"]
utilization_pct = nest_result["utilization_pct"]
report = nest_result["report"]
error = nest_result["error"]
material_out = nest_result["material"]
"""
    return pure_source + "\n\n" + rhino_source + driver


def _build_nesting_group(doc, model_units_per_mm):
    objects = []
    bed_width = _add_slider(
        doc, 2020, 4300, "Bed width mm", "Bed Width mm", 600, 100, 2000, 2
    )
    bed_height = _add_slider(
        doc, 2020, 4370, "Bed height mm", "Bed Height mm", 300, 100, 2000, 2
    )
    material = _add_boundary_param(
        doc,
        1760,
        4300,
        300 * model_units_per_mm,
        300 * model_units_per_mm,
        "NEST Material Curve",
        "NEST Material",
    )
    borders = _add_curve_list(
        doc,
        1760,
        4380,
        "NEST Border Curves",
        "NEST Borders",
        [
            (120 * model_units_per_mm, 80 * model_units_per_mm),
            (60 * model_units_per_mm, 60 * model_units_per_mm),
        ],
    )
    spacing = _add_slider(
        doc, 2020, 4440, "Nesting spacing mm", "NEST Spacing mm", 1.5, 0.0, 50.0, 2
    )
    angle_step = _add_slider(
        doc, 2020, 4510, "Nesting rotation step deg", "NEST Angle Step", 15, 1, 90, 0
    )
    grid_step = _add_slider(
        doc, 2020, 4580, "Nesting grid step mm", "NEST Grid Step", 5, 1, 50, 1
    )
    cancel = _add_boolean(
        doc, 1760, 4460, "Cancel nesting", "NEST Cancel", False
    )
    units = _add_number(
        doc, 1760, 4540, "Nesting Units per mm", "NEST units/mm", model_units_per_mm
    )
    component = _add_python_component(
        doc,
        2280,
        4300,
        "Border Nesting",
        _embedded_nesting_source(),
        [
            ("material", GH_ParamAccess.item, "Curve"),
            ("borders", GH_ParamAccess.list, "Curve"),
            ("bed_width_mm", GH_ParamAccess.item, "double"),
            ("bed_height_mm", GH_ParamAccess.item, "double"),
            ("spacing_mm", GH_ParamAccess.item, "double"),
            ("angle_step_deg", GH_ParamAccess.item, "double"),
            ("grid_step_mm", GH_ParamAccess.item, "double"),
            ("cancel", GH_ParamAccess.item, "bool"),
            ("units_per_mm", GH_ParamAccess.item, "double"),
        ],
        [
            "placed_borders",
            "unplaced_borders",
            "placed_count",
            "unplaced_count",
            "utilization_pct",
            "report",
            "error",
            "material_out",
        ],
    )
    for index, source_value in enumerate(
        [
            material,
            borders,
            bed_width,
            bed_height,
            spacing,
            angle_step,
            grid_step,
            cancel,
            units,
        ]
    ):
        _connect(component, index, source_value)
    lookup = {parameter.Name: parameter for parameter in component.Params.Output}
    output_params = {}
    output_specs = [
        ("placed_borders", "NEST Placed Borders", "NEST Placed", "curve", 2500, 4300),
        ("unplaced_borders", "NEST Unplaced Borders", "NEST Unplaced", "curve", 2500, 4370),
        ("placed_count", "NEST Placed Count", "NEST Placed Count", "number", 2500, 4440),
        ("unplaced_count", "NEST Unplaced Count", "NEST Unplaced Count", "number", 2500, 4510),
        ("utilization_pct", "NEST Utilisation %", "NEST Utilisation", "number", 2500, 4580),
        ("report", "NEST Report", "NEST Report", "string", 2500, 4650),
        ("error", "NEST Error", "NEST Error", "string", 2500, 4720),
        ("material_out", "NEST Material Output", "NEST Material Out", "curve", 2500, 4790),
    ]
    for key, name, nickname, kind, x, y in output_specs:
        if kind == "curve":
            cls = Grasshopper.Kernel.Parameters.Param_Curve
        elif kind == "number":
            cls = Grasshopper.Kernel.Parameters.Param_Number
        else:
            cls = Grasshopper.Kernel.Parameters.Param_String
        parameter = _add_param(doc, cls(), x, y, name, nickname)
        parameter.AddSource(lookup[key])
        output_params[key] = parameter
    previews = [
        _add_preview(doc, output_params["material_out"], Color.DimGray, 2900, 4300, "Preview Nest Material"),
        _add_preview(doc, output_params["placed_borders"], Color.Green, 2900, 4380, "Preview Nest Placed"),
        _add_preview(doc, output_params["unplaced_borders"], Color.Red, 2900, 4460, "Preview Nest Unplaced"),
    ]
    note = _add_static_panel(
        doc,
        2280,
        4630,
        "BORDER NESTING",
        "Select one closed material curve and any number of closed border curves.\n"
        "The solver tries rotations and grid positions, keeps the most borders it can place,\n"
        "and reports unplaced borders. Use NEST Cancel to stop and keep the last valid layout.\n"
        "Material must fit the machine bed. Spacing is the gap between parts and material edge.",
    )
    objects.extend(
        [
            bed_width,
            bed_height,
            material,
            borders,
            spacing,
            angle_step,
            grid_step,
            cancel,
            units,
            component,
            *output_params.values(),
            *previews,
            note,
        ]
    )
    return {
        "objects": objects,
        "previews": previews,
        "report": output_params["report"],
        "error": output_params["error"],
        "placed": output_params["placed_borders"],
        "unplaced": output_params["unplaced_borders"],
        "material": output_params["material_out"],
    }


def _rewire_param(param, source):
    param.RemoveAllSources()
    if hasattr(source, "Params") and hasattr(source.Params, "Output"):
        if not source.Params.Output:
            raise BuildError("Rewire source has no output")
        source = source.Params.Output[0]
    param.AddSource(source)


def _embedded_multi_border_source():
    project_dir = Path(__file__).resolve().parent
    pure_source = (project_dir / "periodic_field.py").read_text(
        encoding="utf-8"
    )
    periodic_source = (project_dir / "rhino_periodic_field.py").read_text(
        encoding="utf-8"
    )
    rhino_source = (project_dir / "rhino_multi_border_field.py").read_text(
        encoding="utf-8"
    )
    pure_source = re.sub(
        r"^from __future__ import .*$", "", pure_source, flags=re.MULTILINE
    )
    periodic_source = re.sub(
        r"^from __future__ import .*$",
        "",
        periodic_source,
        flags=re.MULTILINE,
    )
    rhino_source = re.sub(
        r"^from __future__ import .*$", "", rhino_source, flags=re.MULTILINE
    )
    driver = """

field_result = process_multi_border_field(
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
)
master_m = field_result["master_m"]
master_v = field_result["master_v"]
simulation_m = field_result["simulation_m"]
simulation_v = field_result["simulation_v"]
fabrication_m = field_result["fabrication_m"]
fabrication_v = field_result["fabrication_v"]
trim_circles = field_result["trim_circles"]
inset_boundary = field_result["inset_boundary"]
report = field_result["report"]
error = field_result["error"]
"""
    return pure_source + "\n\n" + periodic_source + "\n\n" + rhino_source + driver


def _build_multi_border_field_group(doc, layout, selected_units, placed_borders):
    objects = []
    component = _add_python_component(
        doc,
        2280,
        560,
        "Multi-Border Field",
        _embedded_multi_border_source(),
        [
            ("boundaries", GH_ParamAccess.list, "Curve"),
            ("units_m", GH_ParamAccess.list, "Curve"),
            ("units_v", GH_ParamAccess.list, "Curve"),
            ("m_cell_x", GH_ParamAccess.item, "double"),
            ("m_cell_y", GH_ParamAccess.item, "double"),
            ("v_cell_x", GH_ParamAccess.item, "double"),
            ("v_cell_y", GH_ParamAccess.item, "double"),
            ("scale_factor", GH_ParamAccess.item, "double"),
            ("rotation", GH_ParamAccess.item, "double"),
            ("units_per_mm", GH_ParamAccess.item, "double"),
            ("hole_diameter_mm", GH_ParamAccess.item, "double"),
            ("boundary_inset_mm", GH_ParamAccess.item, "double"),
            ("tolerance", GH_ParamAccess.item, "double"),
        ],
        [
            "master_m",
            "master_v",
            "simulation_m",
            "simulation_v",
            "fabrication_m",
            "fabrication_v",
            "trim_circles",
            "inset_boundary",
            "report",
            "error",
        ],
    )
    sources = [
        placed_borders,
        selected_units[0],
        selected_units[1],
        layout["cells"][0],
        layout["cells"][1],
        layout["cells"][2],
        layout["cells"][3],
        layout["scaleFactor"],
        layout["radians"],
        layout["units"],
        layout["holeDiameter"],
        layout["boundaryInset"],
        layout["tolerance"],
    ]
    for index, source_value in enumerate(sources):
        _connect(component, index, source_value)
    lookup = {parameter.Name: parameter for parameter in component.Params.Output}
    report = _add_param(
        doc,
        Grasshopper.Kernel.Parameters.Param_String(),
        2500,
        720,
        "MULTI Report",
        "MULTI Report",
    )
    report.AddSource(lookup["report"])
    error = _add_param(
        doc,
        Grasshopper.Kernel.Parameters.Param_String(),
        2500,
        790,
        "MULTI Error",
        "MULTI Error",
    )
    error.AddSource(lookup["error"])
    objects.extend([component, report, error])
    layout["distribution"].extend(objects)
    return {"component": component, "lookup": lookup, "objects": objects}


def _embedded_two_sided_source():
    project_dir = Path(__file__).resolve().parent
    stroke_source = (project_dir / "stroke.py").read_text(encoding="utf-8")
    pure_source = (project_dir / "two_sided.py").read_text(encoding="utf-8")
    rhino_source = (project_dir / "rhino_two_sided.py").read_text(
        encoding="utf-8"
    )
    stroke_source = re.sub(
        r"^from __future__ import .*$", "", stroke_source, flags=re.MULTILINE
    )
    pure_source = re.sub(
        r"^from __future__ import .*$", "", pure_source, flags=re.MULTILINE
    )
    rhino_source = re.sub(
        r"^from __future__ import .*$", "", rhino_source, flags=re.MULTILINE
    )
    driver = """

two_result = process_two_sided(
    material,
    borders,
    boundary_inset_mm,
    master_m,
    master_v,
    fabrication_m,
    fabrication_v,
    registration_size_mm,
    registration_margin_mm,
    view_gap_mm,
    bed_width_mm,
    bed_height_mm,
    units_per_mm,
    registration_style,
    registration_set,
    stroke_width_mm,
    stroke_end,
)
master_bed = two_result["master_bed"]
master_material = two_result["master_material"]
master_cut = two_result["master_cut"]
master_m_out = two_result["master_m"]
master_v_out = two_result["master_v"]
master_border = two_result["master_border"]
front_border = two_result["front_border"]
back_border = two_result["back_border"]
front_cut = two_result["front_cut"]
back_cut = two_result["back_cut"]
front_mountain = two_result["front_mountain"]
back_valley = two_result["back_valley"]
front_valley = two_result["front_valley"]
back_mountain = two_result["back_mountain"]
front_registration = two_result["front_registration"]
back_registration = two_result["back_registration"]
front_bed = two_result["front_bed"]
back_bed = two_result["back_bed"]
front_material = two_result["front_material"]
back_material = two_result["back_material"]
labels = two_result["labels"]
report = two_result["report"]
error = two_result["error"]
"""
    return (
        stroke_source
        + "\n\n"
        + pure_source
        + "\n\n"
        + rhino_source
        + driver
    )


def _build_two_sided_group(
    doc,
    nesting,
    boundary_inset,
    master_m,
    master_v,
    fabrication_m,
    fabrication_v,
    registration_style,
    registration_set,
    stroke_width,
    stroke_end,
    model_units_per_mm,
):
    objects = []
    registration_size = _add_slider(
        doc,
        2020,
        5000,
        "Registration mark size mm",
        "REG Mark Size mm",
        3.0,
        0.5,
        20.0,
        2,
    )
    registration_margin = _add_slider(
        doc,
        2020,
        5070,
        "Registration waste margin mm",
        "REG Waste Margin mm",
        5.0,
        1.0,
        50.0,
        2,
    )
    view_gap = _add_slider(
        doc,
        2020,
        5140,
        "Back view gap mm",
        "BACK View Gap mm",
        50.0,
        0.0,
        500.0,
        2,
    )
    units = _add_number(
        doc,
        1760,
        5140,
        "Two-sided Units per mm",
        "TWO units/mm",
        model_units_per_mm,
    )
    bed_width = _add_slider(
        doc, 1760, 5000, "Bed width mm", "TWO Bed Width mm", 600, 100, 2000, 2
    )
    bed_height = _add_slider(
        doc, 1760, 5070, "Bed height mm", "TWO Bed Height mm", 300, 100, 2000, 2
    )
    component = _add_python_component(
        doc,
        2280,
        5000,
        "Two-Sided Fabrication",
        _embedded_two_sided_source(),
        [
            ("material", GH_ParamAccess.item, "Curve"),
            ("borders", GH_ParamAccess.list, "Curve"),
            ("boundary_inset_mm", GH_ParamAccess.item, "double"),
            ("master_m", GH_ParamAccess.list, "Curve"),
            ("master_v", GH_ParamAccess.list, "Curve"),
            ("fabrication_m", GH_ParamAccess.list, "Curve"),
            ("fabrication_v", GH_ParamAccess.list, "Curve"),
            ("registration_size_mm", GH_ParamAccess.item, "double"),
            ("registration_margin_mm", GH_ParamAccess.item, "double"),
            ("view_gap_mm", GH_ParamAccess.item, "double"),
            ("bed_width_mm", GH_ParamAccess.item, "double"),
            ("bed_height_mm", GH_ParamAccess.item, "double"),
            ("units_per_mm", GH_ParamAccess.item, "double"),
            ("registration_style", GH_ParamAccess.item, "double"),
            ("registration_set", GH_ParamAccess.item, "double"),
            ("stroke_width_mm", GH_ParamAccess.item, "double"),
            ("stroke_end", GH_ParamAccess.item, "double"),
        ],
        [
            "master_bed",
            "master_material",
            "master_cut",
            "master_m_out",
            "master_v_out",
            "master_border",
            "front_border",
            "back_border",
            "front_cut",
            "back_cut",
            "front_mountain",
            "back_valley",
            "front_valley",
            "back_mountain",
            "front_registration",
            "back_registration",
            "front_bed",
            "back_bed",
            "front_material",
            "back_material",
            "labels",
            "report",
            "error",
        ],
    )
    for index, source_value in enumerate(
        [
            nesting["material"],
            nesting["placed"],
            boundary_inset,
            master_m,
            master_v,
            fabrication_m,
            fabrication_v,
            registration_size,
            registration_margin,
            view_gap,
            bed_width,
            bed_height,
            units,
            registration_style,
            registration_set,
            stroke_width,
            stroke_end,
        ]
    ):
        _connect(component, index, source_value)
    lookup = {parameter.Name: parameter for parameter in component.Params.Output}
    output_params = {}
    output_specs = [
        ("master_bed", "MASTER Bed", "MASTER Bed", "curve", 2500, 4860),
        ("master_material", "MASTER Material", "MASTER Material", "curve", 2500, 4930),
        ("master_cut", "MASTER Cut", "MASTER Cut", "curve", 2500, 5000),
        ("master_m_out", "MASTER M", "MASTER M", "curve", 2500, 5070),
        ("master_v_out", "MASTER V", "MASTER V", "curve", 2500, 5140),
        ("front_cut", "FRONT Cut", "FRONT Cut", "curve", 2500, 5210),
        ("back_cut", "BACK Cut", "BACK Cut", "curve", 2500, 5280),
        ("front_mountain", "FRONT Mountain", "FRONT Mountain", "curve", 2500, 5350),
        ("back_valley", "BACK Valley", "BACK Valley", "curve", 2500, 5420),
        ("front_valley", "FRONT Valley", "FRONT Valley", "curve", 2500, 5490),
        ("back_mountain", "BACK Mountain", "BACK Mountain", "curve", 2500, 5560),
        ("front_registration", "FRONT Registration", "FRONT Registration", "curve", 2500, 5630),
        ("back_registration", "BACK Registration", "BACK Registration", "curve", 2500, 5700),
        ("front_bed", "FRONT Bed", "FRONT Bed", "curve", 2500, 5770),
        ("back_bed", "BACK Bed", "BACK Bed", "curve", 2500, 5840),
        ("front_material", "FRONT Material", "FRONT Material", "curve", 2500, 5910),
        ("back_material", "BACK Material", "BACK Material", "curve", 2500, 5980),
        ("labels", "TWO-SIDED Labels", "TWO-SIDED Labels", "geometry", 2500, 6050),
        ("report", "TWO-SIDED Report", "TWO-SIDED Report", "string", 2500, 6120),
        ("error", "TWO-SIDED Error", "TWO-SIDED Error", "string", 2500, 6190),
        ("front_border", "FRONT Border", "FRONT Border", "curve", 2500, 6260),
        ("back_border", "BACK Border", "BACK Border", "curve", 2500, 6330),
    ]
    for key, name, nickname, kind, x, y in output_specs:
        if kind == "curve":
            cls = Grasshopper.Kernel.Parameters.Param_Curve
        elif kind == "geometry":
            cls = Grasshopper.Kernel.Parameters.Param_Geometry
        else:
            cls = Grasshopper.Kernel.Parameters.Param_String
        parameter = _add_param(doc, cls(), x, y, name, nickname)
        parameter.AddSource(lookup[key])
        output_params[key] = parameter
    previews = [
        _add_preview(doc, output_params["master_bed"], Color.Green, 2900, 4860, "Preview Master Bed"),
        _add_preview(doc, output_params["master_material"], Color.Black, 2900, 4930, "Preview Master Material"),
        _add_preview(doc, output_params["master_cut"], Color.Green, 2900, 5000, "Preview Master Border"),
        _add_preview(doc, output_params["master_m_out"], Color.Gray, 2900, 5070, "Preview Master Mountain"),
        _add_preview(doc, output_params["master_v_out"], Color.LightGray, 2900, 5140, "Preview Master Valley"),
        _add_preview(doc, output_params["front_bed"], Color.DarkGreen, 2900, 5210, "Preview Mountain Bed"),
        _add_preview(doc, output_params["front_material"], Color.Black, 2900, 5280, "Preview Mountain Material"),
        _add_preview(doc, output_params["front_border"], Color.Green, 2900, 5350, "Preview Mountain Border"),
        _add_preview(doc, output_params["front_mountain"], Color.Red, 2900, 5420, "Preview Mountain Score"),
        _add_preview(doc, output_params["back_bed"], Color.DarkGreen, 2900, 5490, "Preview Valley Bed"),
        _add_preview(doc, output_params["back_material"], Color.Black, 2900, 5560, "Preview Valley Material"),
        _add_preview(doc, output_params["back_border"], Color.Green, 2900, 5630, "Preview Valley Border"),
        _add_preview(doc, output_params["back_valley"], Color.Blue, 2900, 5700, "Preview Valley Score"),
        _add_preview(doc, output_params["front_registration"], Color.Magenta, 2900, 5770, "Preview Mountain Registration"),
        _add_preview(doc, output_params["back_registration"], Color.DarkMagenta, 2900, 5840, "Preview Valley Registration"),
        _add_preview(doc, output_params["labels"], Color.Black, 2900, 5910, "Preview Panel Labels"),
    ]
    note = _add_static_panel(
        doc,
        2280,
        5250,
        "TWO-SIDED FABRICATION",
        "CUT: border and registration, cut through both sides.\n"
        "SCORE: crease lines. Front shows mountain; back shows mirrored valley.\n"
        "Registration marks are placed in material waste outside the border.\n"
        "If there is no waste room, TWO-SIDED Error reports it; no mark is placed inside the part.\n"
        "Back view is mirrored about the material vertical centreline and offset for comparison.\n"
        "Layout: PLACEMENT top-left, MASTER top-right, MOUNTAIN bottom-left, VALLEY bottom-right.\n"
        "Panel coordinates follow TWO Bed Width mm, TWO Bed Height mm and BACK View Gap mm.\n"
        "The sheet-preparation frame and fold IDs follow the master panel.\n"
        "The top-left area is reserved for the material/border input curves.\n"
        "Bed frames are green; red = mountain, blue = valley, magenta = registration.",
    )
    objects.extend(
        [
            registration_size,
            registration_margin,
            view_gap,
            units,
            component,
            *output_params.values(),
            *previews,
            note,
        ]
    )
    return {
        "objects": objects,
        "previews": previews,
        "report": output_params["report"],
        "error": output_params["error"],
        "bedWidth": bed_width,
        "bedHeight": bed_height,
        "viewGap": view_gap,
    }


def _build_definition_impl(
    records: dict[str, PatternRecord],
    output_path: Path,
    model_units_per_mm: float,
) -> dict:
    output_path = Path(output_path)
    if output_path.exists() and output_path.name not in ALLOWED_OUTPUTS:
        raise BuildError(f"Refusing to overwrite {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = Grasshopper.Kernel.GH_Document()
    Grasshopper.Instances.ActiveCanvas.Document = doc
    all_objects = []
    SETTINGS_OBJECTS.clear()

    mountain, valley, boundary, unit_m, unit_v = _build_library_group(
        doc, records, model_units_per_mm, all_objects
    )
    (
        selector,
        target,
        rotation,
        rotated,
        origin,
        plane,
        scale_factor,
        radians,
        rotated_units,
        selected_units,
    ) = _build_transform(
        doc,
        mountain,
        valley,
        boundary,
        unit_m,
        unit_v,
        all_objects,
        include_units=True,
    )
    _build_reports(doc, rotated, rotated[2], model_units_per_mm, all_objects)

    layout = _build_unit_field_layout(
        doc,
        selector,
        scale_factor,
        radians,
        rotated_units,
        model_units_per_mm,
        all_objects,
        hole_diameter_default=1.5,
        boundary_inset_default=1.5,
    )
    distribution_objects = layout["distribution"]
    intersection_objects = layout["intersection"]
    sheet_objects = layout["sheet"]
    master_objects = layout["master"]
    simulation_objects = layout["simulation"]
    fabrication_objects = layout["fabrication"]
    sim_previews = layout["previews"]

    nesting = _build_nesting_group(doc, model_units_per_mm)
    nesting_objects = nesting["objects"]
    all_objects.extend(nesting_objects)
    multi = _build_multi_border_field_group(
        doc, layout, rotated_units, nesting["placed"]
    )
    all_objects.extend(multi["objects"])
    for parameter, key in (
        (layout["master"][0], "master_m"),
        (layout["master"][1], "master_v"),
        (layout["simulation"][0], "simulation_m"),
        (layout["simulation"][1], "simulation_v"),
        (layout["fabrication"][0], "fabrication_m"),
        (layout["fabrication"][1], "fabrication_v"),
        (layout["trimCircles"], "trim_circles"),
        (layout["insetBoundary"], "inset_boundary"),
        (layout["error"], "error"),
    ):
        _rewire_param(parameter, multi["lookup"][key])

    preparation = _build_sheet_preparation_group(
        doc, layout, model_units_per_mm
    )
    all_objects.extend(preparation["objects"])

    two_sided = _build_two_sided_group(
        doc,
        nesting,
        layout["boundaryInset"],
        layout["master"][0],
        layout["master"][1],
        layout["fabrication"][0],
        layout["fabrication"][1],
        preparation["registrationStyle"],
        preparation["registrationSet"],
        layout["strokeWidth"],
        layout["strokeEnd"],
        model_units_per_mm,
    )
    all_objects.extend(two_sided["objects"])

    sheet_offset_x = _add_component(
        doc, "Addition", 2280, 3400, "Sheet Offset X"
    )
    sheet_offset_y = _add_component(
        doc, "Addition", 2280, 3470, "Sheet Offset Y"
    )
    _connect(sheet_offset_x, 0, two_sided["bedWidth"])
    _connect(sheet_offset_x, 1, two_sided["viewGap"])
    _connect(sheet_offset_y, 0, two_sided["bedHeight"])
    _connect(sheet_offset_y, 1, two_sided["viewGap"])
    for parameter in preparation["component"].Params.Input:
        if parameter.NickName == "offset_x_mm":
            parameter.AddSource(sheet_offset_x.Params.Output[0])
        elif parameter.NickName == "offset_y_mm":
            parameter.AddSource(sheet_offset_y.Params.Output[0])
    preparation["objects"].extend([sheet_offset_x, sheet_offset_y])
    all_objects.extend([sheet_offset_x, sheet_offset_y])

    validation = _build_validation_group(doc, layout, model_units_per_mm)
    all_objects.extend(validation["objects"])

    material = _build_material_profiles_group(doc, model_units_per_mm)
    all_objects.extend(material["objects"])

    library_objects = [
        obj
        for obj in all_objects
        if getattr(obj, "NickName", "") in {
            "M Library",
            "V Library",
            "Boundary Library",
            "M Unit",
            "V Unit",
            "A. PATTERN LIBRARY",
        }
    ]
    selection_objects = [
        selector,
        *[
            obj
            for obj in all_objects
            if getattr(obj, "NickName", "")
            in {
                "M Branch",
                "V Branch",
                "Boundary Branch",
                "M Unit Branch",
                "V Unit Branch",
            }
        ],
    ]
    preview_names = {
        "Preview Mountain",
        "Preview Valley",
        "Preview Boundary",
        "Preview SIM M",
        "Preview SIM V",
        "Preview SIM Boundary",
        "Preview Sheet Boundary",
    }
    transform_objects = [
        obj
        for obj in all_objects
        if obj not in library_objects
        and obj not in selection_objects
        and obj not in master_objects
        and obj not in simulation_objects
        and obj not in fabrication_objects
        and obj not in distribution_objects
        and obj not in sheet_objects
        and obj not in intersection_objects
        and obj not in validation["objects"]
        and obj not in preparation["objects"]
        and obj not in material["objects"]
        and obj not in nesting_objects
        and obj not in two_sided["objects"]
        and getattr(obj, "NickName", "") not in preview_names
    ]

    groups = [
        _add_group(doc, "A Pattern Library", library_objects),
        _add_group(doc, "B Pattern Selection", selection_objects),
        _add_group(doc, "C Pattern Transformation", transform_objects),
        _add_group(doc, "D Pattern Distribution", distribution_objects),
        _add_group(doc, "F Geometric Validation", validation["objects"]),
        _add_group(doc, "G Intersection Processing", intersection_objects),
        _add_group(doc, "J Sheet Layout", sheet_objects),
        _add_group(
            doc,
            "H Simulation Output",
            simulation_objects
            + [
                obj
                for obj in all_objects
                if getattr(obj, "NickName", "")
                in {"Preview SIM M", "Preview SIM V"}
            ],
        ),
        _add_group(doc, "I Fabrication Output", fabrication_objects),
        _add_group(doc, "K Sheet Preparation", preparation["objects"]),
        _add_group(doc, "M Material Profiles", material["objects"]),
        _add_group(doc, "N Border Nesting", nesting_objects),
        _add_group(doc, "Q Two-Sided Fabrication", two_sided["objects"]),
    ]

    _hide_preview(doc, list(doc.Objects))
    _show_preview(
        doc,
        two_sided["previews"] + preparation["previews"],
    )
    for index, obj in enumerate(SETTINGS_OBJECTS):
        _set_pivot(
            obj,
            -2400 + (index % 3) * 380,
            -900 + (index // 3) * 90,
        )
    settings_title = _add_static_panel(
        doc,
        -2400,
        -980,
        "USER SETTINGS",
        "All user controls are gathered here. The processing groups contain the\n"
        "geometry components and outputs; this group contains the editable inputs.",
    )
    all_objects.append(settings_title)
    groups.append(
        _add_group(
            doc,
            "USER SETTINGS",
            SETTINGS_OBJECTS + [settings_title],
        )
    )
    two_sided_outputs = [
        obj for obj in all_objects if _is_two_sided_output(obj)
    ]
    groups.append(_add_group(doc, "TWO-SIDED OUTPUT", two_sided_outputs))
    render_objects = [
        obj for obj in doc.Objects if _is_preview_object(obj)
    ]
    groups.append(_add_group(doc, "RENDERING", render_objects))
    _include_preview_swatches(doc, groups)
    layout_objects = _apply_saved_layout(doc)
    doc.NewSolution(True)
    errors = _runtime_messages(doc)

    io = Grasshopper.Kernel.GH_DocumentIO()
    io.Document = doc
    if not io.SaveQuiet(str(output_path)):
        raise BuildError(f"Could not save Grasshopper definition: {output_path}")

    return {
        "path": str(output_path),
        "objectCount": len(doc.Objects),
        "groupNames": [group.Name for group in groups],
        "selectorValues": ["{0}", "{1}", "{2}", "{3}"],
        "solverErrors": errors,
        "layoutObjects": layout_objects,
        "unitsPerMm": model_units_per_mm,
        "defaults": {
            "targetSizeMm": float(str(target.Slider.Value)),
            "rotationDegrees": float(str(rotation.Slider.Value)),
            "selector": str(selector.ListItems[0].Name),
        },
    }


def build_programmed_folds(
    records: dict[str, PatternRecord],
    output_path: Path,
    model_units_per_mm: float,
) -> dict:
    canvas = Grasshopper.Instances.ActiveCanvas
    if canvas is None or canvas.Document is None:
        raise BuildError("A Grasshopper 1 canvas must be open")
    rhino_doc = Rhino.RhinoDoc.ActiveDoc
    validate_session_paths(
        getattr(rhino_doc, "Path", "") or "",
        getattr(canvas.Document, "FilePath", "") or "",
    )
    previous_document = canvas.Document
    try:
        return _build_definition_impl(
            records, output_path, model_units_per_mm
        )
    finally:
        canvas.Document = previous_document
