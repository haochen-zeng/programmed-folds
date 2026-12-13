"""Install the Programmed Folds Rhino command and toolbar.

Run this from a shell while Rhino is closed:

    python scripts/install_rhino_ui.py

The installer:
  * points the PFUI command alias at tools/rhino_ui.py;
  * adds a Programmed Folds toolbar with a PF button;
  * embeds assets/branding/PF.svg and PF-light.svg as the dark/light icons.

It updates Rhino's default.rui and settings-Scheme__Default.xml in place,
with timestamped backups. Restart Rhino afterwards.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RHINO_VERSION = "9.0"
NAMESPACE = uuid.UUID("0f5e4a47-6f66-5a4f-9a6c-4cb1f3b2a7d1")

ICON_GUID = str(uuid.uuid5(NAMESPACE, "programmed-folds/icon"))
MACRO_GUID = str(uuid.uuid5(NAMESPACE, "programmed-folds/macro"))
TOOLBAR_GUID = str(uuid.uuid5(NAMESPACE, "programmed-folds/toolbar"))
TOOLBAR_GROUP_GUID = str(uuid.uuid5(NAMESPACE, "programmed-folds/toolbar-group"))
TOOLBAR_GROUP_ITEM_GUID = str(
    uuid.uuid5(NAMESPACE, "programmed-folds/toolbar-group-item")
)
TOOLBAR_ITEM_GUID = str(uuid.uuid5(NAMESPACE, "programmed-folds/toolbar-item"))
DOCK_GUID = str(uuid.uuid5(NAMESPACE, "programmed-folds/dock"))


class InstallError(RuntimeError):
    pass


def rhino_ui_dir(version: str) -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise InstallError("APPDATA is not set; run this on Windows.")
    return Path(appdata) / "McNeel" / "Rhinoceros" / version / "UI"


def settings_dir(version: str) -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise InstallError("APPDATA is not set; run this on Windows.")
    return Path(appdata) / "McNeel" / "Rhinoceros" / version / "settings"


def rhino_is_running() -> bool:
    try:
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Rhino.exe"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    return "rhino.exe" in result.stdout.lower()


def _indent_block(text: str, spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line else line for line in text.splitlines())


def icon_block(light_svg: str, dark_svg: str) -> str:
    return f"""    <icon guid="{ICON_GUID}">
      <light>
        <svg width="48" height="48" version="1.1" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 48 48" filename="PF-light.svg" fill-dark="#FFF" stroke-dark="none">
{_indent_block(light_svg.strip(), 10)}
        </svg>
      </light>
      <dark>
        <svg width="48" height="48" version="1.1" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 48 48" filename="PF.svg" fill-dark="#FFF" stroke-dark="none">
{_indent_block(dark_svg.strip(), 10)}
        </svg>
      </dark>
    </icon>
"""


def macro_block() -> str:
    return f"""    <macro_item guid="{MACRO_GUID}" bitmap_id="{ICON_GUID}">
      <button_text>
        <locale_1033>Programmed Folds</locale_1033>
      </button_text>
      <menu_text>
        <locale_1033>Programmed Folds</locale_1033>
      </menu_text>
      <script>PFUI</script>
    </macro_item>
"""


def toolbar_blocks() -> str:
    return f"""    <tool_bar guid="{TOOLBAR_GUID}" bitmap_id="{ICON_GUID}">
      <text>
        <locale_1033>Programmed Folds</locale_1033>
      </text>
      <tool_bar_item guid="{TOOLBAR_ITEM_GUID}" button_display_mode="control_only" display_style_from_parent="False">
        <text>
          <locale_1033>Programmed Folds</locale_1033>
        </text>
        <left_macro_id>{MACRO_GUID}</left_macro_id>
      </tool_bar_item>
    </tool_bar>
"""


def toolbar_group_block() -> str:
    return f"""    <tool_bar_group guid="{TOOLBAR_GROUP_GUID}" dock_bar_guid64="{DOCK_GUID}" active_tool_bar_group="{TOOLBAR_GUID}" single_file="False" hide_single_tab="False" point_floating="180,120">
      <text>
        <locale_1033>Programmed Folds</locale_1033>
      </text>
      <tool_bar_group_item guid="{TOOLBAR_GROUP_ITEM_GUID}" major_version="1" minor_version="1">
        <text>
          <locale_1033>Programmed Folds</locale_1033>
        </text>
        <tool_bar_id>{TOOLBAR_GUID}</tool_bar_id>
      </tool_bar_group_item>
    </tool_bar_group>
"""


def _insert_before(text: str, closing: str, block: str) -> str:
    index = text.rfind(closing)
    if index < 0:
        raise InstallError(f"Could not find {closing} in default.rui")
    return text[:index] + block + text[index:]


def patch_rui_text(
    text: str, light_svg: str, dark_svg: str
) -> tuple[str, bool]:
    """Add the toolbar, macro, and icons once. Returns (text, changed)."""
    if "<script>PFUI</script>" in text and "Programmed Folds" in text:
        return text, False
    patched = _insert_before(text, "</icons>", icon_block(light_svg, dark_svg))
    patched = _insert_before(patched, "</macros>", macro_block())
    patched = _insert_before(patched, "</tool_bars>", toolbar_blocks())
    patched = _insert_before(
        patched, "</tool_bar_groups>", toolbar_group_block()
    )
    try:
        ET.fromstring(patched)
    except ET.ParseError as exc:
        raise InstallError(f"Generated toolbar XML is invalid: {exc}") from exc
    return patched, True


def patch_alias_text(text: str, macro: str) -> str:
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise InstallError(f"Could not parse Rhino settings: {exc}") from exc
    settings = root.find("settings")
    if settings is None:
        raise InstallError("Rhino settings file has no <settings> element")
    options = settings.find("./child[@key='Options']")
    if options is None:
        options = ET.SubElement(settings, "child", {"key": "Options"})
    alias_list = options.find("./child[@key='AliasList']")
    if alias_list is None:
        alias_list = ET.SubElement(
            options, "child", {"key": "AliasList"}
        )
    alias_dict = alias_list.find("./entry[@key='AliasDictionary']")
    if alias_dict is None:
        alias_dict = ET.SubElement(
            alias_list, "entry", {"key": "AliasDictionary"}
        )
    dictionary = alias_dict.find("./dictionary")
    if dictionary is None:
        dictionary = ET.SubElement(alias_dict, "dictionary")
    entry = dictionary.find("./value[@key='PFUI']")
    if entry is None:
        entry = ET.SubElement(dictionary, "value", {"key": "PFUI"})
    entry.text = macro
    ET.indent(root, space="  ")
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        + ET.tostring(root, encoding="unicode")
        + "\n"
    )


def _backup(path: Path, stamp: str) -> Path:
    backup = path.with_name(f"{path.name}.{stamp}.bak")
    shutil.copy2(path, backup)
    return backup


def _find_settings_file(folder: Path) -> Path:
    preferred = folder / "settings-Scheme__Default.xml"
    if preferred.exists():
        return preferred
    matches = sorted(folder.glob("settings-Scheme__*.xml"))
    if matches:
        return matches[0]
    return preferred


def install(
    version: str = DEFAULT_RHINO_VERSION,
    dry_run: bool = False,
    force: bool = False,
) -> dict:
    if not dry_run and not force and rhino_is_running():
        raise InstallError(
            "Rhino is running. Close Rhino before installing so the UI "
            "files are not overwritten on exit. Use --force to override."
        )

    ui_folder = rhino_ui_dir(version)
    rui_path = ui_folder / "default.rui"
    if not rui_path.exists():
        raise InstallError(
            f"Rhino {version} default.rui not found at {rui_path}. "
            "Start Rhino once, close it, and run the installer again."
        )
    settings_path = _find_settings_file(settings_dir(version))
    if not settings_path.exists():
        raise InstallError(
            f"Rhino {version} settings file not found at {settings_path}. "
            "Start Rhino once, close it, and run the installer again."
        )

    ui_script = ROOT / "tools" / "rhino_ui.py"
    if not ui_script.exists():
        raise InstallError(f"UI script not found: {ui_script}")
    light_svg = (ROOT / "assets" / "branding" / "PF-light.svg").read_text(
        encoding="utf-8"
    )
    dark_svg = (ROOT / "assets" / "branding" / "PF.svg").read_text(
        encoding="utf-8"
    )

    rui_text = rui_path.read_text(encoding="utf-8-sig")
    new_rui, toolbar_changed = patch_rui_text(
        rui_text, light_svg, dark_svg
    )

    alias_macro = f'_-RunPythonScript "{ui_script}"'
    settings_text = settings_path.read_text(encoding="utf-8-sig")
    new_settings = patch_alias_text(settings_text, alias_macro)

    result = {
        "rui_path": str(rui_path),
        "settings_path": str(settings_path),
        "alias": alias_macro,
        "toolbar_changed": toolbar_changed,
        "dry_run": dry_run,
    }
    if dry_run:
        return result

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    rui_backup = _backup(rui_path, stamp)
    settings_backup = _backup(settings_path, stamp)
    if toolbar_changed:
        rui_path.write_text(new_rui, encoding="utf-8", newline="")
    settings_path.write_text(new_settings, encoding="utf-8", newline="")
    result["rui_backup"] = str(rui_backup)
    result["settings_backup"] = str(settings_backup)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install the PFUI alias and Programmed Folds toolbar."
    )
    parser.add_argument(
        "--rhino-version",
        default=DEFAULT_RHINO_VERSION,
        help="Rhino settings version folder, default 9.0",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report paths without writing files",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Install even if Rhino appears to be running",
    )
    args = parser.parse_args(argv)
    try:
        result = install(
            version=args.rhino_version,
            dry_run=args.dry_run,
            force=args.force,
        )
    except InstallError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("Programmed Folds Rhino UI installed.")
    print(f"  Toolbar file: {result['rui_path']}")
    print(f"  Settings:     {result['settings_path']}")
    print(f"  PFUI alias:   {result['alias']}")
    if result["toolbar_changed"]:
        print("  Toolbar:      added Programmed Folds button and light/dark icons")
    else:
        print("  Toolbar:      already present; left unchanged")
    if result["dry_run"]:
        print("  Dry run:      no files written")
    else:
        print("  Backups:      " + result["rui_backup"])
        print("                " + result["settings_backup"])
    print("Restart Rhino, then click the PF button or type PFUI.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
