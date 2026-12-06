#!/usr/bin/env python3
"""Check an EAGLE design for things that break or change when KiCad imports it.
Run before importing.

usage: precheck_eagle.py DESIGN.brd DESIGN.sch

Reports:
 - copper layers in use (inner layers need manual mapping in KiCad's import dialog:
   EAGLE Route2 -> In1.Cu, Route15 -> In2.Cu; the automatic mapping gives In14.Cu)
 - part names KiCad will rename (no digit -> '0' appended; not starting with a letter -> 'UNK')
 - net names starting with '!' (become '~{...}')
 - supply symbols placed on a net with a different name (EAGLE keeps the wire's name;
   KiCad's power symbol makes its own global net, so the pins get split off)
 - package names used by more than one library with different pad geometry
   (they collide when the footprints are exported to one KiCad library)
 - board-level items the importer drops (restrict/keepout layers, dimensions)
 - bottom-side parts, board holes, and the EAGLE 3D package references
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eagle  # noqa: E402


def pad_sig(p):
    return tuple(sorted((c.tag, c.get('name'), c.get('x'), c.get('y'), c.get('dx'), c.get('dy'),
                         c.get('drill'), c.get('diameter'), c.get('rot'), c.get('roundness'), c.get('shape'))
                        for c in p if c.tag in ('smd', 'pad', 'hole')))


def main(brd_path, sch_path):
    brd = eagle.load(brd_path)
    sch = eagle.load(sch_path)
    ln = eagle.layer_names(brd)
    E = eagle.elements(brd)
    PK = eagle.packages(brd)
    print(f'EAGLE {brd.get("version")}: {len(E)} elements, {len(brd.find(".//signals"))} signals, '
          f'{len(list(sch.iter("sheet")))} schematic sheets')

    cu = collections.Counter()
    for s in brd.find('.//signals'):
        for w in s.findall('wire'):
            if int(w.get('layer')) <= 16:
                cu[ln[w.get('layer')]] += 1
    for p in brd.find('.//signals').iter('polygon'):
        if int(p.get('layer')) <= 16:
            cu[ln[p.get('layer')]] += 0
    print('\n== Copper layers used:', dict(cu))
    inner = [l for l in cu if l not in ('Top', 'Bottom')]
    if inner:
        print('   map by hand in the import dialog, e.g.', ', '.join(
            f'{l} -> In{i + 1}.Cu' for i, l in enumerate(sorted(inner, key=lambda x: int(re.sub(r'\D', '', x) or 0)))))

    print('\n== Part names KiCad will change')
    ch = []
    for n in sorted(E):
        k = n if n[0].isalpha() else 'UNK' + n
        if not n[-1].isdigit():
            k += '0'
        if k != n:
            ch.append(f'{n} -> {k}')
    print('  ', ', '.join(ch) or 'none')
    print('   ("$" in names such as U$2 is kept)')

    bang = sorted({n.get('name') for n in sch.iter('net') if n.get('name', '').startswith('!')})
    print('\n== Net names with "!" (become ~{...}):', bang or 'none')

    print('\n== Supply symbols on a net with another name (KiCad will split these pins off)')
    parts = {p.get('name'): p for p in sch.iter('part')}
    nopkg = {(lib.get('name'), ds.get('name')) for lib in sch.iter('library') for ds in lib.iter('deviceset')
             if all(not d.get('package') for d in ds.iter('device'))}
    hits = collections.Counter()
    for n in sch.iter('net'):
        for pr in n.iter('pinref'):
            p = parts[pr.get('part')]
            if (p.get('library'), p.get('deviceset')) in nopkg and pr.get('pin') != n.get('name'):
                hits[(n.get('name'), pr.get('part'), pr.get('pin'))] += 1
    for (net, part, pin), c in sorted(hits.items()):
        print(f'   net "{net}": supply symbol {part} (pin "{pin}")')
    if not hits:
        print('   none')

    print('\n== Package names with different pad geometry in different libraries')
    used = collections.defaultdict(lambda: collections.defaultdict(set))
    for e in E.values():
        key = (e.get('library'), e.get('package'))
        used[e.get('package')][pad_sig(PK[key])].add(e.get('library'))
    coll = {n: v for n, v in used.items() if len(v) > 1}
    for n, v in sorted(coll.items()):
        print(f'   {n}: ' + ' / '.join('+'.join(sorted(libs)) for libs in v.values()))
    if not coll:
        print('   none')
    same = sorted(n for n, v in used.items()
                  if len(v) == 1 and len(next(iter(v.values()))) > 1)
    print('   same geometry, several libraries (safe to merge):', same or 'none')

    print('\n== Board-level items to recreate or check after import')
    plain = brd.find('.//plain')
    c = collections.Counter((x.tag, ln.get(x.get('layer'), x.get('layer'))) for x in plain)
    for (tag, L), v in sorted(c.items(), key=lambda kv: str(kv[0])):
        note = ''
        if L in ('tRestrict', 'bRestrict', 'vRestrict', 'tKeepout', 'bKeepout'):
            note = 'keepout -> not imported as a rule area; recreate'
        elif L == 'Measures':
            note = 'dimension -> not imported'
        elif tag in ('rectangle', 'polygon') and L in ('tPlace', 'bPlace', 'tDocu', 'bDocu'):
            note = 'filled shape -> imported as a zone; replace with a graphic shape'
        elif tag == 'hole':
            note = 'board hole -> footprint UNK_HOLE_n'
        if note:
            print(f'   {tag:10s} {str(L):10s} {v:3d}  {note}')
    mir = sum(1 for e in E.values() if 'M' in (e.get('rot') or ''))
    print(f'   bottom-side (mirrored) parts: {mir}')

    print('\n== EAGLE 3D package references (not in the file; KiCad ignores them)')
    t = collections.Counter(p.get('type') for p in brd.iter('package3d'))
    with3d = sum(1 for e in E.values() if e.get('package3d_urn'))
    print(f'   package3d entries by type: {dict(t)}; elements with a 3D reference: {with3d}/{len(E)}')
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
