"""Programmed Folds Rhino interface.

Run from Rhino with:

    _-RunPythonScript "<repo>\\tools\\rhino_ui.py"

or use the installed PFUI command alias and toolbar button.

The dialog discovers the USER SETTINGS controls in the loaded
Programmed Folds.gh definition, applies changes, solves the definition and
bakes the fabrication output to named Rhino layers.
"""

import os
import sys
import traceback

try:
    text_type = unicode
except NameError:
    text_type = str

WORKSPACE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CANONICAL = os.path.join(WORKSPACE, "definitions", "Programmed Folds.gh")
BRAND_ICON = os.path.join(WORKSPACE, "assets", "branding", "PF.ico")
BRAND_MARK = os.path.join(WORKSPACE, "assets", "branding", "PF-512.png")

if WORKSPACE not in sys.path:
    sys.path.insert(0, WORKSPACE)

import Eto.Drawing as drawing
import Eto.Forms as forms
import Grasshopper
import Rhino
import System
import System.Drawing as sd
from Grasshopper.Kernel.Data import GH_Path
from Grasshopper.Kernel.Types import GH_Curve, GH_Number, GH_String
from System.Globalization import CultureInfo

try:
    from System import Decimal
except ImportError:  # pragma: no cover - Rhino always provides System.Decimal
    Decimal = None


HIDDEN = set(
    [
        "0x",
        "0y",
        "0z",
        "bounds0",
        "bounds0y",
        "bounds0z",
        "mm/model",
        "units/mm",
        "Base 64",
        "USER SETTINGS",
    ]
)

CATEGORY_ORDER = [
    "Pattern",
    "Bed & Material",
    "Nesting",
    "Two-Sided",
    "Sheet & Marking",
    "Validation",
    "Material",
    "Advanced",
]

CATEGORY_MAP = {
    "Pattern": set(
        [
            "Pattern",
            "Target Size mm",
            "Rotation deg",
        ]
    ),
    "Bed & Material": set(
        [
            "Bed Width mm",
            "Bed Height mm",
            "TWO Bed Width mm",
            "TWO Bed Height mm",
            "NEST Material",
            "NEST Borders",
            "Region",
            "Sheet Width mm",
            "Sheet Height mm",
            "Sheet Origin X mm",
            "Sheet Origin Y mm",
        ]
    ),
    "Nesting": set(
        [
            "NEST Spacing mm",
            "NEST Angle Step",
            "NEST Grid Step",
            "NEST Cancel",
        ]
    ),
    "Two-Sided": set(
        [
            "REG Mark Size mm",
            "REG Waste Margin mm",
            "BACK View Gap mm",
            "Score Stroke mm",
            "Score Stroke End",
        ]
    ),
    "Sheet & Marking": set(
        [
            "Grid Spacing mm",
            "Grid Major Every",
            "Grid Margin mm",
            "Registration",
            "Registration Set",
            "Registration Size mm",
            "Registration Inset mm",
            "Fold Prefix",
            "Label",
            "Sequence Start",
            "Show Grid",
            "Show Dimensions",
            "Hole diameter mm",
            "Boundary inset mm",
        ]
    ),
    "Validation": set(
        [
            "Validate",
            "Max Lines",
            "Min Angle deg",
            "Min Seg mm",
            "Max Seg mm",
            "Min Space mm",
            "Min Vertex mm",
            "Val Tolerance",
            "Val units/mm",
        ]
    ),
    "Material": set(
        [
            "Material",
            u"PROFILE DATA \u2014 EDIT JSON",
        ]
    ),
    "Advanced": set(
        [
            "Tolerance",
            "Prep Tolerance",
            "Prep units/mm",
            "NEST units/mm",
            "TWO units/mm",
        ]
    ),
}

LAYER_BAKES = {
    "PF_MASTER": (
        sd.Color.FromArgb(90, 90, 90),
        [
            "MASTER Material",
            "MASTER Cut",
            "MASTER M",
            "MASTER V",
        ],
    ),
    "PF_REGISTRATION": (
        sd.Color.FromArgb(200, 0, 160),
        ["FRONT Registration"],
    ),
    "PF_MOUNTAIN_SCORE": (
        sd.Color.FromArgb(220, 30, 30),
        ["FRONT Mountain"],
    ),
    "PF_VALLEY_SCORE": (
        sd.Color.FromArgb(30, 80, 210),
        ["BACK Valley"],
    ),
    "PF_PART_OUTLINE": (
        sd.Color.FromArgb(0, 150, 80),
        ["FRONT Border"],
    ),
    "PF_HELPERS": (
        sd.Color.FromArgb(255, 140, 0),
        ["TRIM Circles", "INSET Boundary"],
    ),
}

REPORT_NAMES = [
    "PREP Report",
    "PREP Error",
    "MATERIAL Report",
    "MATERIAL Error",
    "NEST Report",
    "NEST Error",
    "MULTI Report",
    "MULTI Error",
    "VALIDATION Report",
    "VALIDATION Error",
    "TWO-SIDED Report",
    "TWO-SIDED Error",
    "FOLD ID Report",
]
ERROR_NAMES = [name for name in REPORT_NAMES if name.endswith("Error")]

DEFAULT_WIDTH = 880
COMPACT_HEIGHT = 680
CURVE_MULTIPLE = {"NEST Borders"}

_FORM = None


def _text(value):
    try:
        return text_type(value)
    except Exception:
        return str(value)


def _category(nickname):
    for category, names in CATEGORY_MAP.items():
        if nickname in names:
            return category
    return "Advanced"


def _settings_group(doc):
    for obj in doc.Objects:
        if getattr(obj, "Name", "") == "USER SETTINGS" and hasattr(
            obj, "ObjectIDs"
        ):
            return obj
    return None


def _ensure_doc():
    canvas = Grasshopper.Instances.ActiveCanvas
    if canvas is None:
        raise RuntimeError("Grasshopper is not loaded")
    doc = canvas.Document
    if doc is not None and _settings_group(doc) is not None:
        doc.NewSolution(True)
        return doc
    if not os.path.exists(CANONICAL):
        raise RuntimeError(
            "Programmed Folds definition not found: " + CANONICAL
        )
    document_io = Grasshopper.Kernel.GH_DocumentIO()
    document_io.Open(CANONICAL)
    doc = document_io.Document
    if doc is None:
        raise RuntimeError("Could not open " + CANONICAL)
    canvas.Document = doc
    doc.NewSolution(True)
    return doc


def _settings_objects(doc):
    group = _settings_group(doc)
    if group is None:
        raise RuntimeError("USER SETTINGS group not found")
    objects = []
    for object_id in list(group.ObjectIDs):
        obj = doc.FindObject(object_id, True)
        if obj is None:
            continue
        nickname = getattr(obj, "NickName", "")
        if nickname in HIDDEN:
            continue
        objects.append(obj)
    objects.sort(key=lambda obj: getattr(obj, "NickName", ""))
    return objects


def _find_param(doc, nickname):
    group = _settings_group(doc)
    if group is not None:
        for object_id in list(group.ObjectIDs):
            obj = doc.FindObject(object_id, True)
            if obj is not None and getattr(obj, "NickName", "") == nickname:
                return obj
    for obj in doc.Objects:
        if getattr(obj, "NickName", "") == nickname:
            return obj
    return None


def _values(param):
    output = []
    for source in (
        getattr(param, "VolatileData", None),
        getattr(param, "PersistentData", None),
    ):
        if source is None:
            continue
        try:
            paths = list(source.Paths)
        except Exception:
            continue
        for path in paths:
            try:
                branch = source.get_Branch(path)
            except Exception:
                continue
            for value in branch:
                item = getattr(value, "Value", value)
                if item is not None:
                    output.append(item)
        if output:
            break
    return output


def _decimal_float(value):
    try:
        return float(value.ToString(CultureInfo.InvariantCulture))
    except Exception:
        try:
            return float(str(value).replace(",", "."))
        except Exception:
            return 0.0


def _curve_button_text(nickname, count, multiple):
    noun = "curves" if multiple else "curve"
    if count <= 0:
        return "Select " + noun + "..."
    return str(count) + " " + noun + " selected - click to change"


def _pick_curves(nickname, multiple):
    filter = Rhino.DocObjects.ObjectType.Curve
    if multiple:
        result, refs = Rhino.Input.RhinoGet.GetMultipleObjects(
            "Select curves for " + nickname + " (Enter to finish)",
            False,
            filter,
        )
    else:
        result, ref = Rhino.Input.RhinoGet.GetOneObject(
            "Select curve for " + nickname,
            False,
            filter,
        )
        refs = [ref] if result == Rhino.Commands.Result.Success else []
    if result != Rhino.Commands.Result.Success:
        return None
    curves = []
    for ref in refs or []:
        try:
            curve = ref.Curve()
        except Exception:
            curve = None
        if curve is None:
            continue
        try:
            curves.append(curve.DuplicateCurve())
        except Exception:
            curves.append(curve)
    return curves


def _apply(bindings, doc, curve_selections=None):
    curve_selections = curve_selections or {}
    for kind, editor, nickname in bindings:
        control = _find_param(doc, nickname)
        if control is None:
            continue
        if kind == "slider":
            control.Slider.Value = Decimal.Parse(
                str(editor.Value), CultureInfo.InvariantCulture
            )
        elif kind == "value":
            index = int(editor.SelectedIndex)
            if index >= 0:
                control.SelectItem(index)
        elif kind == "bool":
            control.Value = bool(editor.Checked)
        elif kind == "panel":
            control.UserText = editor.Text
        elif kind == "string":
            control.PersistentData.Clear()
            control.PersistentData.Append(GH_String(editor.Text))
        elif kind == "number":
            control.PersistentData.Clear()
            control.PersistentData.Append(GH_Number(float(editor.Value)))
        elif kind == "curve":
            selected = curve_selections.get(nickname)
            if selected is not None:
                control.PersistentData.Clear()
                for curve in selected:
                    control.PersistentData.Append(
                        GH_Curve(curve), GH_Path(0)
                    )
    doc.NewSolution(True)


def _layer_index(rhino_doc, name, color):
    for layer in rhino_doc.Layers:
        if layer.Name == name:
            return layer.Index
    added = rhino_doc.Layers.Add(name, color)
    return getattr(added, "Index", added)


def _add_item(rhino_doc, item, attr):
    try:
        if isinstance(item, Rhino.Geometry.Curve):
            return rhino_doc.Objects.AddCurve(item, attr)
        if isinstance(item, Rhino.Geometry.Point3d):
            return rhino_doc.Objects.AddPoint(item, attr)
        if isinstance(item, Rhino.Geometry.Point):
            return rhino_doc.Objects.AddPoint(item.Location, attr)
        if isinstance(item, Rhino.Geometry.TextDot):
            return rhino_doc.Objects.AddTextDot(item, attr)
    except Exception:
        return None
    return None


def _bake_layers(gh_doc, rhino_doc, layer_keys, clear, include_beds):
    count = 0
    for layer_name in layer_keys:
        if layer_name not in LAYER_BAKES:
            continue
        color, nicknames = LAYER_BAKES[layer_name]
        if include_beds and layer_name == "PF_MASTER":
            nicknames = nicknames + ["MASTER Bed"]
        layer_index = _layer_index(rhino_doc, layer_name, color)
        if clear:
            for obj in list(rhino_doc.Objects):
                if obj.Attributes.LayerIndex == layer_index:
                    rhino_doc.Objects.Delete(obj, True)
        for nickname in nicknames:
            param = _find_param(gh_doc, nickname)
            if param is None:
                continue
            for item in _values(param):
                attr = Rhino.DocObjects.ObjectAttributes()
                attr.LayerIndex = layer_index
                attr.ObjectColor = color
                attr.ColorSource = (
                    Rhino.DocObjects.ObjectColorSource.ColorFromObject
                )
                object_id = _add_item(rhino_doc, item, attr)
                if object_id is not None and object_id != System.Guid.Empty:
                    count += 1
    rhino_doc.Views.Redraw()
    return count


def _error_report(gh_doc):
    parts = []
    for name in ERROR_NAMES:
        param = _find_param(gh_doc, name)
        if param is None:
            continue
        values = [
            _text(value).strip()
            for value in _values(param)
            if _text(value).strip()
        ]
        if values:
            parts.append(name + ":\n" + "\n".join(values))
    runtime = []
    for obj in gh_doc.Objects:
        if not hasattr(obj, "RuntimeMessages"):
            continue
        try:
            messages = obj.RuntimeMessages(
                Grasshopper.Kernel.GH_RuntimeMessageLevel.Error
            )
        except Exception:
            continue
        for message in messages:
            runtime.append(
                getattr(obj, "NickName", "Component")
                + ": "
                + _text(message)
            )
    if runtime:
        parts.append("COMPONENT ERRORS:\n" + "\n".join(runtime))
    return "\n\n".join(parts)


def _reports_text(gh_doc):
    parts = []
    errors = _error_report(gh_doc)
    if errors:
        parts.append("ERRORS:\n" + errors)
    for name in REPORT_NAMES:
        if name in ERROR_NAMES:
            continue
        param = _find_param(gh_doc, name)
        if param is None:
            continue
        values = [_text(value) for value in _values(param)]
        if values:
            parts.append(name + ":\n" + "\n".join(values))
    if not parts:
        return "No report values yet. Press Apply & Solve."
    return "\n\n".join(parts)


def _make_label(text, colour=None):
    label = forms.Label()
    label.Text = text
    if colour is not None:
        label.TextColor = colour
    return label


def _make_button(text, handler):
    button = forms.Button()
    button.Text = text
    button.Click += handler
    return button


def build_form():
    gh_doc = _ensure_doc()

    form = forms.Form()
    form.Title = "Programmed Folds"
    form.ClientSize = drawing.Size(DEFAULT_WIDTH, COMPACT_HEIGHT)
    form.Padding = drawing.Padding(10, 10, 10, 20)
    try:
        if Rhino.UI.RhinoEtoApp.MainWindow is not None:
            form.Owner = Rhino.UI.RhinoEtoApp.MainWindow
    except Exception:
        pass
    try:
        form.Icon = drawing.Icon(BRAND_ICON)
    except Exception:
        pass

    tabs = forms.TabControl()
    tabs.Height = 200
    bindings = []
    curve_selections = {}

    by_category = {}
    for category in CATEGORY_ORDER:
        by_category[category] = []
    for obj in _settings_objects(gh_doc):
        by_category[_category(getattr(obj, "NickName", ""))].append(obj)

    for category in CATEGORY_ORDER:
        objects = by_category.get(category, [])
        if not objects:
            continue
        page = forms.TabPage()
        page.Text = category
        scroll = forms.Scrollable()
        scroll.ExpandContentHeight = False
        scroll.ExpandContentWidth = True
        layout = forms.DynamicLayout()
        layout.Padding = drawing.Padding(8)
        layout.Spacing = drawing.Size(6, 6)

        for obj in objects:
            nickname = getattr(obj, "NickName", "")
            kind_name = obj.GetType().Name

            if kind_name == "GH_NumberSlider":
                editor = forms.NumericStepper()
                editor.Height = 24
                editor.MinValue = _decimal_float(obj.Slider.Minimum)
                editor.MaxValue = _decimal_float(obj.Slider.Maximum)
                editor.DecimalPlaces = int(obj.Slider.DecimalPlaces)
                editor.Increment = 10 ** (-editor.DecimalPlaces)
                editor.Value = _decimal_float(obj.Slider.Value)
                bindings.append(("slider", editor, nickname))
            elif kind_name == "GH_ValueList":
                editor = forms.DropDown()
                editor.Height = 24
                for item in obj.ListItems:
                    editor.Items.Add(_text(item.Name))
                editor.SelectedIndex = 0
                try:
                    first = obj.FirstSelectedItem
                except Exception:
                    first = None
                if first is not None:
                    for index, item in enumerate(obj.ListItems):
                        if _text(item.Name) == _text(first.Name):
                            editor.SelectedIndex = index
                            break
                bindings.append(("value", editor, nickname))
            elif kind_name == "GH_BooleanToggle":
                editor = forms.CheckBox()
                editor.Height = 18
                editor.Checked = bool(obj.Value)
                bindings.append(("bool", editor, nickname))
            elif kind_name == "GH_Panel":
                editor = forms.TextArea()
                editor.Text = obj.UserText
                editor.Height = 160
                try:
                    editor.Wrap = False
                except Exception:
                    pass
                bindings.append(("panel", editor, nickname))
            elif kind_name == "Param_String":
                editor = forms.TextBox()
                editor.Height = 24
                values = _values(obj)
                editor.Text = _text(values[0]) if values else ""
                bindings.append(("string", editor, nickname))
            elif kind_name == "Param_Number":
                editor = forms.NumericStepper()
                editor.Height = 24
                editor.MinValue = -1e9
                editor.MaxValue = 1e9
                editor.DecimalPlaces = 6
                values = _values(obj)
                editor.Value = _decimal_float(values[0]) if values else 0.0
                bindings.append(("number", editor, nickname))
            elif kind_name == "Param_Curve":
                multiple = nickname in CURVE_MULTIPLE
                editor = forms.Button()
                editor.Text = _curve_button_text(
                    nickname, len(_values(obj)), multiple
                )
                editor.ToolTip = (
                    "Select one or more curves from the Rhino document."
                )

                def make_curve_handler(
                    name, is_multiple, button
                ):
                    def handler(sender, event):
                        try:
                            selected = _pick_curves(
                                name, is_multiple
                            )
                            if selected is None:
                                return
                            curve_selections[name] = selected
                            button.Text = _curve_button_text(
                                name, len(selected), is_multiple
                            )
                        except Exception:
                            forms.MessageBox.Show(
                                "Curve selection failed:\n"
                                + traceback.format_exc()
                            )

                    return handler

                editor.Click += make_curve_handler(
                    nickname, multiple, editor
                )
                bindings.append(("curve", editor, nickname))
            else:
                editor = forms.Label()
                editor.Text = kind_name

            layout.AddRow(_make_label(nickname), editor)

        scroll.Content = layout
        page.Content = scroll
        tabs.Pages.Add(page)

    reports_page = forms.TabPage()
    reports_page.Text = "Reports"
    reports_area = forms.TextArea()
    reports_area.ReadOnly = True
    reports_area.Height = 140
    reports_area.Text = _reports_text(gh_doc)
    try:
        reports_area.Wrap = False
    except Exception:
        pass

    def refresh_reports_clicked(sender, event):
        try:
            reports_area.Text = _reports_text(_ensure_doc())
        except Exception:
            reports_area.Text = traceback.format_exc()

    refresh_button = _make_button(
        "Refresh reports", refresh_reports_clicked
    )
    reports_layout = forms.DynamicLayout()
    reports_layout.Padding = drawing.Padding(8)
    reports_layout.Spacing = drawing.Size(6, 6)
    reports_layout.AddRow(refresh_button)
    reports_layout.AddRow(reports_area)
    reports_page.Content = reports_layout
    tabs.Pages.Add(reports_page)

    status = forms.TextArea()
    status.ReadOnly = True
    status.Height = 56
    startup_errors = _error_report(gh_doc)
    status.Text = (
        "Loaded " + CANONICAL + "\n"
        "Press Apply and Solve before baking."
        + ("\n\nERRORS:\n" + startup_errors if startup_errors else "")
    )

    def refresh_reports():
        try:
            reports_area.Text = _reports_text(_ensure_doc())
        except Exception:
            reports_area.Text = traceback.format_exc()

    def apply_clicked(sender, event):
        try:
            gh_doc = _ensure_doc()
            _apply(bindings, gh_doc, curve_selections)
            refresh_reports()
            errors = _error_report(gh_doc)
            message = "Applied settings and solved the Grasshopper document."
            if errors:
                message += "\n\nERRORS:\n" + errors
            else:
                message += "\n\nNo component errors."
            status.Text = message
        except Exception:
            status.Text = "Apply failed:\n" + traceback.format_exc()

    apply_button = _make_button("Apply and Solve", apply_clicked)

    clear = forms.CheckBox()
    clear.Text = "Clear PF layers before baking"
    clear.Checked = False

    include_beds = forms.CheckBox()
    include_beds.Text = "Include bed outline in master bake"
    include_beds.Checked = False

    def make_bake_handler(layer_keys):
        def handler(sender, event):
            try:
                active_doc = Rhino.RhinoDoc.ActiveDoc
                if active_doc is None:
                    raise RuntimeError("No active Rhino document")
                gh_doc = _ensure_doc()
                count = _bake_layers(
                    gh_doc,
                    active_doc,
                    layer_keys,
                    bool(clear.Checked),
                    bool(include_beds.Checked),
                )
                message = (
                    "Baked "
                    + str(count)
                    + " objects to "
                    + ", ".join(layer_keys)
                    + "."
                )
                if "PF_HELPERS" in layer_keys:
                    message += (
                        "\nHelper geometry is reference only; it is not part "
                        "of the cut sequence."
                    )
                errors = _error_report(gh_doc)
                if errors:
                    message += "\n\nERRORS:\n" + errors
                status.Text = message
            except Exception:
                status.Text = "Bake failed:\n" + traceback.format_exc()

        return handler

    bake_layout = forms.DynamicLayout()
    bake_layout.Padding = drawing.Padding(6)
    bake_layout.Spacing = drawing.Size(6, 6)
    bake_layout.AddRow(clear)
    bake_layout.AddRow(include_beds)

    bake_specs = [
        ("Bake registration", ["PF_REGISTRATION"]),
        ("Bake mountain", ["PF_MOUNTAIN_SCORE"]),
        ("Bake valley", ["PF_VALLEY_SCORE"]),
        ("Bake part outline", ["PF_PART_OUTLINE"]),
        ("Bake master", ["PF_MASTER"]),
        ("Bake helpers", ["PF_HELPERS"]),
        (
            "Bake all",
            [
                "PF_REGISTRATION",
                "PF_MOUNTAIN_SCORE",
                "PF_VALLEY_SCORE",
                "PF_PART_OUTLINE",
                "PF_MASTER",
            ],
        ),
    ]
    paired_specs = bake_specs[:-1]
    button_table = forms.TableLayout()
    button_table.Spacing = drawing.Size(6, 6)
    for index in range(0, len(paired_specs), 2):
        left_label, left_keys = paired_specs[index]
        left = _make_button(
            left_label, make_bake_handler(left_keys)
        )
        right_spec = (
            paired_specs[index + 1]
            if index + 1 < len(paired_specs)
            else None
        )
        if right_spec is None:
            cell = forms.TableCell(left)
            cell.ScaleWidth = True
            button_table.Rows.Add(forms.TableRow(cell))
        else:
            right_label, right_keys = right_spec
            right = _make_button(
                right_label, make_bake_handler(right_keys)
            )
            left_cell = forms.TableCell(left)
            right_cell = forms.TableCell(right)
            left_cell.ScaleWidth = True
            right_cell.ScaleWidth = True
            button_table.Rows.Add(
                forms.TableRow(left_cell, right_cell)
            )
    bake_layout.AddRow(button_table)
    all_label, all_keys = bake_specs[-1]
    bake_layout.AddRow(_make_button(all_label, make_bake_handler(all_keys)))

    bake_group = forms.GroupBox()
    bake_group.Text = "Bake to Rhino layers"
    bake_group.Content = bake_layout

    bottom = forms.DynamicLayout()
    bottom.Spacing = drawing.Size(8, 8)
    bottom.AddRow(apply_button)
    bottom.AddRow(bake_group)
    bottom.AddRow(_make_label("Status"))
    bottom.AddRow(status)

    brand = forms.ImageView()
    try:
        brand.Image = drawing.Bitmap(BRAND_MARK)
        brand.Width = 56
        brand.Height = 56
    except Exception:
        pass
    title_layout = forms.DynamicLayout()
    title_layout.Spacing = drawing.Size(4, 2)
    title_layout.AddRow(_make_label("Programmed Folds"))
    title_layout.AddRow(
        _make_label("by Haochen Zeng", drawing.Colors.Gray)
    )
    header = forms.DynamicLayout()
    header.Spacing = drawing.Size(10, 4)
    header.AddRow(brand, title_layout)

    path_label = _make_label(CANONICAL, drawing.Colors.Gray)
    root = forms.DynamicLayout()
    root.Spacing = drawing.Size(8, 8)
    root.AddRow(header)
    root.AddRow(path_label)
    root.AddRow(tabs)
    root.AddRow(bottom)
    form.Content = root

    bake_group.MinimumSize = drawing.Size(0, 220)
    bottom.MinimumSize = drawing.Size(0, 350)
    form.MinimumSize = drawing.Size(760, COMPACT_HEIGHT)

    resizing = [False]

    def resize_tabs(sender=None, event=None):
        if resizing[0]:
            return
        resizing[0] = True
        try:
            client_height = form.ClientSize.Height
            fixed_height = (
                header.Height
                + path_label.Height
                + bottom.Height
                + root.Spacing.Height * 3
                + form.Padding.Top
                + form.Padding.Bottom
            )
            tabs.Height = max(160, client_height - fixed_height)
            reports_area.Height = max(120, tabs.Height - 60)
        except Exception:
            pass
        finally:
            resizing[0] = False

    form.Shown += resize_tabs
    form.SizeChanged += resize_tabs
    return form


def _closed(sender, event):
    global _FORM
    _FORM = None
    try:
        System.AppDomain.CurrentDomain.SetData("ProgrammedFoldsForm", None)
    except Exception:
        pass


def show():
    global _FORM
    domain = System.AppDomain.CurrentDomain
    try:
        existing = domain.GetData("ProgrammedFoldsForm")
    except Exception:
        existing = None
    if existing is not None:
        try:
            if not existing.IsDisposed and existing.Visible:
                existing.BringToFront()
                existing.Focus()
                _FORM = existing
                return existing
        except Exception:
            pass
        try:
            existing.Close()
        except Exception:
            pass
        domain.SetData("ProgrammedFoldsForm", None)
    _FORM = build_form()
    domain.SetData("ProgrammedFoldsForm", _FORM)
    _FORM.Closed += _closed
    _FORM.Show()
    return _FORM


if __name__ == "__main__":
    show()
