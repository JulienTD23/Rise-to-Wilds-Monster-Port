"""Minimal MH Wilds (.efx.5571972) structure walker.

Wilds stores a byte size for every attribute, so we can walk entries and
actions without knowing every attribute's layout.  Layout follows
REE-Lib's EfxFile.cs (kagenocookie/RE-Engine-Lib, MIT).
"""
import struct, json, os, sys

TYPES = {int(k): v for k, v in json.load(open((os.path.join(os.path.dirname(__file__), 'efx_wilds_types.json') if os.path.exists(os.path.join(os.path.dirname(__file__), 'efx_wilds_types.json')) else os.path.join(os.path.dirname(__file__), '..', 'out', 'efx_wilds_types.json')))).items()}
WILDS = 5571972


class Attr:
    __slots__ = ('kind', 'tid', 'name', 'uid', 'start', 'size', 'owner')

    def __init__(s, **k):
        for a, b in k.items():
            setattr(s, a, b)

    def body(s, d):
        return d[s.start:s.start + s.size]


def _cstr(d, p, wide=False):
    if wide:
        e = p
        while d[e:e + 2] != b'\0\0':
            e += 2
        return d[p:e].decode('utf-16-le'), e + 2
    e = d.index(b'\0', p)
    return d[p:e].decode('utf-8', 'replace'), e + 1


def walk(d, base=0):
    """Return dict with entries/actions; each attr has absolute start/size."""
    h = struct.unpack_from('<12i', d, base)
    magic, dim, nent, slen, nact, nfield, nexpr, ngrp, glen, nbone, nbattr, nprop = h
    assert magic == 0x72786665, 'not efx'
    p = base + 48
    names = {}
    q = p
    exprn = []
    for _ in range(nexpr):
        _, q = _cstr(d, q); s, q = _cstr(d, q, True); exprn.append(s)
    bonen = []
    for _ in range(nbone):
        _, q = _cstr(d, q); s, q = _cstr(d, q, True); bonen.append(s)
    actn = []
    for _ in range(nact):
        s, q = _cstr(d, q); actn.append(s)
    fieldn = []
    for _ in range(nfield):
        s, q = _cstr(d, q); fieldn.append(s)
    entn = []
    for _ in range(nent):
        s, q = _cstr(d, q); entn.append(s)
    p = p + slen
    exprs = []
    for i in range(nexpr):
        exprs.append((exprn[i], p)); p += 24
    p += nbone * 8 + nbattr * 2
    out = {'entries': [], 'actions': [], 'expr': exprs, 'header': h}

    def attrs(owner, kind):
        nonlocal p
        n = struct.unpack_from('<i', d, p)[0]; p += 4
        L = []
        for _ in range(n):
            tid, size, uid = struct.unpack_from('<3i', d, p); p += 12
            a = Attr(kind=kind, tid=tid, name=TYPES.get(tid, f'?{tid}'), uid=uid, start=p, size=size - 4, owner=owner)
            p += size - 4
            L.append(a)
        return L

    for i in range(nact):
        unk, nh = struct.unpack_from('<iI', d, p); p += 8
        out['actions'].append((actn[i], attrs(actn[i], 'action')))
    for i in range(nfield):
        vals = struct.unpack_from('<6I', d, p); p += 24
        typ, v1 = vals[3], struct.unpack_from('<i', d, p - 4)[0]
        if typ == 196:
            p += v1 * 2 if v1 > 0 else 0  # wstring, length in chars incl. term (approx)
        else:
            p += 5 * 4 + 4
            if typ in (110, 144, 183, 184, 202, 194, 215, 217):
                n = struct.unpack_from('<i', d, p)[0]; p += 4 + n * 2
    for i in range(nent):
        idx, nh, assign = struct.unpack_from('<iIi', d, p); p += 12
        out['entries'].append((entn[i], attrs(entn[i], 'entry')))
    out['end'] = p
    return out


if __name__ == '__main__':
    import collections
    c = collections.Counter()
    for f in sys.argv[1:]:
        d = open(f, 'rb').read()
        w = walk(d)
        print('==', os.path.basename(f), 'entries', len(w['entries']), 'actions', len(w['actions']), 'end', w['end'], '/', len(d))
        for n, L in w['entries']:
            print('  ', n, [a.name + f'({a.size})' for a in L])
            for a in L:
                c[a.name] += 1
    print(c.most_common())


# via.Color offsets (bytes into the attribute body, after the UniqueID) for Wilds
COLOR_OFFS = {
    'TypeBillboard3D': (4, 8), 'TypeBillboard3DMaterial': (4, 8), 'TypeNoDraw': (4, 8),
    'TypeRibbonLength': (4, 8), 'TypeGpuBillboard': (4, 8), 'TypeGpuRibbonLength': (4, 8),
    'TypeGpuMesh': (20, 24), 'TypeMesh': (12, 16, 24), 'PtColor': (8,),
    'RgbCommon': (4, 8, 24, 28), 'ShaderSettings': (24,),
}


def colors(d, w):
    for owner, L in w['entries'] + w['actions']:
        for a in L:
            for o in COLOR_OFFS.get(a.name, ()):
                if o + 4 <= a.size:
                    yield owner, a, o, tuple(d[a.start + o:a.start + o + 4])


def behavior_vars(d, a):
    """Yield (name, dtype, value_offset_abs, size) for a Wilds PtBehavior attribute."""
    b0 = a.start
    sl = struct.unpack_from('<i', d, b0 + 4)[0]
    cls = d[b0 + 8:b0 + 8 + sl].split(b'\0')[0].decode()
    p = b0 + 8 + sl
    n = struct.unpack_from('<i', d, p)[0]; p += 4
    for _ in range(n):
        vs, dt, unk, sz = struct.unpack_from('<iiii', d, p)
        val = p + 20
        e = p + 4 + vs
        nm = d[val + sz + 4:e].split(b'\0')[0].decode('utf-8', 'replace')
        yield cls, nm, dt, val, sz
        p = e
