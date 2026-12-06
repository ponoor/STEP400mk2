#!/usr/bin/env python3
"""Rename a KiCad project made by the EAGLE importer (folder, files, and the names inside).

usage: rename_project.py PROJECT_DIR NEW_NAME [--apply]

The importer names everything after the EAGLE file (STEP800_r1_0_0). This renames
  - the folder:            PROJECT_DIR -> <parent>/NEW_NAME
  - files named OLD*:      OLD.kicad_pcb -> NEW_NAME.kicad_pcb, OLD_2.kicad_sch, OLD-eagle-import.kicad_sym ...
  - every "OLD" inside the project files (.kicad_pro/.kicad_sch/.kicad_pcb/.kicad_prl/.kicad_sym,
    sym-lib-table, fp-lib-table): project name, sheet file names and sheet names, the symbol
    library nickname (OLD-eagle-import:...), and the footprint library nickname (OLD:...).
OLD is the stem of the single .kicad_pro in PROJECT_DIR. KiCad's .history folder is moved as is.
Without --apply it only prints what it would do. Refuses while KiCad has the project open.
"""
import sys
from pathlib import Path

TEXT = {'.kicad_pro', '.kicad_sch', '.kicad_pcb', '.kicad_prl', '.kicad_sym', '.kicad_dru'}
TABLES = {'sym-lib-table', 'fp-lib-table'}


def main(argv):
    apply = '--apply' in argv
    args = [a for a in argv if a != '--apply']
    if len(args) != 2:
        print(__doc__)
        return 2
    src, new = Path(args[0]).resolve(), args[1]
    pros = list(src.glob('*.kicad_pro'))
    if len(pros) != 1:
        print('need exactly one .kicad_pro in', src)
        return 2
    old = pros[0].stem
    if list(src.glob('~*.lck')) or list(src.glob('*.lck')):
        print('KiCad has the project open (lock file). Close it first.')
        return 1
    dst = src.parent / new
    if dst.exists():
        print('already exists:', dst)
        return 1
    plan = []
    for f in sorted(src.iterdir()):
        if f.is_dir():
            continue
        nn = f.name.replace(old, new, 1) if f.name.startswith(old) else f.name
        n = 0
        if f.suffix in TEXT or f.name in TABLES:
            n = f.read_text(encoding='utf-8').count(old)
        plan.append((f.name, nn, n))
    print(f'{src.name} -> {new}   ("{old}" -> "{new}")')
    for a, b, n in plan:
        print(f'  {a:45s} -> {b:40s} {n:5d} replacements')
    if not apply:
        print('(dry run; add --apply)')
        return 0
    src.rename(dst)
    for a, b, n in plan:
        p = dst / a
        if n:
            p.write_text(p.read_text(encoding='utf-8').replace(old, new), encoding='utf-8')
        if a != b:
            p.rename(dst / b)
    left = [f.name for f in dst.iterdir() if f.is_file() and (f.suffix in TEXT or f.name in TABLES)
            and old in f.read_text(encoding='utf-8')]
    print('done.', 'still containing the old name: ' + ', '.join(left) if left else 'old name gone from all project files.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
