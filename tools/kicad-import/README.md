# kicad-import

Scripts for checking KiCad imports of the EAGLE designs (STEP400 r1, STEP800 r1) against the original files, and for turning an imported board into a footprint library. Python 3 standard library only; no KiCad installation needed.

| Script | Use |
|---|---|
| `precheck_eagle.py DESIGN.brd DESIGN.sch` | Before importing: lists what the importer will change or drop (inner-layer mapping, renamed parts and nets, supply symbols on differently named nets, colliding package names, keepouts, bottom-side parts, 3D references). |
| `compare_pcb.py DESIGN.brd IMPORTED.kicad_pcb` | After importing: parts, pad-to-net connectivity, copper per layer, vias, zones, and board outline. Exit code 1 if parts or connectivity differ. |
| `compare_sch.py DESIGN.sch SHEET1.kicad_sch [SHEET2 ...]` | After importing: rebuilds KiCad's schematic connectivity and compares every EAGLE net. Also lists wire/pin overlaps that EAGLE did not connect but KiCad may. Exit code 1 if nets differ. |
| `export_footprints.py DESIGN.brd IMPORTED.kicad_pcb OUT/NAME.pretty` | Writes one normalized `.kicad_mod` per footprint and checks every pad against the EAGLE package. Exit code 1 on a pad mismatch. |
| `rename_project.py PROJECT_DIR NEW_NAME [--apply]` | Renames the imported project (folder, files, project/sheet/library names inside) from the EAGLE file name, e.g. `STEP800_r1_0_0` -> `step800_r1`. |
| `restore_refs.py PROJECT_DIR DESIGN.sch [--apply]` | Gives parts renamed by the importer (`RESET0`, `UNK3.3V0`) their EAGLE names back in the schematic and board, so the silkscreen matches the real board. Re-annotating the whole schematic may renumber them. |
| `fix_sch.py PROJECT_DIR RECIPE.json [--apply]` | Applies the drawing fixes for the spots `compare_sch.py` reports (reroute a wire, split a wire at a pin, swap a supply symbol) from a recipe in `recipes/`. |
| `wrap_erc.py SRC_DIR PROJECT_NAME DST_DIR` | Copies the imported project and adds a root sheet, so that `kicad-cli sch erc` checks all sheets in one run (the importer makes every EAGLE sheet a top-level sheet, and `kicad-cli` checks only the file it is given). |
| `sx.py`, `eagle.py` | Shared readers for KiCad S-expressions and EAGLE XML. |

Checked against STEP400 r1 (`ponoor/STEP400`, `hardware/step400_r1/`, December 2026): all checks pass, and the exported library matches the committed `step400_r1.pretty` except for text placement of footprints without `>NAME`/`>VALUE`.

## Known limits

- `compare_sch.py` handles flat sheets only (KiCad's EAGLE importer makes one top-level sheet per EAGLE sheet). No hierarchical pins, buses, or invisible power pins.
- KiCad file versions are written as KiCad 10 (`20260206`). Change `VERSION` in `export_footprints.py` for another version.
- `precheck_eagle.py`, `compare_*.py` and `export_footprints.py` only read files. `rename_project.py`, `restore_refs.py` and `fix_sch.py` edit the project as text (everything else stays byte for byte the same), print what they would do unless `--apply` is given, and refuse while KiCad has the project open.
- `recipes/step800_r1.json`: the drawing fixes for STEP800 r1 (December 2026). After it, `compare_sch.py` reports no differences.
- `recipes/step800_r1_footprints.json`: after `export_footprints.py`, points the Footprint field of the parts whose footprint name was split (`LED-0603_SparkFun-LED`, `TSSOP16_SparkFun-IC-Logic`) to the split name. Recipes are applied once, in this order.
