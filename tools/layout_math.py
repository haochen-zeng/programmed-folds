from __future__ import annotations


def compute_grid_layout(
    pattern_width: float,
    pattern_height: float,
    columns: int,
    rows: int,
    spacing_x: float,
    spacing_y: float,
    sheet_width: float,
    sheet_height: float,
    margin_x: float,
    margin_y: float,
    centre: bool,
    manual_x: float = 0.0,
    manual_y: float = 0.0,
) -> dict:
    if columns < 1 or rows < 1:
        raise ValueError("columns and rows must be at least 1")
    if pattern_width <= 0 or pattern_height <= 0:
        raise ValueError("pattern dimensions must be positive")
    if spacing_x < 0 or spacing_y < 0:
        raise ValueError("spacing cannot be negative")
    if sheet_width <= 0 or sheet_height <= 0:
        raise ValueError("sheet dimensions must be positive")
    if margin_x < 0 or margin_y < 0:
        raise ValueError("margins cannot be negative")

    pitch_x = pattern_width + spacing_x
    pitch_y = pattern_height + spacing_y
    grid_width = (columns - 1) * pitch_x + pattern_width
    grid_height = (rows - 1) * pitch_y + pattern_height

    available_x = sheet_width - 2.0 * margin_x
    available_y = sheet_height - 2.0 * margin_y
    free_x = available_x - grid_width
    free_y = available_y - grid_height
    centred_x = free_x * 0.5 if centre else 0.0
    centred_y = free_y * 0.5 if centre else 0.0

    offset_x = margin_x + centred_x + manual_x
    offset_y = margin_y + centred_y + manual_y
    grid_bounds = [
        offset_x,
        offset_y,
        offset_x + grid_width,
        offset_y + grid_height,
    ]
    within_sheet = (
        grid_bounds[0] >= -1e-9
        and grid_bounds[1] >= -1e-9
        and grid_bounds[2] <= sheet_width + 1e-9
        and grid_bounds[3] <= sheet_height + 1e-9
    )
    margins_respected = (
        grid_bounds[0] >= margin_x - 1e-9
        and grid_bounds[1] >= margin_y - 1e-9
        and grid_bounds[2] <= sheet_width - margin_x + 1e-9
        and grid_bounds[3] <= sheet_height - margin_y + 1e-9
    )
    return {
        "columns": columns,
        "rows": rows,
        "pattern_width": pattern_width,
        "pattern_height": pattern_height,
        "spacing_x": spacing_x,
        "spacing_y": spacing_y,
        "pitch_x": pitch_x,
        "pitch_y": pitch_y,
        "grid_width": grid_width,
        "grid_height": grid_height,
        "offset_x": offset_x,
        "offset_y": offset_y,
        "grid_bounds": grid_bounds,
        "sheet_width": sheet_width,
        "sheet_height": sheet_height,
        "sheet_bounds": [0.0, 0.0, sheet_width, sheet_height],
        "within_sheet": within_sheet,
        "margins_respected": margins_respected,
    }
