"""Download the datasheet PDF of an LCSC part (e.g. C8410).

usage: python3 fetch_lcsc_datasheet.py C8410 [C5665 ...] --out ../../work/datasheets
Needs network access to *.lcsc.com. Files are saved as <LCSC#>.pdf.
"""
import argparse, re, sys, urllib.request
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def fetch(code, out):
    page = get(f"https://www.lcsc.com/product-detail/{code}.html").decode("utf-8", "replace")
    m = re.search(r"https://datasheet\.lcsc\.com/datasheet/pdf/[^\"'\s]+\.pdf\?productCode=%s" % code, page)
    if not m:
        raise RuntimeError(f"{code}: PDF link not found")
    data = get(m.group(0))
    if not data.startswith(b"%PDF"):
        raise RuntimeError(f"{code}: not a PDF")
    dst = out / f"{code}.pdf"
    dst.write_bytes(data)
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="+")
    ap.add_argument("--out", type=Path, default=Path("."))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rc = 0
    for c in a.codes:
        try:
            print(fetch(c, a.out))
        except Exception as e:
            print(f"ERROR {e}", file=sys.stderr); rc = 1
    sys.exit(rc)
