#!/usr/bin/env python3
"""Give parts renamed by KiCad's EAGLE importer their EAGLE names back.

usage: restore_refs.py PROJECT_DIR DESIGN.sch [--apply]

The importer appends '0' to names that do not end with a digit and prefixes 'UNK' to names that
do not start with a letter (RESET -> RESET0, 3.3V -> UNK3.3V0). On boards whose silkscreen shows
the part names, the rendered board then differs from the real one.
This rewrites, in every .kicad_sch and the .kicad_pcb of the project:
  (property "Reference" "RESET0"   and   (reference "RESET0")
Footprints the importer made from EAGLE holes (UNK_HOLE_n) are not parts and stay as they are.
Refuses if an EAGLE name is already used by another reference.

Note: KiCad treats a reference without a trailing number as a valid, annotated reference, but
re-annotating the whole schematic may renumber these parts. Annotate only new parts.
Without --apply it only prints what it would do. Refuses while KiCad has the project open.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eagle  # noqa: E402

REF = re.compile(r'(\(property "Reference" "|\(reference ")([^"]+)(")')


def lib_span(t):
    """(start, end) of (lib_symbols ...): its "Reference" properties are prefixes, not parts."""
    i = t.find('(lib_symbols')
    if i < 0:
        return (0, 0)
    depth, j = 0, i
    while True:
        c = t[j]
        if c == '"':
            j += 1
            while t[j] != '"':
                j += 2 if t[j] == '\\' else 1
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return (i, j + 1)
        j += 1


def refs(t):
    a, b = lib_span(t)
    return [m for m in REF.finditer(t) if not a <= m.start() < b]


def main(argv):
    apply = '--apply' in argv
    args = [a for a in argv if a != '--apply']
    if len(args) != 2:
        print(__doc__)
        return 2
    proj, sch = Path(args[0]), args[1]
    if list(proj.glob('*.lck')):
        print('KiCad has the project open (lock file). Close it first.')
        return 1
    names = {p.get('name') for p in eagle.load(sch).iter('part')}
    files = sorted(proj.glob('*.kicad_sch')) + sorted(proj.glob('*.kicad_pcb'))
    texts = {f: f.read_text(encoding='utf-8') for f in files}
    used = {m.group(2) for t in texts.values() for m in refs(t)}
    ren = {}
    for r in sorted(used):
        if r in names or r.startswith('#'):
            continue
        e = eagle.kicad_ref_to_eagle(r, names)
        if e and e != r:
            ren[r] = e
    clash = [e for e in ren.values() if e in used]
    if clash:
        print('already used, not renaming:', clash)
        return 1
    print('rename:', ', '.join(f'{a} -> {b}' for a, b in ren.items()) or 'nothing')
    for f, t in texts.items():
        hits = [m for m in refs(t) if m.group(2) in ren]
        n = len(hits)
        print(f'  {f.name}: {n} occurrences')
        if apply and n:
            for m in reversed(hits):
                t = t[:m.start(2)] + ren[m.group(2)] + t[m.end(2):]
            f.write_text(t, encoding='utf-8')
    if not apply:
        print('(dry run; add --apply)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
