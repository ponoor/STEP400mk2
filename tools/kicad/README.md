# kicad

## build_step_series.py

Builds `hardware/lib/step_series.kicad_sym`. The part list is the `PARTS` table in the script.

```sh
cd ~/Library/CloudStorage/Dropbox/data/StepperProject/STEP400/STEP400mk2
python3 tools/kicad/build_step_series.py --kicad-symbols /Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols --r1-sym ../STEP400_git/hardware/step400_r1/step400_r1-eagle-import.kicad_sym --out hardware/lib/step_series.kicad_sym
/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli sym upgrade --force hardware/lib/step_series.kicad_sym
```

`--kicad-symbols` is the folder with KiCad 10's official libraries (`*.kicad_symdir`). The macOS path above is the usual install location; a clone of https://gitlab.com/kicad/libraries/kicad-symbols also works. The second command lets KiCad rewrite the file in its own format and order.

## build_phase4_interlock.py

Builds the Phase 4 interlock test bench schematic in `hardware/phase4_interlock/` (W5500-EVB-Pico2, 2 x X-NUCLEO-IHM03A1, and the 74HC interlock logic of `docs/architecture/safety_interlock.md`, wired as in `docs/findings/phase4_test_plan.md` 1.1 to 1.4). The netlist is the `build()` function in the script: edit the script, not the schematic. Then it runs kicad-cli to upgrade the file, run ERC (`erc.rpt`) and export `phase4_interlock.pdf`.

```sh
cd ~/Library/CloudStorage/Dropbox/data/StepperProject/STEP400/STEP400mk2
python3 tools/kicad/build_phase4_interlock.py
```
