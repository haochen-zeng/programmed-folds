<p align="center">
  <img src="assets/branding/PF-title.svg" alt="Programmed Folds" width="260">
</p>

# Programmed Folds

**by Haochen Zeng**

Programmed Folds is a Rhino 9 / Grasshopper 1 system for turning modular origami patterns into validated, nested and two-sided fabrication geometry for sheet materials.

## Quick start

1. Open `definitions/Programmed Folds.gh` in Rhino 9 with Grasshopper 1.
2. Use a **centimetre** Rhino document.
3. Type **`PFUI`** in Rhino to open the settings and bake dialog.

## Requirements

- Rhino 9
- Grasshopper 1
- Python 3.11+ for the pure test suite

## Repository

```text
definitions/    Canonical Programmed Folds.gh
assets/         Branding and pattern SVGs
tools/          Geometry, Rhino adapters, builder and UI
scripts/        Build, verification and alias setup
tests/          Pure Python tests
examples/       Example Rhino document
```

## Tests

```powershell
python -m unittest discover -s tests -q
```
