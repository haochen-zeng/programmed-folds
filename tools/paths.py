"""Repository paths for Programmed Folds.

Every script and test resolves paths relative to the repository root so the
project works outside the author's Downloads folder and on GitHub runners.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFINITIONS = ROOT / "definitions"
CANONICAL = DEFINITIONS / "Programmed Folds.gh"
ASSETS = ROOT / "assets"
PATTERNS = ASSETS / "patterns"
BRANDING = ASSETS / "branding"
EXAMPLES = ROOT / "examples"
DOCS = ROOT / "docs"
TESTS = ROOT / "tests"
SIMULATION_3DM = EXAMPLES / "fold simulation.3dm"
