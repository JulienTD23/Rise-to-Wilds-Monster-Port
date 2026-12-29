"""Peek at MH Wilds .tex.241106027: header, mips, which mips are GDeflate (magic 0xFB04)."""
import struct, sys
def read(path):
    d = open(path, 'rb').read()
    magic, ver, w, h, dp, ic, mhs, fmt, swz, cube, flags = struct.unpack_from('<IiHHHBBiiII', d, 0)
    mc = mhs // 16
    mips = [struct.unpack_from('<qii', d, 40 + 16 * i) for i in range(mc * ic)]
    base = mips[0][0]
    ch = [struct.unpack_from('<ii', d, base + 8 * i) for i in range(mc * ic)]
    cstart = base + 8 * len(ch)
    out = []
    for i, ((off, pitch, size), (csz, coff)) in enumerate(zip(mips, ch)):
        blob = d[cstart + coff: cstart + coff + csz]
        gd = len(blob) >= 2 and (blob[0] | blob[1] << 8) == 0xFB04
        out.append(dict(i=i, w=max(1, w >> i), h=max(1, h >> i), size=size, csz=csz, gdeflate=gd, data=blob))
    return dict(w=w, h=h, fmt=fmt, flags=flags, mips=out, raw=d, mipcount=mc, images=ic, cstart=cstart)
if __name__ == '__main__':
    for p in sys.argv[1:]:
        t = read(p)
        print(p.split('/')[-1], t['w'], t['h'], 'fmt', t['fmt'], 'imgs', t['images'], [(m['i'], m['w'], m['gdeflate'], m['size'], m['csz']) for m in t['mips']])
