"""Install the PFUI Rhino command alias.

Run in the Rhino 9 ScriptEditor with Python 3.
"""

from __future__ import annotations

from pathlib import Path

from Rhino.ApplicationSettings import CommandAliasList


def main() -> str:
    ui = Path(__file__).resolve().parent.parent / "tools" / "rhino_ui.py"
    macro = '_-RunPythonScript "{}"'.format(ui)
    if CommandAliasList.IsAlias("PFUI"):
        CommandAliasList.Delete("PFUI")
    CommandAliasList.Add("PFUI", macro)
    print("PFUI -> " + macro)
    return macro


if __name__ == "__main__":
    main()
