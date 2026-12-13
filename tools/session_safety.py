from __future__ import annotations

from pathlib import Path

ALLOWED_GRASSHOPPER_SESSIONS = {
    "Programmed Folds.gh",
}


def validate_session_paths(rhino_path: str, grasshopper_path: str) -> None:
    if str(rhino_path or "").strip():
        raise RuntimeError(
            "Refusing to run against a named source Rhino document. "
            "Use a new, unsaved Rhino document for building or verification."
        )
    canvas_name = Path(str(grasshopper_path or "")).name
    if canvas_name and canvas_name not in ALLOWED_GRASSHOPPER_SESSIONS:
        raise RuntimeError(
            "Refusing to replace an unrelated source Grasshopper definition. "
            "Open a blank Grasshopper document, or Programmed Folds.gh."
        )
