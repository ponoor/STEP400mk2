#!/usr/bin/env python3
"""Compare the connectivity of a KiCad schematic imported from EAGLE with the original .sch.

usage: compare_sch.py ORIGINAL.sch SHEET.kicad_sch [SHEET2.kicad_sch ...]

Give every sheet file of the import (KiCad's EAGLE importer makes one top-level sheet per
EAGLE sheet). The script rebuilds KiCad's connectivity from wires, junctions, labels, power
symbols and pin positions, then checks every EAGLE net against it.

Also reports drawing spots that EAGLE treated as unconnected but KiCad may connect:
 - a wire end lying on the middle of another wire without a junction (T without a dot)
 - a pin end lying on the middle of a wire
EAGLE connects only through pinrefs, so overlapping wires drawn in EAGLE are not connected
there. Check each reported spot in KiCad with net highlighting.

Limits: flat sheets only (no hierarchical sheets/pins), no buses, no net-tie, no
"invisible power pins". Pin positions are computed with KiCad's symbol transform.
"""
import collections
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eagle  # noqa: E402
from sx import load, kids, kid, prop  # noqa: E402


def R(v):
    return round(float(v) * 1000)  # integer microns


class UF:
    def __init__(self):
        self.p = {}

    def f(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def u(self, a, b):
        self.p[self.f(a)] = self.f(b)


def on_seg(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1) != 0:
        return False
    return min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2)


def lib_pins(lib_symbols):
    out = {}
    for sym in kids(lib_symbols, 'symbol'):
        units = collections.defaultdict(list)
        for sub in kids(sym, 'symbol'):
            u = int(sub[1].rsplit('_', 2)[1])
            for p in kids(sub, 'pin'):
                at = kid(p, 'at')
                units[u].append((kid(p, 'number')[1], kid(p, 'name')[1], float(at[1]), float(at[2])))
        is_power = any(isinstance(c, list) and c[0] == 'power' for c in sym)
        out[sym[1]] = (units, is_power)
    return out


def pin_pos(px, py, at, mirror):
    """Symbol pin (library coords, y up) -> schematic coords (y down).
    Order: rotate by -angle, then mirror. Verified on the STEP400 r1 import."""
    x, y = px, -py
    rot = float(at[3]) if len(at) > 3 else 0.0
    a = -math.radians(rot)
    c, s = round(math.cos(a)), round(math.sin(a))
    x, y = x * c - y * s, x * s + y * c
    if mirror == 'x':
        y = -y
    elif mirror == 'y':
        x = -x
    return R(float(at[1]) + x), R(float(at[2]) + y)


def read_sheet(path, i):
    sch = load(path)
    lp = lib_pins(kid(sch, 'lib_symbols'))
    wires = []
    for w in kids(sch, 'wire'):
        pts = kid(w, 'pts')
        wires.append(((R(pts[1][1]), R(pts[1][2])), (R(pts[2][1]), R(pts[2][2]))))
    junctions = {(R(kid(j, 'at')[1]), R(kid(j, 'at')[2])) for j in kids(sch, 'junction')}
    pins = []
    for s in kids(sch, 'symbol'):
        lib = kid(s, 'lib_id')[1]
        unit = int(kid(s, 'unit')[1])
        at = kid(s, 'at')
        m = kid(s, 'mirror')
        units, is_power = lp[lib]
        for num, name, px, py in units.get(unit, []) + units.get(0, []):
            pins.append(dict(sheet=i, ref=prop(s, 'Reference'), num=num, name=name, power=is_power,
                             value=prop(s, 'Value'), pt=pin_pos(px, py, at, m[1] if m else None)))
    labels = []
    for kind in ('label', 'global_label', 'hierarchical_label'):
        for l in kids(sch, kind):
            at = kid(l, 'at')
            labels.append(dict(sheet=i, kind=kind, name=l[1], pt=(R(at[1]), R(at[2]))))
    return wires, junctions, pins, labels


def build(paths):
    uf = UF()
    allpins, alllabels, notes = [], [], []
    for i, path in enumerate(paths):
        wires, junctions, pins, labels = read_sheet(path, i)
        ends = {p for w in wires for p in w}
        for a, b in wires:
            uf.u((i,) + a, (i,) + b)
        # wire end on the middle of another wire: connected (KiCad treats it as a junction point)
        attach = ends | junctions | {l['pt'] for l in labels}
        for a, b in wires:
            for p in attach:
                if p != a and p != b and on_seg(p, a, b):
                    uf.u((i,) + p, (i,) + a)
                    if p in ends and p not in junctions:
                        notes.append((os.path.basename(path), 'wire end on wire middle, no junction', p))
        for pn in pins:
            for a, b in wires:
                if pn['pt'] not in (a, b) and on_seg(pn['pt'], a, b):
                    notes.append((os.path.basename(path), f"pin {pn['ref']}.{pn['num']} on wire middle", pn['pt']))
            uf.f((i,) + pn['pt'])
        allpins += pins
        alllabels += labels
    for l in alllabels:
        key = ('G', l['name']) if l['kind'] == 'global_label' else ('L', l['sheet'], l['name'])
        uf.u((l['sheet'],) + l['pt'], key)
    for pn in allpins:
        if pn['power']:
            uf.u((pn['sheet'],) + pn['pt'], ('G', pn['value']))
    return uf, allpins, alllabels, notes


def main(eagle_sch, paths):
    sch = eagle.load(eagle_sch)
    enets = eagle.schematic_nets(sch)
    eparts = {p.get('name') for p in sch.iter('part')}
    uf, pins, labels, notes = build(paths)

    groups = collections.defaultdict(set)
    names = collections.defaultdict(set)
    for pn in pins:
        g = uf.f((pn['sheet'],) + pn['pt'])
        if pn['power']:
            names[g].add(pn['value'])
        else:
            er = eagle.kicad_ref_to_eagle(pn['ref'], eparts) or pn['ref']
            groups[g].add((er, pn['num']))
    for l in labels:
        names[uf.f((l['sheet'],) + l['pt'])].add(l['name'])
    for k in list(uf.p):
        if isinstance(k, tuple) and k[0] == 'G':
            names[uf.f(k)].add(k[1])
    pin2g = {p: g for g, ps in groups.items() for p in ps}

    bad = 0
    print('== EAGLE nets vs KiCad connectivity')
    for n, ps in sorted(enets.items()):
        real = {p for p in ps if not p[1].startswith('?')}  # supply symbols have no pads
        if not real:
            continue
        gs = collections.Counter(pin2g.get(p) for p in real)
        if len(gs) != 1 or None in gs:
            bad += 1
            print(f'SPLIT   {n}: ' + ', '.join(
                f"{sorted(names.get(g, {'(unnamed)'})) if g else 'pin missing'} x{c}" for g, c in gs.items()))
            continue
        g = next(iter(gs))
        extra = groups[g] - real
        if extra:
            bad += 1
            print(f'MERGED  {n}: also connects {sorted(extra)[:8]} (names {sorted(names.get(g, []))})')
    multi = [sorted(v) for v in names.values() if len(v) > 1]
    print('KiCad nets with more than one name:', multi or 'none')
    print(f'nets with differences: {bad}')
    print('\n== Drawing spots to check (EAGLE did not connect overlapping wires)')
    for nt in notes or [('', 'none', '')]:
        print('  ', nt[0], nt[1], tuple(v / 1000 for v in nt[2]) if nt[2] else '')
    return 1 if bad else 0


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2:]))
