"""Run canonical acceptance inside Rhino 9.

Run in the Rhino 9 ScriptEditor with Python 3.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.acceptance import main
from tools.paths import CANONICAL


if __name__ == "__main__":
    result = main(CANONICAL)
    print(json.dumps(result, indent=2))
