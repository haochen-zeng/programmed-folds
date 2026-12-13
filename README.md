<p align="center">
  <img src="assets/branding/PF-title.svg" alt="Programmed Folds" width="260">
</p>

# Programmed Folds

**by Haochen Zeng**

Programmed Folds is a Rhino 9 / Grasshopper 1 system for turning modular origami patterns into validated, nested and two-sided fabrication geometry for sheet materials.

## Quick start

1. Close Rhino, then install the `PFUI` alias and **Programmed Folds** toolbar once:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install_rhino_ui.ps1
   ```

   Git Bash / `sh`:

   ```sh
   sh scripts/install_rhino_ui.sh
   ```

2. Open `definitions/Programmed Folds.gh` in Rhino 9 with Grasshopper 1.
3. Use a **centimetre** Rhino document.
4. Click the **PF** toolbar button, or type **`PFUI`**, to open the settings and bake dialog.

The installer writes timestamped backups of Rhino's `default.rui` and settings XML. The toolbar uses `assets/branding/PF.svg` for dark mode and `assets/branding/PF-light.svg` for light mode.

## Requirements

- Rhino 9
- Grasshopper 1
- Python 3.11+ for the pure test suite

## Repository

```text
definitions/    Canonical Programmed Folds.gh
assets/         Branding and pattern SVGs
tools/          Geometry, Rhino adapters, builder and UI
scripts/        Build, verification and Rhino UI installer
tests/          Pure Python tests
examples/       Example Rhino document
```

## Tests

```powershell
python -m unittest discover -s tests -q
```
