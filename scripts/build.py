"""Build definitions/Programmed Folds.gh inside Rhino 9.

Run in the Rhino 9 ScriptEditor with Python 3.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.grasshopper_builder import build_programmed_folds
from tools.paths import CANONICAL, PATTERNS
from tools.svg_pattern_library import build_library


def main() -> dict:
    result = build_programmed_folds(
        build_library(PATTERNS),
        CANONICAL,
        0.1,
    )
    print(
        json.dumps(
            {
                "path": result["path"],
                "objectCount": result["objectCount"],
                "groups": result["groupNames"],
                "solverErrors": result["solverErrors"],
            },
            indent=2,
        )
    )
    return result


if __name__ == "__main__":
    main()
