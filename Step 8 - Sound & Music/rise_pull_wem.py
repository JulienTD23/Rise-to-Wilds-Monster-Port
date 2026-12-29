"""Pull single Wwise tracks (.wem) out of Monster Hunter Rise's streamed music packages.

Point it at the folder rise_extract_bgm.py wrote (or any folder holding the streaming .pck files):

    python rise_pull_wem.py Rise_BGM

It looks in every *.pck.3.X64 under that folder for the wanted track IDs and writes <id>.wem into
rise_wems/ next to this script (or --out). Only files that are actually inside a package are written;
the small non-streaming .pck copies hold just the index and are skipped automatically.
Default IDs (all in bgm_qt_ev_str):
  395926582  Lava Caverns battle ("Cold Blues and Flaming Reds"), map05 branch
  532961572  the other map05 battle variant
  982684053  Magnamalo battle theme, em_089 battle branch (also used by Rampage)
  754694322  the other em_089 branch (75 s)
"""
import argparse
import os
import struct
import sys

DEFAULT_IDS = [395926582, 532961572, 982684053, 754694322]


def streams(buf):
    if buf[:4] != b"AKPK":
        return []
    _hsz, _flag, lang_sz, bnk_sz, _stm_sz, _ext_sz = struct.unpack_from("<6I", buf, 4)
    p = 28 + lang_sz + bnk_sz
    n = struct.unpack_from("<I", buf, p)[0]
    out = []
    for i in range(n):
        wid, blk, size, off, _lang = struct.unpack_from("<5I", buf, p + 4 + i * 20)
        out.append((wid, size, off * (blk if blk > 1 else 1)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="folder to search (e.g. the Rise_BGM output of rise_extract_bgm.py)")
    ap.add_argument("--ids", default=",".join(map(str, DEFAULT_IDS)), help="comma-separated track IDs")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "rise_wems"))
    a = ap.parse_args()
    want = {int(x) for x in a.ids.split(",") if x.strip()}
    os.makedirs(a.out, exist_ok=True)
    got = set()
    for root, _dirs, files in os.walk(a.folder):
        for fn in files:
            if not fn.lower().endswith(".pck.3.x64"):
                continue
            path = os.path.join(root, fn)
            total = os.path.getsize(path)
            with open(path, "rb") as f:
                head = f.read(64 * 1024)
                try:
                    table = streams(head)
                except struct.error:
                    continue
                for wid, size, off in table:
                    if wid not in want or wid in got or off + size > total:
                        continue
                    f.seek(off)
                    data = f.read(size)
                    if data[:4] != b"RIFF":
                        print(f"  {wid}: found in {fn} but it doesn't start with RIFF; skipped")
                        continue
                    with open(os.path.join(a.out, f"{wid}.wem"), "wb") as o:
                        o.write(data)
                    got.add(wid)
                    print(f"  {wid}.wem  {size / 1e6:.1f} MB  (from {os.path.relpath(path, a.folder)})")
    missing = want - got
    print(f"wrote {len(got)} file(s) to {a.out}" + (f"; not found: {sorted(missing)}" if missing else ""))
    if missing:
        print("Make sure the folder includes natives/STM/streaming/Sound/Wwise (the big .pck files).")
        sys.exit(1)


if __name__ == "__main__":
    main()
