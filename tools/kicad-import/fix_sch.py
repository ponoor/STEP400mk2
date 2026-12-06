#!/usr/bin/env python3
"""Apply small drawing fixes to an imported KiCad schematic, from a recipe (JSON).

usage: fix_sch.py PROJECT_DIR RECIPE.json [--apply]

Made for the spots compare_sch.py reports: EAGLE connects only through pinrefs, so a wire drawn
over a pin end or ending on another wire is not a connection there, but it is in KiCad.
Operations (each item of the recipe's "ops" list; coordinates in mm, as KiCad shows them):
  {"op": "reroute", "sheet": S, "wire": [[x1,y1],[x2,y2]], "path": [[x,y], ...]}
      replace the wire with segments along path (first segment keeps the wire's uuid)
  {"op": "split", "sheet": S, "at": [x,y], "junction": true}
      cut the one wire that passes through the point there, so a pin end at the point connects;
      optionally add a junction dot
  {"op": "power", "sheet": S, "ref": "#+3V1", "to": "3.3V", "new_ref": "#SUPPLY23"}
      swap a power symbol for another one of the same library, keeping the pin where it is
      (EAGLE supply symbols on a net with a different name make a separate net in KiCad)
  {"op": "footprint", "sheet": S, "refs": ["FLAG1", ...], "to": "lib:NAME"}
      set the Footprint field of placed symbols (e.g. after export_footprints.py split a name
      that has two shapes into NAME and NAME_<EAGLE library>)
S is the sheet file name. Each wire op must match exactly one wire, or nothing is written.
Run compare_sch.py afterwards. Without --apply it only prints what it would do.
The files are edited as text: everything not touched stays byte for byte the same.
"""
import json
import re
import sys
import uuid
from pathlib import Path


def fmt(v):
    s = ('%.4f' % v).rstrip('0').rstrip('.')
    return '0' if s == '-0' else s


def top_blocks(t):
    """(start, end) of each list directly inside the root list."""
    out, depth, i, b = [], 0, 0, None
    n = len(t)
    while i < n:
        c = t[i]
        if c == '"':
            i += 1
            while t[i] != '"':
                i += 2 if t[i] == '\\' else 1
        elif c == '(':
            depth += 1
            if depth == 2:
                b = i
        elif c == ')':
            if depth == 2:
                out.append((b, i + 1))
            depth -= 1
        i += 1
    return out


def block_at(t, i):
    depth = 0
    j = i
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
                return t[i:j + 1]
        j += 1


PTS = re.compile(r'\(xy ([-\d.]+) ([-\d.]+)\) \(xy ([-\d.]+) ([-\d.]+)\)')


def wires(t):
    out = []
    for s, e in top_blocks(t):
        if t.startswith('(wire', s):
            m = PTS.search(t, s, e)
            out.append((s, e, (float(m[1]), float(m[2])), (float(m[3]), float(m[4]))))
    return out


def same(p, q):
    return abs(p[0] - q[0]) < 1e-4 and abs(p[1] - q[1]) < 1e-4


def inside(p, a, b):
    cross = (p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])
    if abs(cross) > 1e-6 or same(p, a) or same(p, b):
        return False
    return min(a[0], b[0]) - 1e-6 <= p[0] <= max(a[0], b[0]) + 1e-6 and \
        min(a[1], b[1]) - 1e-6 <= p[1] <= max(a[1], b[1]) + 1e-6


def chain(blk, path):
    """wire text along path; the first segment keeps the uuid of blk."""
    out = []
    for k in range(len(path) - 1):
        (x1, y1), (x2, y2) = path[k], path[k + 1]
        w = PTS.sub(f'(xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)})', blk, count=1)
        if k:
            w = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{uuid.uuid4()}")', w, count=1)
        out.append(w)
    return out


def indent_of(t, s):
    return t[t.rfind('\n', 0, s) + 1:s]


def op_reroute(t, o):
    a, b = [tuple(map(float, p)) for p in o['wire']]
    hits = [w for w in wires(t) if (same(w[2], a) and same(w[3], b)) or (same(w[2], b) and same(w[3], a))]
    if len(hits) != 1:
        raise SystemExit(f'reroute: {len(hits)} wires match {o["wire"]} in {o["sheet"]}')
    s, e, _, _ = hits[0]
    path = [tuple(map(float, p)) for p in o['path']]
    ind = indent_of(t, s)
    return t[:s] + ('\n' + ind).join(chain(t[s:e], path)) + t[e:], f'reroute {o["wire"]} -> {len(path) - 1} segments'


def op_split(t, o):
    p = tuple(map(float, o['at']))
    hits = [w for w in wires(t) if inside(p, w[2], w[3])]
    if len(hits) != 1:
        raise SystemExit(f'split: {len(hits)} wires pass through {o["at"]} in {o["sheet"]}')
    s, e, a, b = hits[0]
    ind = indent_of(t, s)
    new = ('\n' + ind).join(chain(t[s:e], [a, p, b]))
    msg = f'split wire {a}-{b} at {p}'
    if o.get('junction'):
        j = next((t[x:y] for x, y in top_blocks(t) if t.startswith('(junction', x)), None)
        if j is None:
            raise SystemExit('split: no junction in the sheet to copy the format from')
        j = re.sub(r'\(at [-\d.]+ [-\d.]+\)', f'(at {fmt(p[0])} {fmt(p[1])})', j, count=1)
        j = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{uuid.uuid4()}")', j, count=1)
        new += '\n' + ind + j
        msg += ' + junction'
    return t[:s] + new + t[e:], msg


def lib_block(t, lib_id):
    i = t.index(f'(symbol "{lib_id}"')
    return block_at(t, i)


def op_power(t, o):
    syms = [(s, e) for s, e in top_blocks(t) if t.startswith('(symbol', s)
            and re.search(r'\(property "Reference" "%s"' % re.escape(o['ref']), t[s:e])]
    if len(syms) != 1:
        raise SystemExit(f'power: {len(syms)} symbols with reference {o["ref"]}')
    s, e = syms[0]
    blk = t[s:e]
    old_lib = re.search(r'\(lib_id "([^"]+)"\)', blk)[1]
    new_lib = old_lib.rsplit(':', 1)[0] + ':' + o['to']
    at = re.search(r'\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)', blk)
    ox, oy, rot = float(at[1]), float(at[2]), float(at[3])
    if rot != 0 or '(mirror' in blk:
        raise SystemExit('power: only unrotated, unmirrored symbols are handled')

    def pin(lib):
        lb = lib_block(t, lib)
        m = re.findall(r'\(pin [^(]*\(at ([-\d.]+) ([-\d.]+)', lb)
        if len(m) != 1:
            raise SystemExit(f'power: {lib} has {len(m)} pins')
        return float(m[0][0]), float(m[0][1]), lb
    opx, opy, _ = pin(old_lib)
    npx, npy, nlb = pin(new_lib)
    px, py = ox + opx, oy - opy          # pin in sheet coordinates (library y is up)
    nx, ny = px - npx, py + npy
    vl = re.search(r'\(property "Value" "[^"]*"\s*\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)', nlb)
    vj = re.search(r'\(property "Value".*?\(justify ([^)]*)\)', nlb, re.S)
    b = blk.replace(f'(lib_id "{old_lib}")', f'(lib_id "{new_lib}")')
    b = b.replace(f'(at {fmt(ox)} {fmt(oy)} ', f'(at {fmt(nx)} {fmt(ny)} ')
    b = b.replace(f'(property "Reference" "{o["ref"]}"', f'(property "Reference" "{o["new_ref"]}"')
    b = b.replace(f'(reference "{o["ref"]}")', f'(reference "{o["new_ref"]}")')
    vi = b.index('(property "Value"')
    vb = block_at(b, vi)
    nvb = re.sub(r'"Value" "[^"]*"', f'"Value" "{o["to"]}"', vb, count=1)
    nvb = re.sub(r'\(at [-\d.]+ [-\d.]+ [-\d.]+\)',
                 f'(at {fmt(nx + float(vl[1]))} {fmt(ny - float(vl[2]))} {fmt(float(vl[3]))})', nvb, count=1)
    if vj:
        nvb = re.sub(r'\(justify [^)]*\)', f'(justify {vj[1]})', nvb, count=1)
    b = b[:vi] + nvb + b[vi + len(vb):]
    return t[:s] + b + t[e:], (f'power {o["ref"]} ({old_lib.split(":")[1]}) -> {o["new_ref"]} ({o["to"]}),'
                               f' pin stays at ({fmt(px)}, {fmt(py)})')


def op_footprint(t, o):
    want = set(o['refs'])
    found, out, last = [], [], 0
    for s, e in top_blocks(t):
        if not t.startswith('(symbol', s):
            continue
        m = re.search(r'\(property "Reference" "([^"]+)"', t[s:e])
        if not m or m[1] not in want:
            continue
        fm = re.search(r'\(property "Footprint" "([^"]*)"', t[s:e])
        if not fm:
            raise SystemExit(f'footprint: {m[1]} has no Footprint field')
        a, b = s + fm.start(1), s + fm.end(1)
        out.append(t[last:a] + o['to'])
        last = b
        found.append(m[1])
    out.append(t[last:])
    if sorted(set(found)) != sorted(want):
        raise SystemExit(f'footprint: not found in {o["sheet"]}: {sorted(want - set(found))}')
    return ''.join(out), f'footprint of {len(found)} symbols -> {o["to"]}'


OPS = {'reroute': op_reroute, 'split': op_split, 'power': op_power, 'footprint': op_footprint}


def main(argv):
    apply = '--apply' in argv
    args = [a for a in argv if a != '--apply']
    if len(args) != 2:
        print(__doc__)
        return 2
    proj = Path(args[0])
    if list(proj.glob('*.lck')):
        print('KiCad has the project open (lock file). Close it first.')
        return 1
    recipe = json.loads(Path(args[1]).read_text(encoding='utf-8'))
    texts = {}
    for o in recipe['ops']:
        f = proj / o['sheet']
        t = texts.setdefault(f, f.read_text(encoding='utf-8'))
        texts[f], msg = OPS[o['op']](t, o)
        print(f'  {o["sheet"]}: {msg}' + (f'   # {o["why"]}' if o.get('why') else ''))
    if apply:
        for f, t in texts.items():
            f.write_text(t, encoding='utf-8')
        print('written:', ', '.join(f.name for f in texts))
    else:
        print('(dry run; add --apply)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
