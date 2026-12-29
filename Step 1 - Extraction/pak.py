"""Minimal RE Engine PAK (KPKA v4) reader: list entries, sniff magic, optionally extract."""
import struct, sys, os, zlib, json
import zstandard

def read_pak(path):
    f = open(path, 'rb')
    magic, major, minor, feature, count, fp = struct.unpack('<4sBBHII', f.read(16))
    hdr = dict(magic=magic, major=major, minor=minor, feature=feature, count=count, fingerprint=fp)
    if feature & 0x8:
        raise SystemExit(f'entry table encrypted: {hdr}')
    entries = []
    for i in range(count):
        hl, hu, off, csz, usz, attr, chk = struct.unpack('<IIQQQQQ', f.read(48))
        entries.append(dict(i=i, hash=(hu << 32) | hl, hl=hl, hu=hu, off=off, csz=csz, usz=usz, attr=attr))
    return f, hdr, entries

def data(f, e):
    f.seek(e['off'])
    raw = f.read(e['csz'])
    comp = e['attr'] & 0xF
    if comp == 1:
        return zlib.decompress(raw, -15)
    if comp == 2:
        return zstandard.ZstdDecompressor().decompress(raw, max_output_size=e['usz'])
    return raw

if __name__ == '__main__':
    f, hdr, es = read_pak(sys.argv[1])
    print(hdr)
    out = []
    for e in es:
        d = data(f, e)
        e['magic'] = d[:4].hex()
        e['magic_s'] = ''.join(chr(c) if 32 <= c < 127 else '.' for c in d[:8])
        out.append(e)
    json.dump(out, open(sys.argv[2], 'w'))
    print(len(out), 'entries')
