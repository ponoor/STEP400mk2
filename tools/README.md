# Tools

PC-side test tools and helper scripts (test runners, BOM generation, netlist checks, etc.).

| Folder | Contents |
|---|---|
| [`kicad-import/`](kicad-import/) | Checks for the EAGLE-to-KiCad imports of STEP400 r1 / STEP800 r1, and footprint library export |
| [`r1-bench/`](r1-bench/) | STEP400 r1 bench measurements: USB unplug conditions and waveforms, phase current at standstill and while turning |
| [`power/`](power/) | Power-supply calculations: `regen_calc.py` estimates the VS rise from regeneration during deceleration (Phase 3) |
