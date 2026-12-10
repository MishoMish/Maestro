# Ready-made build plates

Each `.3mf` file is one full print job. The parts are already turned the right way up, spaced out and centred on a 220 × 220 mm bed.
Open it in your slicer (Creality Print: *File → Open*, OrcaSlicer: drag it in). You don't need to move or rotate anything.

| # | File | Contents |
|---|---|---|
| 0 | `0_TESTS_black.3mf` | test key plate, test key, LCD test frame. **Print this first.** |
| 1 | `1_ARDUINO_CASE_black.3mf` | ♻ **Arduino case**: Uno tray + snap-on lid |
| 2 | `2_BREADBOARD_CASES_black.3mf` | **Breadboard cases**: ♻ half-breadboard tray (clips onto the Uno tray) + full-breadboard key-bed tray (sets the key height for Маестро) |
| 3 | `3_MAESTRO_BOX_black.3mf` | box (longest print) |
| 4 | `4_MAESTRO_PLATES_black.3mf` | deck plate + control panel (face down), knob, pot holder |
| 5 | `5_MAESTRO_KEYS_white.3mf` | key comb, **white** filament |

♻ = reusable in later projects. The same split is in `stl/`: `1_arduino_case/`, `2_breadboard_case/`, `3_maestro/`.

Order: **0 → check the fit → 1 → 2 → 4 → 3 → 5**. The cases are quick, so you can put the electronics in while the box prints.
If the test print shows the button height needs changing, edit `btn_h` and re-export only `maestro_keybed_tray`.

## Print settings
Pick the built-in printer **Creality Ender-3 V3 SE 0.4 nozzle** and the **Generic PETG** or **Generic PLA** filament. Then set these in the process tab:

| Plate | Layer | Walls | Top / bottom | Infill | Adhesion | Extra |
|---|---|---|---|---|---|---|
| 0, 4 | 0.20 | 3 | 4 / 3 | 25 % | skirt | first layer 20 mm/s, elephant foot 0.15 |
| 1, 2 | 0.20 | 3 | 4 / 3 | 20 % | skirt | elephant foot 0.15 |
| 3 | 0.20 | 3 | 4 / 3 | 15 % | skirt | outer wall 50 mm/s |
| 5 | 0.20 | **2** | **5** / 3 | 15 % | **brim 3 mm** | outer wall 40 mm/s |

PETG: 235 °C nozzle, 75 °C bed. PLA: 210 °C / 60 °C. Supports off for everything.
