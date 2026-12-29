"""Pure-Python GDeflate decoder (DirectStorage tile streams, as used by MH Wilds .tex mips).

Ported from the logic of NVIDIA libdeflate's gdeflate_decompress_template.h
(Apache-2.0 / MIT).  Slow but dependency-free; fine for a handful of textures.
"""
import struct

NUM = 32
TILE = 64 * 1024

LEN_BASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59,
            67, 83, 99, 115, 131, 163, 195, 227, 3]  # Deflate64: slot 28 = 3 + 16 extra bits
LEN_EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 16]
DIST_BASE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769,
             1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577, 32769, 49153]
DIST_EXTRA = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11,
              12, 12, 13, 13, 14, 14]
PRECODE_ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]


def build(lens):
    """Return (table, maxbits): table[reversed_code_padded] = (sym, len)."""
    maxb = max(lens) if any(lens) else 1
    bl_count = [0] * (maxb + 1)
    for l in lens:
        if l:
            bl_count[l] += 1
    code = 0
    next_code = [0] * (maxb + 2)
    for b in range(1, maxb + 1):
        code = (code + bl_count[b - 1]) << 1
        next_code[b] = code
    table = [None] * (1 << maxb)
    for sym, l in enumerate(lens):
        if not l:
            continue
        c = next_code[l]; next_code[l] += 1
        r = int(format(c, f'0{l}b')[::-1], 2)
        for fill in range(r, 1 << maxb, 1 << l):
            table[fill] = (sym, l)
    return table, maxb


class _S:
    __slots__ = ('buf', 'left', 'd', 'p', 'idx')

    def __init__(s, d, p):
        s.buf = [0] * NUM; s.left = [0] * NUM; s.d = d; s.p = p; s.idx = 0

    def ensure(s):
        i = s.idx
        if s.left[i] < 32:
            v = int.from_bytes(s.d[s.p:s.p + 4].ljust(4, b'\0'), 'little')
            s.buf[i] |= v << s.left[i]; s.p += 4; s.left[i] += 32

    def advance(s):
        s.ensure(); s.idx = (s.idx + 1) % NUM

    def pop(s, n):
        i = s.idx
        v = s.buf[i] & ((1 << n) - 1)
        s.buf[i] >>= n; s.left[i] -= n
        return v

    def sym(s, tab):
        t, mb = tab
        i = s.idx
        e = t[s.buf[i] & ((1 << mb) - 1)]
        if e is None:
            raise ValueError('bad huffman code')
        s.buf[i] >>= e[1]; s.left[i] -= e[1]
        return e[0]


STATIC = None
DEBUG = False
PARTIAL = None
LOG = None


def decompress_tile(d, out_size):
    global STATIC
    out = bytearray(out_size)
    o = 0
    s = _S(d, 0)
    for _ in range(NUM):
        s.advance()
    while True:
        s.idx = 0
        final = s.pop(1)
        btype = s.pop(2)
        if DEBUG: print('  block', btype, 'final', final, 'out', o, 'in', s.p)
        s.ensure()
        if btype == 2:
            nlit = s.pop(5) + 257; ndist = s.pop(5) + 1; npre = s.pop(4) + 4
            s.ensure()
            pl = [0] * 19
            for k in range(npre):
                pl[PRECODE_ORDER[k]] = s.pop(3)
                s.advance()
            pre = build(pl)
            s.idx = 0
            lens = []
            while len(lens) < nlit + ndist:
                ps = s.sym(pre)
                if ps < 16:
                    lens.append(ps)
                elif ps == 16:
                    lens += [lens[-1]] * (3 + s.pop(2))
                elif ps == 17:
                    lens += [0] * (3 + s.pop(3))
                else:
                    lens += [0] * (11 + s.pop(7))
                s.advance()
            lit = build(lens[:nlit]); dist = build(lens[nlit:nlit + ndist])
            if DEBUG:
                kr=lambda L: sum(2.0**-l for l in L if l)
                print('   nlit',nlit,'ndist',ndist,'npre',npre,'pre',pl,'kraft pre',kr(pl),'lit',kr(lens[:nlit]),'dist',kr(lens[nlit:nlit+ndist]),'len',len(lens))
        elif btype == 0:
            n = s.pop(16)
            for _ in range(n):
                out[o] = s.pop(8); o += 1
                s.advance()
            for _ in range(NUM):  # block_done: idle round (no copies pending)
                s.advance()
            if final:
                return bytes(out[:o])
            continue
        elif btype == 1:
            if STATIC is None:
                STATIC = (build([8] * 144 + [9] * 112 + [7] * 24 + [8] * 8), build([5] * 32))
            lit, dist = STATIC
        else:
            raise ValueError('bad block type')
        s.idx = 0
        pend = [None] * NUM  # deferred copy: (length, out_pos)

        def do_copy():
            ln, at = pend[s.idx]
            ds = s.sym(dist)
            off = DIST_BASE[ds] + (s.pop(DIST_EXTRA[ds]) if DIST_EXTRA[ds] else 0)
            src = at - off
            if LOG is not None: LOG.append(('copy', s.idx, at, ln, off, ds))
            if src < 0 and PARTIAL is not None:
                PARTIAL.append(bytes(out[:at]))
            if src < 0:
                raise ValueError(f'bad distance at={at} off={off} ds={ds} o={o} p={s.p}')
            for k in range(ln):
                out[at + k] = out[src + k]
            pend[s.idx] = None

        while True:
            if pend[s.idx] is None:
                sym = s.sym(lit)
                if sym < 256:
                    out[o] = sym; o += 1
                    s.advance(); continue
                if sym == 256:
                    break
                c = sym - 257
                ln = LEN_BASE[c] + (s.pop(LEN_EXTRA[c]) if LEN_EXTRA[c] else 0)
                pend[s.idx] = (ln, o)
                if LOG is not None: LOG.append(('len', s.idx, o, ln, sym))
                o += ln
            else:
                do_copy()
            s.advance()
        for _ in range(NUM):
            if pend[s.idx] is not None:
                do_copy()
            s.advance()
        if final:
            return bytes(out[:o])


def decompress(d):
    """Decode a full GDeflate tile stream (8-byte header + tile offsets + tiles)."""
    id_, magic, ntiles, bits = struct.unpack_from('<BBHI', d, 0)
    assert id_ == 4 and magic == 0xFB, 'not gdeflate'
    last = (bits >> 2) & 0x3FFFF
    offs = struct.unpack_from(f'<{ntiles}I', d, 8)
    base = 8 + 4 * ntiles
    out = bytearray()
    for t in range(ntiles):
        start = offs[t] if t > 0 else 0
        size = offs[t + 1] - start if t < ntiles - 1 else offs[0]
        want = TILE if (t < ntiles - 1 or last == 0) else last
        out += decompress_tile(d[base + start: base + start + size + 128], want)
    return bytes(out)
