# Tools

PC-side test tools and helper scripts (test runners, BOM generation, netlist checks, etc.).

| Folder | Contents |
|---|---|
| [`kicad-import/`](kicad-import/) | Checks for the EAGLE-to-KiCad imports of STEP400 r1 / STEP800 r1, and footprint library export |
| [`r1-bench/`](r1-bench/) | STEP400 r1 bench measurements: USB unplug conditions and waveforms, phase current at standstill and while turning |
| [`kicad/`](kicad/) | `build_step_series.py` builds the shared symbol library `hardware/lib/step_series.kicad_sym` from KiCad's official symbols and the r1 import, adding the LCSC / MPN fields |
| [`power/`](power/) | Power-supply calculations: `regen_calc.py` estimates the VS rise from regeneration during deceleration (Phase 3) |
