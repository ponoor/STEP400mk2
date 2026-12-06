"""Put the 3D models of one board into its KiCad project (plan M10).

usage: python3 install_models.py BOARD --project DIR --models DIR [--kicad-shared DIR] [--apply]

  --project  the board's KiCad project folder, e.g. ../STEP400_git/hardware/step400_r1
  --models   folder with the custom STEP files made by build_all.py

For each footprint of <project>/<board>.pretty, following boards.py:
  custom   -> copies the STEP into <project>/<board>.3dshapes/ and references it as
              ${KIPRJMOD}/<board>.3dshapes/<file>.step (offset / rotate 0)
  kicad    -> references the KiCad 10 standard model (the path in the standard footprint's
              own (model ...)), with the rotate / offset from fit_kicad.py
  None     -> removes any (model ...)
Existing (model ...) blocks are replaced. Also writes <board>.3dshapes/README.md.
Without --apply it only prints what would change. Run check_pins.py before.
"""
import argparse
import re
import shutil
from pathlib import Path

import kicad_std
from boards import BOARDS

README = """# {board}.3dshapes

3D models (STEP) of the parts of this board that have no model in the KiCad library.
They are referenced from `{board}.pretty` as `${{KIPRJMOD}}/{board}.3dshapes/<file>.step`.
The other parts use the KiCad 10 standard 3D models (`${{KICAD10_3DMODEL_DIR}}`).

- Made from the manufacturers' datasheets by scripts: https://github.com/ponoor/STEP400mk2/tree/main/tools/3d-models
  (each script lists the source of every dimension). Do not edit these files by hand.
- License: **CC-BY-SA 4.0** with the same exception as the KiCad libraries: designs that use
  these models, and files generated from those designs, are not bound by the license
  (https://www.kicad.org/libraries/license/). The rest of this repository is under its own license.

| File | Part |
|---|---|
{rows}
"""


def model_block(ref, offset=(0, 0, 0), rotate=(0, 0, 0)):
    f = lambda v: " ".join(f"{x:g}" for x in v)
    return (f'\t(model "{ref}"\n\t\t(offset\n\t\t\t(xyz {f(offset)})\n\t\t)\n'
            f'\t\t(scale\n\t\t\t(xyz 1 1 1)\n\t\t)\n\t\t(rotate\n\t\t\t(xyz {f(rotate)})\n\t\t)\n\t)\n')


def strip_models(text):
    """Remove all top-level (model ...) blocks (balanced parentheses)."""
    out, i = [], 0
    while True:
        j = text.find("\t(model ", i)
        if j < 0:
            out.append(text[i:])
            return "".join(out)
        out.append(text[i:j])
        depth, k = 0, j + 1
        while True:
            c = text[k]
            depth += c == "("
            depth -= c == ")"
            k += 1
            if depth == 0:
                break
        if text[k:k + 1] == "\n":
            k += 1
        i = k


def with_model(text, block):
    text = strip_models(text).rstrip()
    assert text.endswith(")"), "unexpected end of footprint file"
    return text[:-1] + (block if block else "") + ")\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("--models", type=Path, required=True)
    ap.add_argument("--kicad-shared", type=Path, default=kicad_std.KICAD_SHARED)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    table = BOARDS[a.board][0]
    pretty = a.project / f"{a.board}.pretty"
    shapes = a.project / f"{a.board}.3dshapes"
    changes, copies, rows = [], {}, []
    for fpfile in sorted(pretty.glob("*.kicad_mod")):
        fp = fpfile.stem
        if fp not in table:
            raise SystemExit(f"{fp}: no entry in boards.py")
        entry = table[fp]
        if entry[0] == "custom":
            src = a.models / entry[1]
            if not src.exists():
                raise SystemExit(f"{src} missing (run build_all.py)")
            copies[entry[1]] = src
            block = model_block(f"${{KIPRJMOD}}/{a.board}.3dshapes/{entry[1]}")
        elif entry[0] == "kicad":
            _, std, _map, rz, (dx, dy) = entry
            ref, _, _ = kicad_std.model_ref(kicad_std.fp_path(a.kicad_shared / "footprints", std))
            block = model_block(ref, (dx, dy, 0), (0, 0, rz))
        else:
            block = ""
        old = fpfile.read_text()
        new = with_model(old, block)
        if new != old:
            changes.append((fpfile, new))
            ref = re.search(r'\(model "([^"]+)"', block)
            print(f"{'write' if a.apply else 'would write'} {fp:22s} -> {ref.group(1) if ref else '(no model)'}")
    for name in sorted(copies):
        rows.append(f"| `{name}` | {name[:-5].replace('_', ' ', 1)} |")
    readme = README.format(board=a.board, rows="\n".join(rows))
    print(f"{'copy' if a.apply else 'would copy'} {len(copies)} STEP files to {shapes}")
    if a.apply:
        shapes.mkdir(exist_ok=True)
        for name, src in copies.items():
            shutil.copyfile(src, shapes / name)
        (shapes / "README.md").write_text(readme)
        for f, text in changes:
            f.write_text(text)
    print(f"{len(changes)} footprint files {'changed' if a.apply else 'to change'}")


if __name__ == "__main__":
    main()
