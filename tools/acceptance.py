from __future__ import annotations

from pathlib import Path

from tools.material_acceptance import run_material_acceptance
from tools.nesting_acceptance import run_nesting_acceptance
from tools.paths import CANONICAL
from tools.preparation_acceptance import run_preparation_acceptance


def run_acceptance(
    path: Path | str = CANONICAL,
    model_units_per_mm: float = 0.1,
) -> dict:
    definition = Path(path)
    return {
        "preparation": run_preparation_acceptance(
            definition, model_units_per_mm
        ),
        "materials": run_material_acceptance(
            definition, model_units_per_mm
        ),
        "nesting": run_nesting_acceptance(
            definition, model_units_per_mm
        ),
    }


def main(path: Path | str = CANONICAL) -> dict:
    return run_acceptance(path)


if __name__ == "__main__":
    import json

    print(json.dumps(main(), indent=2))
