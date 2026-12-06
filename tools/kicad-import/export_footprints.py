#!/usr/bin/env python3
"""Export the footprints of a KiCad board imported from EAGLE into a .pretty library,
and verify every pad against the original EAGLE package.

usage: export_footprints.py ORIGINAL.brd IMPORTED.kicad_pcb OUT_DIR/NAME.pretty

- Each footprint is normalized to position (0,0), rotation 0, front side. In the board
  file, pad and text angles are absolute (footprint rotation included) and a missing angle
  means 0, so they are converted back to local angles. Bottom-side instances are un-flipped
  (y -> -y, angle -> -angle, B.* <-> F.* layers). Footprint-level zones (stored in board
  coordinates) are converted to local coordinates. Nets and instance data are removed.
- One file per footprint name. If two EAGLE libraries use the same package name with
  different geometry, the second one gets the library name as a suffix (NAME_LIB).
  Same name and same geometry (e.g. OPL vs Seeed C0603 in STEP400 r1) are merged.
- EAGLE board holes (importer footprints 'dummyfpN' / refs UNK_HOLE_n) become NPTH_D<drill>.
- Reference/Value text is placed where the EAGLE package has >NAME / >VALUE.
- Footprint type (attr): smd if it has SMD pads and its plated holes are all < 0.5 mm
  (thermal vias); through_hole if it has larger plated holes; board_only + excluded from
  BOM/position files if it has no pads (logos) or only non-plated holes.
- 3D models are not added (EAGLE's package3d entries are references to Autodesk's cloud
  and are not in the file).

The output is printed as a table (name, attr, EAGLE sources, pads, instances).
Exit code 1 if any footprint's pads differ from its EAGLE package.
"""
import collections
import copy
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eagle  # noqa: E402
from sx import Sym, load, kids, kid, prop, ser, fmt_num  # noqa: E402

VERSION = '20260206'  # KiCad 10 board/footprint file version; match the board file you read
GENERATOR_VERSION = '10.0'

FLIP = {}
for a, b in [('F.Cu', 'B.Cu'), ('F.SilkS', 'B.SilkS'), ('F.Fab', 'B.Fab'), ('F.Mask', 'B.Mask'),
             ('F.Paste', 'B.Paste'), ('F.CrtYd', 'B.CrtYd'), ('F.Adhes', 'B.Adhes')]:
    FLIP[a], FLIP[b] = b, a
POINT_KEYS = {'start', 'end', 'mid', 'center', 'xy'}
DROP = {'net', 'uuid', 'tstamp', 'path', 'sheetname', 'sheetfile', 'pinfunction', 'pintype'}


def flip_layer(s):
    if s in FLIP:
        return Sym(FLIP[s]) if isinstance(s, Sym) else FLIP[s]
    return s


def normalize(fp):
    fp = copy.deepcopy(fp)
    at = kid(fp, 'at')
    fx, fy = float(at[1]), float(at[2])
    frot = float(at[3]) if len(at) > 3 else 0.0
    bottom = kid(fp, 'layer')[1] == 'B.Cu'

    def local_angle(a_abs):
        la = a_abs - frot
        if bottom:
            la = -la
        la %= 360
        return 0.0 if abs(la - 360) < 1e-6 else la

    def fix(node):
        if not isinstance(node, list):
            return node
        tag = node[0]
        if tag in DROP:
            return None
        if tag == 'zone':
            return fix_zone(node)
        new = [tag]
        for c in node[1:]:
            if tag in ('pad', 'property', 'fp_text') and isinstance(c, list) and c[0] == 'at' and len(c) == 3:
                c = c + [Sym('0')]  # missing angle = absolute 0
            r = fix(c)
            if r is not None:
                new.append(r)
        if tag in POINT_KEYS and bottom:
            new[2] = Sym(fmt_num(-float(new[2])))
        if tag == 'at' and len(new) >= 3:
            if bottom:
                new[2] = Sym(fmt_num(-float(new[2])))
            if len(new) > 3:
                ang = local_angle(float(new[3]))
                new = new[:3] + ([Sym(fmt_num(ang))] if ang else []) + new[4:]
        if tag in ('layer', 'layers') and bottom:
            new = [tag] + [flip_layer(x) for x in new[1:]]
        if tag == 'justify' and bottom:
            new = [x for x in new if x != 'mirror']
        return new

    def fix_zone(z):
        def tolocal(x, y):
            dx, dy = x - fx, y - fy
            a = math.radians(frot)
            lx = dx * math.cos(a) - dy * math.sin(a)
            ly = dx * math.sin(a) + dy * math.cos(a)
            return lx, (-ly if bottom else ly)

        def w(n):
            if not isinstance(n, list):
                return n
            if n[0] in DROP | {'net_name', 'filled_polygon', 'fill_segments'}:
                return None
            new = [n[0]] + [x for x in (w(c) for c in n[1:]) if x is not None]
            if n[0] == 'xy':
                lx, ly = tolocal(float(n[1]), float(n[2]))
                new = [n[0], Sym(fmt_num(lx)), Sym(fmt_num(ly))]
            if n[0] in ('layer', 'layers') and bottom:
                new = [n[0]] + [flip_layer(x) for x in new[1:]]
            return new
        return w(z)

    out = [Sym('footprint'), fp[1]]
    for c in fp[2:]:
        if isinstance(c, list) and c[0] in ('at', 'uuid', 'path', 'sheetname', 'sheetfile', 'locked', 'tstamp', 'attr'):
            continue
        r = fix(c)
        if r is None:
            continue
        if isinstance(r, list) and r[0] == 'layer' and len(r) > 1 and r[1] in ('F.Cu', 'B.Cu'):
            r = [Sym('layer'), 'F.Cu']
        out.append(r)
    return out


def signature(n):
    """Geometry only, order-independent (text, properties and descriptions ignored)."""
    items = []
    for c in n[2:]:
        if isinstance(c, list) and c[0] not in ('property', 'fp_text', 'descr', 'tags'):
            items.append(json.dumps([x for x in c if not (isinstance(x, list) and x[0] == 'uuid')]))
    return tuple(sorted(items))


def eagle_pads(pkg):
    out = {}
    for c in pkg:
        if c.tag in ('smd', 'pad'):
            rot = float((c.get('rot') or 'R0').lstrip('MSR'))
            out[c.get('name')] = (float(c.get('x')), -float(c.get('y')), rot)
    return out


def pads_match(pkg, n):
    e = eagle_pads(pkg)
    k = {}
    for p in kids(n, 'pad'):
        if p[1] == '':
            continue  # EAGLE <hole> in a package becomes an unnamed NPTH pad
        at = kid(p, 'at')
        k[p[1]] = (float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0)
    if set(e) != set(k):
        return False, f'pad names differ: {sorted(set(e) ^ set(k))[:6]}'
    for name, (x, y, a) in e.items():
        kx, ky, ka = k[name]
        if abs(x - kx) > 1e-3 or abs(y - ky) > 1e-3 or (a - ka) % 90:
            return False, f'pad {name}: EAGLE {(x, y, a)} KiCad {(kx, ky, ka)}'
    return True, ''


def set_text(n, pkg):
    """Reference/Value: text from EAGLE >NAME / >VALUE; other properties at the origin."""
    texts = {}
    if pkg is not None:
        for t in pkg.findall('text'):
            texts[(t.text or '').strip().upper()] = t
    for pr in kids(n, 'property'):
        key = pr[1]
        if key == 'Reference':
            pr[2] = 'REF**'
            t, layer = texts.get('>NAME'), 'F.SilkS'
        elif key == 'Value':
            pr[2] = n[1]
            t, layer = texts.get('>VALUE'), 'F.Fab'
        else:
            for i, c in enumerate(pr):
                if isinstance(c, list) and c[0] == 'at':
                    pr[i] = [Sym('at'), Sym('0'), Sym('0')]
            continue
        if t is not None:
            rot = float((t.get('rot') or 'R0').lstrip('MSR'))
            size = float(t.get('size'))
            ratio = float(t.get('ratio') or 8) / 100
            at = [Sym('at'), Sym(fmt_num(float(t.get('x')))), Sym(fmt_num(-float(t.get('y'))))]
            if rot:
                at.append(Sym(fmt_num(rot)))
        else:
            at = [Sym('at'), Sym('0'), Sym('-2' if key == 'Reference' else '2')]
            size, ratio, layer = 1.0, 0.15, 'F.Fab'
        for i, c in enumerate(pr):
            if isinstance(c, list) and c[0] == 'at':
                pr[i] = at
            elif isinstance(c, list) and c[0] == 'layer':
                pr[i] = [Sym('layer'), layer]
            elif isinstance(c, list) and c[0] == 'effects':
                pr[i] = [Sym('effects'),
                         [Sym('font'), [Sym('size'), Sym(fmt_num(size)), Sym(fmt_num(size))],
                          [Sym('thickness'), Sym(fmt_num(max(0.1, size * ratio)))]],
                         [Sym('justify'), Sym('left'), Sym('bottom')]]


def attr_for(n):
    pads = kids(n, 'pad')
    types = collections.Counter(str(p[2]) for p in pads)
    if not pads:
        return [Sym('attr'), Sym('board_only'), Sym('exclude_from_pos_files'), Sym('exclude_from_bom')]
    if set(types) <= {'np_thru_hole'}:
        return [Sym('attr'), Sym('exclude_from_pos_files'), Sym('exclude_from_bom')]
    big_th = [p for p in pads if p[2] == 'thru_hole' and float(kid(p, 'drill')[-1]) >= 0.5]
    if types.get('smd') and not big_th:
        return [Sym('attr'), Sym('smd')]
    if types.get('thru_hole'):
        return [Sym('attr'), Sym('through_hole')]
    return [Sym('attr'), Sym('smd')]


def main(brd_path, pcb_path, out_dir):
    brd = eagle.load(brd_path)
    pcb = load(pcb_path)
    E = eagle.elements(brd)
    PK = eagle.packages(brd)
    # group instances by (KiCad footprint name, EAGLE source)
    groups = collections.defaultdict(list)
    for f in kids(pcb, 'footprint'):
        r = prop(f, 'Reference')
        er = eagle.kicad_ref_to_eagle(r, E)
        if er is None:  # board hole
            drill = kid(kids(f, 'pad')[0], 'drill')[-1]
            groups[('NPTH_D' + str(drill), None)].append((r, f))
        else:
            e = E[er]
            groups[(f[1], (e.get('library'), e.get('package')))].append((r, f))

    chosen = {}   # output name -> (normalized, pkg, sources, count)
    bad = 0
    for (name, src), inst in sorted(groups.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        norms = [(r, f, normalize(f)) for r, f in inst]
        sigs = collections.Counter(signature(n) for _, _, n in norms)
        if len(sigs) > 1:
            print(f'WARNING {name} from {src}: instances differ ({len(sigs)} variants); using the first')
        # prefer a front-side, unrotated instance
        norms.sort(key=lambda t: (kid(t[1], 'layer')[1] != 'F.Cu',
                                  len(kid(t[1], 'at')) > 3 and float(kid(t[1], 'at')[3]) != 0))
        r0, f0, n0 = norms[0]
        pkg = PK[src] if src else None
        if pkg is not None:
            for r, f, n in norms:
                ok, why = pads_match(pkg, n)
                if not ok:
                    bad += 1
                    print(f'PAD MISMATCH {name} ({r}): {why}')
                    break
        out_name = name
        if out_name in chosen:
            if signature(chosen[out_name][0]) == signature(n0):
                chosen[out_name][2].append(src)
                chosen[out_name][3] += len(inst)
                continue
            out_name = f'{name}_{src[0]}' if src else name + '_2'
            print(f'NOTE {name}: different geometry in {src[0]}; written as {out_name}')
        chosen[out_name] = [n0, pkg, [src], len(inst)]

    os.makedirs(out_dir, exist_ok=True)
    print(f'\n{"footprint":34s} {"attr":28s} {"pads":>4s} {"inst":>4s}  EAGLE source')
    for name, (n, pkg, srcs, count) in sorted(chosen.items()):
        n = copy.deepcopy(n)
        n[1] = name
        set_text(n, pkg)
        body = list(n[2:])
        if not srcs[0]:
            body.insert(0, [Sym('descr'), f'Non-plated hole from the EAGLE board (drill {name.split("_D")[1]} mm)'])
        attr = attr_for(n)
        idx = [i for i, c in enumerate(body) if isinstance(c, list) and c[0] == 'duplicate_pad_numbers_are_jumpers']
        body.insert(idx[0] + 1 if idx else len(body), attr)
        out = [Sym('footprint'), name, [Sym('version'), Sym(VERSION)], [Sym('generator'), 'pcbnew'],
               [Sym('generator_version'), GENERATOR_VERSION]] + body
        with open(os.path.join(out_dir, name + '.kicad_mod'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(ser(out) + '\n')
        npads = len(kids(n, 'pad'))
        src_txt = ', '.join(f'{s[0]}:{s[1]}' for s in srcs if s) or '(board hole)'
        print(f'{name:34s} {" ".join(attr[1:]):28s} {npads:4d} {count:4d}  {src_txt}')
    print(f'\n{len(chosen)} footprints written to {out_dir}; pad mismatches: {bad}')
    return 1 if bad else 0


if __name__ == '__main__':
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
