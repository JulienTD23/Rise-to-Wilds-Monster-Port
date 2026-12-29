"""Minimal Wwise bank / AKPK package reader."""
import struct

def chunks(b):
    o, out = 0, {}
    while o + 8 <= len(b):
        tag = b[o:o + 4].decode('latin1'); sz = struct.unpack_from('<I', b, o + 4)[0]
        out[tag] = (o + 8, sz); o += 8 + sz
    return out

def didx(b):
    c = chunks(b)
    if 'DIDX' not in c: return []
    o, sz = c['DIDX']; d0 = c['DATA'][0] if 'DATA' in c else 0
    return [dict(zip(('id', 'off', 'size'), struct.unpack_from('<III', b, o + i * 12))) | {'abs': d0 + struct.unpack_from('<I', b, o + i * 12 + 4)[0]}
            for i in range(sz // 12)]

def hirc(b):
    c = chunks(b); o, sz = c['HIRC']; n = struct.unpack_from('<I', b, o)[0]; p = o + 4; out = []
    for _ in range(n):
        t = b[p]; s, oid = struct.unpack_from('<II', b, p + 1)
        out.append({'type': t, 'id': oid, 'off': p, 'size': s, 'body': p + 9, 'end': p + 5 + s}); p += 5 + s
    return out

def akpk(b):
    """Return list of (id, offset, size, lang) for sound-bank and stream entries."""
    assert b[:4] == b'AKPK'
    hsz, flag, lang_sz, bnk_sz, stm_sz = struct.unpack_from('<IIIII', b, 4)
    p = 28 + lang_sz
    out = []
    def table(p, size, wide):
        n = struct.unpack_from('<I', b, p)[0]; q = p + 4; res = []
        for _ in range(n):
            if wide:
                fid, blk, sz, off, lang = struct.unpack_from('<QIIII', b, q); q += 24
            else:
                fid, blk, sz, off, lang = struct.unpack_from('<IIIII', b, q); q += 20
            res.append({'id': fid, 'size': sz, 'off': off * (blk if blk > 1 else 1), 'lang': lang})
        return res
    banks = table(p, bnk_sz, False); p += bnk_sz
    streams = table(p, stm_sz, False); p += stm_sz
    return banks, streams

def wem_info(w):
    if w[:4] != b'RIFF': return 'not RIFF'
    o = 12
    while o + 8 <= len(w):
        tag = w[o:o + 4]; sz = struct.unpack_from('<I', w, o + 4)[0]
        if tag == b'fmt ':
            fmt, ch, rate = struct.unpack_from('<HHI', w, o + 8)
            return f'fmt 0x{fmt:04x} ch {ch} rate {rate}'
        o += 8 + sz + (sz & 1)
    return '?'
