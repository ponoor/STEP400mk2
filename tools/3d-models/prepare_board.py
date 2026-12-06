"""Prepare a board for the 3D export without the KiCad GUI (plan 5.5, step 4).

usage: python3 prepare_board.py BOARD --project DIR [--bom CSV [--bom-encoding ENC]]
                                [--out FILE | --in-place]

On <project>/<board>.kicad_pcb, following PCB[BOARD] in boards.py:
  1. links every footprint to the project library: "NAME" -> "<lib>:NAME"
  2. copies (attr ...) and (model ...) of <lib>.pretty/NAME.kicad_mod into the board footprint.
     This replaces "Update Footprints from Library" for these two items only: pads, graphics
     and the positions of the texts on the board are kept as they are.
  3. marks the DNP references ("dnp" in the attr), for `kicad-cli pcb export step --no-dnp`
  4. removes the panel rails: Edge.Cuts items that reach into a rail, and footprints, tracks,
     vias, zones and drawings lying entirely in a rail

Board footprints whose name has two shapes in the library (PCB[BOARD]["footprint_by_ref"])
are linked by reference. Footprints the importer made from EAGLE board holes ("dummyfpN",
UNK_HOLE_N) have no library footprint and are left as they are (unless they lie in a rail).
Checks: every footprint has a library footprint; the remaining Edge.Cuts are closed;
with --bom, the DNP list is compared with the BOM (designators missing from it or "NO mount").
Running it again on its own output changes nothing.

Without --out / --in-place it only prints what it would do. --in-place refuses while KiCad
has the project open (lock file next to the project).
The file is edited as text, so everything not listed above stays byte for byte the same.
"""
import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kicad-import"))
import sx  # noqa: E402
from boards import BOARDS, PCB  # noqa: E402

RAIL_TOL = 0.5     # mm: an item counts as "in the rail" up to this far into the body
EDGE_EPS = 0.001   # mm: an Edge.Cuts point beyond the body edge by more than this is in the rail


# ---------------------------------------------------------------- text helpers

def spans(text, start, end):
    """(begin, end) of each list directly inside text[start:end] (string-aware)."""
    out, depth, i, b = [], 0, start, None
    while i < end:
        c = text[i]
        if c == '"':
            i += 1
            while text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == "(":
            if depth == 0:
                b = i
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                out.append((b, i + 1))
        i += 1
    return out


def blocks(text, head):
    """Text of each '(head ...' list directly inside the footprint text, with its indent and newline."""
    first = text.index("(")
    out = []
    for b, e in spans(text, first + 1, len(text) - 1):
        if re.match(r"\(" + head + r"[\s)]", text[b:b + len(head) + 2]):
            ls = text.rfind("\n", 0, b) + 1
            out.append((ls, e + 1 if text[e:e + 1] == "\n" else e))
    return out


def cut(text, ranges):
    for b, e in sorted(ranges, reverse=True):
        text = text[:b] + text[e:]
    return text


def indent(block, n):
    return "".join("\t" * n + ln if ln.strip() else ln for ln in block.splitlines(True))


# ---------------------------------------------------------------- library

def read_library(pretty):
    lib = {}
    for f in sorted(pretty.glob("*.kicad_mod")):
        t = f.read_text(encoding="utf-8")
        attr = [t[b:e] for b, e in blocks(t, "attr")]
        models = [t[b:e] for b, e in blocks(t, "model")]
        lib[f.stem] = (attr[0].strip() if attr else None, [m.rstrip("\n") + "\n" for m in models])
    return lib


# ---------------------------------------------------------------- geometry

def points(node):
    if node[0] == "footprint":
        at = sx.kid(node, "at")
        return [(float(at[1]), float(at[2]))]
    pts = []
    for k in ("start", "end", "mid", "center", "at"):
        c = sx.kid(node, k)
        if c:
            pts.append((float(c[1]), float(c[2])))
    for k in ("pts", "polygon"):
        c = sx.kid(node, k)
        if c:
            pts += [(float(p[1]), float(p[2])) for p in sx.walk(c, "xy")]
    return pts


def in_band(y, band, tol):
    lo, hi = band
    return (lo is None or y > lo - tol) and (hi is None or y < hi + tol)


def in_rail(y, rails, tol):
    """True if y lies in one of the rails; tol > 0 widens the rails into the body."""
    return any(in_band(y, r, tol) for r in rails)


def all_in_one_rail(pts, rails, tol):
    """True if every point lies in the same rail (a board-wide zone touches both: kept)."""
    return any(all(in_band(y, r, tol) for _, y in pts) for r in rails)


def layer_of(node):
    lay = sx.kid(node, "layer")
    return lay[1] if lay else None


def outline_check(text, items):
    """Edge.Cuts endpoints must pair up; returns (n_items, open_points, bbox)."""
    ends, xs, ys, n = Counter(), [], [], 0
    for b, e in items:
        node = sx.parse(text[b:e])
        if layer_of(node) != "Edge.Cuts":
            continue
        n += 1
        if node[0] in ("gr_line", "gr_arc"):
            for k in ("start", "end"):
                c = sx.kid(node, k)
                ends[(round(float(c[1]), 3), round(float(c[2]), 3))] += 1
        for x, y in points(node):
            xs.append(x)
            ys.append(y)
    open_pts = [p for p, c in ends.items() if c % 2]
    bbox = (min(xs), min(ys), max(xs), max(ys)) if xs else None
    return n, open_pts, bbox


# ---------------------------------------------------------------- BOM

def bom_dnp(path, encoding, board_refs):
    """Board references that the BOM does not mount (missing, or marked 'NO mount')."""
    rows = list(csv.reader(open(path, encoding=encoding)))
    col = next(rows[0].index(h) for h in ("Designator", "Parts") if h in rows[0])
    mounted, nomount = set(), set()
    for r in rows[1:]:
        refs = {t for t in re.split(r"[,\s]+", r[col]) if t}
        (nomount if any("no mount" in c.lower() for c in r) else mounted).update(refs)

    def names(ref):  # undo the importer's renaming (3.3V -> UNK3.3V0, RX -> RX0)
        n = {ref}
        if ref.startswith("UNK"):
            n.add(ref[3:])
        n |= {x[:-1] for x in list(n) if x.endswith("0")}
        return n

    return {ref for ref in board_refs if not (names(ref) & mounted) or (names(ref) & nomount)}


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board")
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("--bom", type=Path)
    ap.add_argument("--bom-encoding", default="utf-8")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--out", type=Path)
    g.add_argument("--in-place", action="store_true")
    a = ap.parse_args()

    cfg = PCB[a.board]
    libname, rails, dnp = cfg["lib"], cfg["rails"], set(cfg["dnp"])
    by_ref = cfg.get("footprint_by_ref", {})
    table = BOARDS[a.board][0]
    pcb_path = a.project / f"{a.board}.kicad_pcb"
    lib = read_library(a.project / f"{libname}.pretty")
    text = pcb_path.read_text(encoding="utf-8")
    root = text.index("(")
    items = spans(text, root + 1, len(text) - 1)

    removed, edits, missing, stats = [], {}, [], Counter()
    seen_dnp, board_refs = set(), set()
    for b, e in items:
        t = text[b:e]
        head = re.match(r"\((\w+)", t).group(1)
        if head not in ("footprint", "segment", "arc", "via", "zone", "gr_line", "gr_arc",
                        "gr_circle", "gr_rect", "gr_poly", "gr_curve", "gr_text", "gr_text_box",
                        "dimension", "image", "target"):
            continue
        node = sx.parse(t)
        pts = points(node)
        if not pts:
            continue
        if layer_of(node) == "Edge.Cuts":
            gone = any(in_rail(y, rails, -EDGE_EPS) for _, y in pts)
        else:
            gone = all_in_one_rail(pts, rails, RAIL_TOL)
        if gone:
            ls = text.rfind("\n", 0, b) + 1
            removed.append((ls, e + 1 if text[e:e + 1] == "\n" else e))
            stats[f"remove {head}" + (" Edge.Cuts" if layer_of(node) == "Edge.Cuts" else "")] += 1
            continue
        if head != "footprint":
            continue

        # ---- footprint: lib id, attr, models, dnp
        ref = sx.prop(node, "Reference")
        name = by_ref.get(ref, node[1].split(":")[-1])
        board_refs.add(ref)
        if re.fullmatch(r"dummyfp\d+", name):   # the importer's footprint for an EAGLE board hole
            stats["EAGLE holes kept as is"] += 1
            continue
        if name not in lib:
            missing.append(f"{ref} ({name})")
            continue
        lib_attr, lib_models = lib[name]
        ft = t
        nl = ft.index("\n")
        ft = f'(footprint "{libname}:{name}"' + ft[nl:]
        ft = cut(ft, blocks(ft, "attr") + blocks(ft, "model"))
        attr = lib_attr or "(attr)"
        is_dnp = ref in dnp
        if is_dnp:
            seen_dnp.add(ref)
            attr = attr[:-1].rstrip() + " dnp)"
        if attr != "(attr)":
            m = re.search(r"\n\t\t\((duplicate_pad_numbers_are_jumpers|fp_|pad |zone|group|model)", ft)
            pos = m.start() + 1 if m else ft.rstrip().rfind("\n") + 1
            ft = ft[:pos] + "\t\t" + attr + "\n" + ft[pos:]
        tail = ft.rstrip().rfind("\n") + 1  # line of the closing "\t)"
        ft = ft[:tail] + "".join(indent(mdl, 1) for mdl in lib_models) + ft[tail:]
        if ft != t:
            edits[(b, e)] = ft
            stats["footprints changed"] += 1
        stats["footprints with model"] += bool(lib_models)
        stats["footprints dnp"] += is_dnp

    if missing:
        raise SystemExit("no library footprint for: " + ", ".join(missing))
    for ref in sorted(dnp - seen_dnp):
        print(f"warning: DNP reference {ref} not found on the board")

    # ---- assemble
    out, last = [], 0
    rem = {r[0]: r[1] for r in removed}
    for b, e in items:
        ls = text.rfind("\n", 0, b) + 1
        if ls in rem:
            out.append(text[last:ls])
            last = rem[ls]
        elif (b, e) in edits:
            out.append(text[last:b])
            out.append(edits[(b, e)])
            last = e
    out.append(text[last:])
    new = "".join(out)

    # ---- report
    for k in sorted(stats):
        print(f"{k:28s} {stats[k]}")
    n, open_pts, bbox = outline_check(new, spans(new, new.index("(") + 1, len(new) - 1))
    print(f"Edge.Cuts after              {n} items, "
          + ("closed" if not open_pts else f"OPEN at {open_pts}"))
    if bbox:
        print(f"outline                      {bbox[2] - bbox[0]:.3f} x {bbox[3] - bbox[1]:.3f} mm "
              f"(x {bbox[0]:g}..{bbox[2]:g}, y {bbox[1]:g}..{bbox[3]:g})")
    print(f"DNP                          {', '.join(sorted(seen_dnp)) or '-'}")
    if a.bom:
        expect = bom_dnp(a.bom, a.bom_encoding, board_refs)
        # only parts that would get a 3D model matter for the export
        has_model = {sx.prop(f, "Reference") for f in sx.kids(sx.parse(new), "footprint")
                     if sx.kid(f, "model")}
        expect &= has_model | seen_dnp
        for ref in sorted(expect - seen_dnp):
            print(f"warning: {ref} is not mounted according to the BOM but is not marked DNP")
        for ref in sorted(seen_dnp - expect):
            print(f"warning: {ref} is marked DNP but the BOM mounts it")
    if open_pts:
        raise SystemExit("the outline is not closed: nothing written")
    unknown = {f.split(":")[-1] for f in lib} - set(table)
    if unknown:
        print("note: library footprints not in boards.py:", ", ".join(sorted(unknown)))

    if new == text:
        print("no change")
        return
    if a.in_place:
        locks = list(a.project.glob("~*.lck"))
        if locks:
            raise SystemExit(f"KiCad has the project open ({locks[0].name}): close it first")
        pcb_path.write_text(new, encoding="utf-8")
        print(f"written {pcb_path}")
    elif a.out:
        a.out.write_text(new, encoding="utf-8")
        print(f"written {a.out}")
    else:
        print("(dry run: use --out FILE or --in-place to write)")


if __name__ == "__main__":
    main()
