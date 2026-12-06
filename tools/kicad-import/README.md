# kicad-import

Scripts for checking KiCad imports of the EAGLE designs (STEP400 r1, STEP800 r1) against the original files, and for turning an imported board into a footprint library. Python 3 standard library only; no KiCad installation needed.

| Script | Use |
|---|---|
| `precheck_eagle.py DESIGN.brd DESIGN.sch` | Before importing: lists what the importer will change or drop (inner-layer mapping, renamed parts and nets, supply symbols on differently named nets, colliding package names, keepouts, bottom-side parts, 3D references). |
| `compare_pcb.py DESIGN.brd IMPORTED.kicad_pcb` | After importing: parts, pad-to-net connectivity, copper per layer, vias, zones, and board outline. Exit code 1 if parts or connectivity differ. |
| `compare_sch.py DESIGN.sch SHEET1.kicad_sch [SHEET2 ...]` | After importing: rebuilds KiCad's schematic connectivity and compares every EAGLE net. Also lists wire/pin overlaps that EAGLE did not connect but KiCad may. Exit code 1 if nets differ. |
| `export_footprints.py DESIGN.brd IMPORTED.kicad_pcb OUT/NAME.pretty` | Writes one normalized `.kicad_mod` per footprint and checks every pad against the EAGLE package. Exit code 1 on a pad mismatch. |
| `sx.py`, `eagle.py` | Shared readers for KiCad S-expressions and EAGLE XML. |

Checked against STEP400 r1 (`ponoor/STEP400`, `hardware/step400_r1/`, December 2026): all checks pass, and the exported library matches the committed `step400_r1.pretty` except for text placement of footprints without `>NAME`/`>VALUE`.

## Known limits

- `compare_sch.py` handles flat sheets only (KiCad's EAGLE importer makes one top-level sheet per EAGLE sheet). No hierarchical pins, buses, or invisible power pins.
- KiCad file versions are written as KiCad 10 (`20260206`). Change `VERSION` in `export_footprints.py` for another version.
- The scripts read files; they never modify a KiCad project.
