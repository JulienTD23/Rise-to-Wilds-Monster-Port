"""Minimal MH Wilds .mdf2.45 reader: materials, textures, float params (with file offsets)."""
import struct, sys


def wstr(d, off):
    e = off
    while d[e:e + 2] != b'\0\0':
        e += 2
    return d[off:e].decode('utf-16-le')


def read(d):
    magic, ver, cnt, ukn = struct.unpack_from('<IhhQ', d, 0)
    assert magic == 0x46444d
    mats = []
    p = 16
    for _ in range(cnt):
        (nameo, nh, psize, pcount, tcount, gn, gd, shader, u, alpha, u1,
         pho, tho, gbo, pvo, mmo, mio) = struct.unpack_from('<QIiiiiiIIIQQQQQQQ', d, p)
        p += 100
        m = dict(name=wstr(d, nameo), mmtr=wstr(d, mmo), tex=[], params=[])
        for i in range(tcount):
            to, h, ah, po = struct.unpack_from('<QIIQ', d, tho + 32 * i)
            m['tex'].append((wstr(d, to), wstr(d, po)))
        for i in range(pcount):
            no, h, ah, rel, cc, ex = struct.unpack_from('<QIIihh', d, pho + 24 * i)
            off = pvo + rel
            vals = struct.unpack_from(f'<{cc}f', d, off)
            m['params'].append((wstr(d, no), cc, vals, off))
        mats.append(m)
    return mats


if __name__ == '__main__':
    for f in sys.argv[1:]:
        for m in read(open(f, 'rb').read()):
            print('==', f.split('/')[-1], m['name'], m['mmtr'])
            for t in m['tex']:
                print('   T', t)
            for n, cc, v, o in m['params']:
                if cc == 4:
                    print('   P', n, [round(x, 3) for x in v])
