"""Build every model in parts/ (each module provides models() -> (filename, assembly)).

usage: python3 build_all.py OUT_DIR [module ...] [--preview]
--preview also writes <name>_views.png (top, front from -Y, side from +X, back from +Y, iso) for checking.
"""
import importlib, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "parts"))


def preview(asm, png):
    import cadquery as cq, cairosvg, io
    from PIL import Image
    comp = asm.toCompound()
    bb = comp.BoundingBox()
    tiles = []
    O = cq.Vector(0, 0, 0)
    views = (("top", comp, (0, 0, 1)),
             ("front", comp.rotate(O, cq.Vector(1, 0, 0), -90), (0, 0, 1)),
             ("side", comp.rotate(O, cq.Vector(1, 0, 0), -90).rotate(O, cq.Vector(0, 1, 0), -90), (0, 0, 1)),
             ("back", comp.rotate(O, cq.Vector(0, 0, 1), 180).rotate(O, cq.Vector(1, 0, 0), -90), (0, 0, 1)),
             ("iso", comp.rotate(O, cq.Vector(1, 0, 0), -90), (1, 1, 1)))
    for name, c, d in views:
        svg = cq.occ_impl.exporters.svg.getSVG(c, {
            "projectionDir": d, "showHidden": False, "width": 360, "height": 300,
            "marginLeft": 20, "marginTop": 20, "strokeWidth": -1, "showAxes": False})
        buf = cairosvg.svg2png(bytestring=svg.encode(), background_color="white")
        tiles.append(Image.open(io.BytesIO(buf)))
    w = sum(t.width for t in tiles); h = max(t.height for t in tiles)
    out = Image.new("RGB", (w, h), "white")
    x = 0
    for t in tiles:
        out.paste(t, (x, 0)); x += t.width
    out.save(png)
    return bb


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    do_preview = "--preview" in sys.argv
    out = Path(args[0]); out.mkdir(parents=True, exist_ok=True)
    mods = args[1:] or sorted(p.stem for p in (Path(__file__).parent / "parts").glob("*.py")
                              if p.stem != "common")
    for m in mods:
        mod = importlib.import_module(m)
        if not hasattr(mod, "models"):
            continue
        for fname, asm in mod.models():
            f = out / fname
            asm.export(str(f))
            msg = str(f)
            if do_preview:
                bb = preview(asm, out / (f.stem + "_views.png"))
                msg += "  bbox x[%.2f, %.2f] y[%.2f, %.2f] z[%.2f, %.2f]" % (
                    bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)
            print(msg)
