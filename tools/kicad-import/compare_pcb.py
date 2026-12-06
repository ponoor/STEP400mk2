#!/usr/bin/env python3
"""Compare a KiCad board imported from EAGLE with the original .brd.

usage: compare_pcb.py ORIGINAL.brd IMPORTED.kicad_pcb

Reports: parts (added/missing/renamed, values), pad-to-net connectivity (by pad membership,
so renamed nets still match), copper counts per layer, vias, copper zones, and the EAGLE
board-level items that the importer is known to drop (restrict/keepout areas, dimensions).
Exit code 1 if parts or connectivity differ.
"""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eagle  # noqa: E402
from sx import load, kids, kid, prop  # noqa: E402

COPPER_EAGLE = [str(i) for i in range(1, 17)]


def main(brd_path, pcb_path):
    brd = eagle.load(brd_path)
    pcb = load(pcb_path)
    lname = eagle.layer_names(brd)
    E = eagle.elements(brd)
    bad = False

    # ---------- parts
    fps = kids(pcb, 'footprint')
    K = collections.defaultdict(list)
    renamed, holes, unknown = [], [], []
    for f in fps:
        r = prop(f, 'Reference')
        er = eagle.kicad_ref_to_eagle(r, E)
        if er is None:
            (holes if r.startswith('UNK_HOLE') else unknown).append(r)
            continue
        if er != r:
            renamed.append((er, r))
        K[er].append(f)
    print('== Parts')
    print(f'EAGLE elements {len(E)}, KiCad footprints {len(fps)} '
          f'(EAGLE board holes as footprints: {len(holes)})')
    print('renamed by importer:', ', '.join(f'{a}->{b}' for a, b in renamed) or 'none')
    missing = sorted(set(E) - set(K))
    dup = {r: len(v) for r, v in K.items() if len(v) > 1}
    if missing or unknown or dup:
        bad = True
        print('MISSING in KiCad:', missing)
        print('UNKNOWN in KiCad:', unknown)
        print('DUPLICATE refs:', dup)
    vdiff = [(r, E[r].get('value'), prop(K[r][0], 'Value')) for r in sorted(K)
             if (E[r].get('value') or '') != (prop(K[r][0], 'Value') or '')]
    print('value differences:', vdiff[:20] if vdiff else 'none')

    # placement: one consistent offset is expected (EAGLE y up, KiCad y down)
    offs = collections.Counter()
    for r, fl in K.items():
        at = kid(fl[0], 'at')
        offs[(round(float(at[1]) - float(E[r].get('x')), 3),
              round(float(at[2]) + float(E[r].get('y')), 3))] += 1
    print('placement offsets (KiCad - EAGLE, y flipped):', offs.most_common(3))
    sides = collections.Counter(kid(f[0], 'layer')[1] for f in K.values())
    mir = sum(1 for e in E.values() if 'M' in (e.get('rot') or ''))
    print(f'sides in KiCad: {dict(sides)}; mirrored in EAGLE: {mir}')

    # ---------- connectivity
    enets = eagle.board_nets(brd)
    knet = collections.defaultdict(set)
    pad_nonet = []
    for er, fl in K.items():
        for p in kids(fl[0], 'pad'):
            n = kid(p, 'net')
            if n:
                knet[n[1]].add((er, p[1]))
            elif p[2] != 'np_thru_hole' and p[1] != '':
                pad_nonet.append((er, p[1]))
    pad2k = {pp: n for n, ps in knet.items() for pp in ps}
    print('\n== Connectivity (by pad membership)')
    diff = []
    namechg = []
    for n, ps in sorted(enets.items()):
        ks = collections.Counter(pad2k.get(p) for p in ps)
        if len(ks) != 1 or None in ks:
            diff.append((n, dict(ks)))
            continue
        kn = next(iter(ks))
        if set(knet[kn]) != ps:
            diff.append((n, 'extra pads in KiCad: %s' % sorted(knet[kn] - ps)[:6]))
        if kn != n:
            namechg.append((n, kn))
    print(f'EAGLE signals with pads: {sum(1 for v in enets.values() if v)}, KiCad nets: {len(knet)}')
    print('net name changes:', namechg or 'none')
    if diff:
        bad = True
        print('DIFFERENCES:')
        for d in diff[:40]:
            print('  ', d)
    else:
        print('all EAGLE signals match one KiCad net with the same pads')
    print('KiCad pads without a net (EAGLE leaves unused pads unconnected too):', len(pad_nonet))

    # ---------- copper
    print('\n== Copper')
    ew, ea, el = collections.Counter(), collections.Counter(), collections.Counter()
    for s in brd.find('.//signals'):
        for w in s.findall('wire'):
            L = w.get('layer')
            if L not in COPPER_EAGLE:
                continue
            ew[lname[L]] += 1
            if w.get('curve'):
                ea[lname[L]] += 1
    kw = collections.Counter(kid(s, 'layer')[1] for s in kids(pcb, 'segment'))
    ka = collections.Counter(kid(s, 'layer')[1] for s in kids(pcb, 'arc'))
    print('EAGLE wires (of which arcs):', {k: (v, ea[k]) for k, v in ew.items()})
    print('KiCad segments:', dict(kw), ' arcs:', dict(ka))
    cu_layers = [l[1] for l in kid(pcb, 'layers')[1:] if str(l[1]).endswith('.Cu')]
    used = set(kw) | set(ka)
    print(f'KiCad copper layers defined: {len(cu_layers)} {cu_layers}')
    print('  used by tracks:', sorted(used))
    if len(cu_layers) > len(ew) + 0 and len(cu_layers) > 4:
        print('  NOTE: more copper layers than EAGLE used. Inner layers were probably mapped by number '
              '(Route15 -> In14). Move them with "Swap Layers" before reducing the layer count.')
    ev = list(brd.iter('via'))
    print(f'vias: EAGLE {len(ev)}, KiCad {len(kids(pcb, "via"))}')
    ep = collections.Counter(lname[p.get('layer')] for p in brd.find('.//signals').iter('polygon'))
    kz = collections.Counter()
    nonc = collections.Counter()
    rule = 0
    for z in kids(pcb, 'zone'):
        L = kid(z, 'layer') or kid(z, 'layers')
        if kid(z, 'keepout') is not None:
            rule += 1
        elif str(L[1]).endswith('.Cu'):
            kz[L[1]] += 1
        else:
            nonc[L[1]] += 1
    print('copper polygons: EAGLE', dict(ep), ' KiCad zones', dict(kz))
    if nonc:
        print('  NOTE: zones on non-copper layers (EAGLE filled rectangles/polygons):', dict(nonc),
              '-> replace with graphic shapes')
    print('board-level rule areas in KiCad:', rule)

    # ---------- board-level items the importer drops
    print('\n== EAGLE board-level items to check by hand')
    plain = brd.find('.//plain')
    c = collections.Counter((x.tag, lname.get(x.get('layer'), x.get('layer'))) for x in plain)
    for (tag, L), v in sorted(c.items(), key=lambda kv: str(kv[0])):
        flag = ''
        if L in ('tRestrict', 'bRestrict', 'vRestrict', 'tKeepout', 'bKeepout'):
            flag = '  <- keepout: check that a rule area exists in KiCad'
        elif L in ('Measures',):
            flag = '  <- dimensions are not imported'
        print(f'  {tag:10s} {str(L):12s} {v}{flag}')
    edge = [g for t in ('gr_line', 'gr_arc') for g in kids(pcb, t) if kid(g, 'layer')[1] == 'Edge.Cuts']
    deg = collections.Counter()
    for g in edge:
        for k in ('start', 'end'):
            p = kid(g, k)
            deg[(round(float(p[1]), 2), round(float(p[2]), 2))] += 1
    odd = [p for p, n in deg.items() if n != 2]
    print(f'Edge.Cuts segments {len(edge)}; endpoints not shared by exactly two segments: {odd or "none"}')
    if odd:
        print('  NOTE: the outline is not a set of simple closed loops (break-off rails sharing an edge?). '
              'KiCad DRC and STEP export expect one closed board outline.')
    return 1 if bad else 0


if __name__ == '__main__':
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
