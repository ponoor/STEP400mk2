"""Fit KiCad standard footprints onto the r1 footprints and fill in boards.py.

usage: python3 fit_kicad.py BOARD --kicad-lib DIR [--kicad-shared DIR] [--write]
Prints, per "kicad" entry, the rotate / offset that puts the standard pads onto the r1 pads
(matched by the name map in boards.py) and the largest pad-centre error. --write stores
the values in boards.py. --kicad-shared is KiCad's SharedSupport folder (footprints, 3dmodels).
"""
import argparse
import re
from pathlib import Path

import kicad_std
from boards import BOARDS

HERE = Path(__file__).resolve().parent
TOL = 0.25   # mm, largest accepted pad-centre error (land patterns differ a little between libraries)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("--kicad-lib", type=Path, required=True)
    ap.add_argument("--kicad-shared", type=Path, default=kicad_std.KICAD_SHARED)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    table = BOARDS[a.board][0]
    src = (HERE / "boards.py").read_text()
    # --write edits only this board's table (STEP400_R1 = {...}): boards share footprint names
    start = src.index(f"\n{a.board.upper()} = {{")
    end = src.index("\n}\n", start)
    head, body, tail = src[:start], src[start:end], src[end:]
    bad = 0
    for fp, entry in table.items():
        if entry[0] != "kicad":
            continue
        _, std, name_map, _, _ = entry
        std_fp = kicad_std.fp_path(a.kicad_shared / "footprints", std)
        try:
            ref, off, rotv = kicad_std.model_ref(std_fp)
            mfile = kicad_std.model_file(ref, a.kicad_shared / "3dmodels")
            assert mfile.exists(), f"model file {mfile} missing"
            assert off == (0, 0, 0) and rotv == (0, 0, 0), f"standard model has offset/rotate {off} {rotv}"
        except Exception as e:
            print(f"NG {fp:22s} {std}: {e}")
            bad += 1
            continue
        r1 = kicad_std.pads(a.kicad_lib / f"{fp}.kicad_mod")
        sp = kicad_std.pads(std_fp)
        missing = [n for n, s in name_map.items() if any(k not in r1 for k in n.split("&")) or s not in sp]
        if missing:
            print(f"NG {fp:22s} pad names not found: {missing}  r1 {sorted(r1)}  std {sorted(sp)}")
            bad += 1
            continue
        rz, (dx, dy), err = kicad_std.fit(r1, sp, name_map)
        status = "OK" if err <= TOL else "NG"
        bad += status == "NG"
        print(f"{status} {fp:22s} {std:58s} rotate {rz:3d}  offset ({dx:7.3f}, {dy:7.3f})  err {err:.3f}")
        if a.write and status == "OK":
            pat = re.compile(r'("%s": \("kicad", "%s",.*?\}, )-?\d+, \([^)]*\)\)' % (re.escape(fp), re.escape(std)), re.S)
            body, n = pat.subn(lambda m: f"{m.group(1)}{rz}, ({dx:g}, {dy:g}))", body)
            assert n == 1, fp
    if a.write:
        (HERE / "boards.py").write_text(head + body + tail)
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
