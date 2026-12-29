"""Purple/pink hellfire: recoloured copies of Ajarakan's shell effects for Magnamalo.

Copies the chain  shell OEM -> effect provider -> efx (spin explosion 340, warning sign 310, dig-up 360,
flying orbs 300/302/308 lava rock and 326 rolling meteor)
-> the materials / decal prefabs / textures that carry baked orange, into Em1089 / em1089 paths, shifts every
fire-coloured value from orange to Magnamalo's Rise palette, and re-points each copy at the recoloured copies.

Every new path has the same length as the one it replaces, so references are patched in place
(UTF-16 strings in pfb / efx / mdf2) without touching any size or offset field.

What gets recoloured
  efx      via.Color fields of Type*/PtColor/RgbCommon/RgbWater/ShaderSettings attributes, decal colours in
           PtBehavior variables, PtColorClip and *MaterialClip colour curves, material-parameter overrides
           (EmissiveParam etc.), colour expression parameters, and the same inside embedded emitters (PlayEmitter)
  mdf2     float4 colour params (EmissiveParam ...)
  tex      textures with baked colour (lava decal, lava emissive, rock albedo), re-written as RGBA8 with mips

Usage: python3 build_hellfire_vfx.py [SRC_NATIVES_STM] [OUT_NATIVES_STM]
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, re, glob, struct, colorsys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import efxwalk, mdfpeek, texio, mmh3
from PIL import Image

SRC = sys.argv[1] if len(sys.argv) > 1 else f'{PORT_ROOT}/input/vfx/ajavfx/natives/stm'
OUT = sys.argv[2] if len(sys.argv) > 2 else f'{PORT_ROOT}/out/MagnamaloPort/natives/STM'

# ------------------------------------------------------------------ palette
# Fire hues (-35..75 deg, i.e. crimson .. yellow) are mapped onto Magnamalo's hellfire band:
# dark reds -> deep violet, orange -> magenta-purple, yellow-white cores -> hot pink.
FIRE_LO, FIRE_HI = -35.0, 75.0
OUT_LO, OUT_HI = 262.0, 330.0
MIN_SAT = 0.10          # greys / whites / blacks are left alone
SAT_GAIN = 1.0
LUMA_KEEP = 1.0         # 0..1: how much of the original brightness to restore by mixing toward white
                        # (purple is darker than orange at the same channel max; this turns hot
                        #  yellow/orange cores into pink-white instead of flat magenta)


def map_hue(h):
    """h in degrees [0,360). Returns new hue or None when outside the fire band."""
    hh = h - 360.0 if h > 180.0 + FIRE_HI else h
    if hh < FIRE_LO or hh > FIRE_HI:
        return None
    return OUT_LO + (hh - FIRE_LO) * (OUT_HI - OUT_LO) / (FIRE_HI - FIRE_LO)


def shift_rgb(r, g, b):
    """Floats (any scale >= 0). Returns recoloured floats with the same max (HSV value)."""
    m = max(r, g, b)
    if m <= 0:
        return r, g, b
    h, s, v = colorsys.rgb_to_hsv(r / m, g / m, b / m)
    if s < MIN_SAT:
        return r, g, b
    nh = map_hue(h * 360.0)
    if nh is None:
        return r, g, b
    nr, ng, nb = colorsys.hsv_to_rgb((nh % 360.0) / 360.0, min(1.0, s * SAT_GAIN), v)
    nr, ng, nb = _keep_luma((r / m, g / m, b / m), (nr, ng, nb))
    return nr * m, ng * m, nb * m


def _luma(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def _keep_luma(old, new):
    lo, ln = _luma(old), _luma(new)
    if ln >= lo or LUMA_KEEP <= 0:
        return new
    top = max(new)
    lw = _luma((top, top, top))
    if lw <= ln:
        return new
    t = min(1.0, LUMA_KEEP * (lo - ln) / (lw - ln))
    return tuple(c + t * (top - c) for c in new)


def shift_bytes(c):
    r, g, b = shift_rgb(*(x / 255.0 for x in c[:3]))
    return bytes(max(0, min(255, int(round(x * 255.0)))) for x in (r, g, b)) + bytes(c[3:4])


def shift_image(im):
    a = np.asarray(im.convert('RGBA')).astype(np.float32) / 255.0
    rgb = a[..., :3]
    mx = rgb.max(-1); mn = rgb.min(-1)
    d = mx - mn
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dd = np.maximum(d, 1e-6)
    h = np.where(mx == r, ((g - b) / dd) % 6, np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4)) * 60.0
    hh = np.where(h > 180.0 + FIRE_HI, h - 360.0, h)
    inband = (hh >= FIRE_LO) & (hh <= FIRE_HI) & (s >= MIN_SAT)
    # feather the saturation threshold so near-grey pixels blend smoothly
    wgt = np.clip((s - MIN_SAT * 0.5) / (MIN_SAT * 0.5), 0, 1) * inband
    nh = (OUT_LO + (hh - FIRE_LO) * (OUT_HI - OUT_LO) / (FIRE_HI - FIRE_LO)) % 360.0
    c = mx * s
    x = c * (1 - np.abs((nh / 60.0) % 2 - 1))
    m = mx - c
    seg = (nh // 60).astype(int) % 6
    zeros = np.zeros_like(c)
    R = np.choose(seg, [c, x, zeros, zeros, x, c]); G = np.choose(seg, [x, c, c, x, zeros, zeros])
    B = np.choose(seg, [zeros, zeros, x, c, c, x])
    new = np.stack([R + m, G + m, B + m], -1)
    lum = lambda c: 0.299 * c[..., 0] + 0.587 * c[..., 1] + 0.114 * c[..., 2]
    lo, ln = lum(rgb), lum(new)
    top = new.max(-1)
    t = np.clip(LUMA_KEEP * (lo - ln) / np.maximum(top - ln, 1e-6), 0, 1) * (lo > ln)
    new = new + t[..., None] * (top[..., None] - new)
    out = rgb * (1 - wgt[..., None]) + new * wgt[..., None]
    a[..., :3] = out
    return Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), 'RGBA')


# ------------------------------------------------------------------ path plan (all replacements keep length)
OEM_OLD = 'GameDesign/Enemy/Em0159/00/Shell/em0159_00_ShellOEM.pfb'
OEM_NEW = 'GameDesign/Enemy/Em1089/00/Shell/em1089_00_ShellOEM.pfb'
REMAP = {
    OEM_OLD: OEM_NEW,
    'Art/VFX/EffectProvider/Enemy/em0159/epvr_em0159.pfb': 'Art/VFX/EffectProvider/Enemy/em1089/epvr_em1089.pfb',
    'Art/VFX/EffectEditor/Enemy/em0159/11_em0159_00_340.efx': 'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_340.efx',
    'Art/VFX/EffectEditor/Enemy/em0159/11_em0159_00_310.efx': 'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_310.efx',
    'Art/VFX/EffectEditor/Enemy/em0159/11_em0159_00_360.efx': 'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_360.efx',
    # 0.11.9 in-flight orbs: lava rock (parabolaexplosionrock: 300 smoke trail, 302 rock + glow + sparks, 308 burst)
    # and rolling meteor (meteorattackrolling: 326 glow + smoke + embers)
    'Art/VFX/EffectEditor/Enemy/em0159/11_em0159_00_300.efx': 'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_300.efx',
    'Art/VFX/EffectEditor/Enemy/em0159/11_em0159_00_302.efx': 'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_302.efx',
    'Art/VFX/EffectEditor/Enemy/em0159/11_em0159_00_308.efx': 'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_308.efx',
    'Art/VFX/EffectEditor/Enemy/em0159/11_em0159_00_326.efx': 'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_326.efx',
    'Art/VFX/Mesh/Enemy/em0159/11_em0159_00_000.mdf2': 'Art/VFX/Mesh/Enemy/em1089/11_em1089_00_000.mdf2',
    'Art/VFX/Decal/EM/em0159/11_em0159_00_000_lava.pfb': 'Art/VFX/Decal/EM/em1089/11_em1089_00_000_lava.pfb',
    'Art/VFX/Decal/EM/em0159/11_em0159_00_000_lava.mdf2': 'Art/VFX/Decal/EM/em1089/11_em1089_00_000_lava.mdf2',
    'Art/VFX/Decal/EM/em0159/11_em0159_00_000_lava_ALB.tex': 'Art/VFX/Decal/EM/em1089/11_em1089_00_000_lava_ALB.tex',
    'Art/VFX/Mesh/Enemy/em0001/11_em0001_00_LavaRock.mdf2': 'Art/VFX/Mesh/Enemy/em1089/11_em1089_00_LavaRock.mdf2',
    'Art/VFX/Mesh/Enemy/em0001/11_em0001_00_Lava_ALBA.tex': 'Art/VFX/Mesh/Enemy/em1089/11_em1089_00_Lava_ALBA.tex',
    'Art/VFX/Mesh/Enemy/em0159/11_em0159_00_000_ALBD.tex': 'Art/VFX/Mesh/Enemy/em1089/11_em1089_00_000_ALBD.tex',
    'Art/VFX/Mesh/Common/Billboard/liquid_B/11_liquid_B_02.mdf2': 'Art/VFX/Mesh/EM1089/Billboard/liquid_B/11_liquid_B_02.mdf2',
}
for a, b in REMAP.items():
    assert len(a) == len(b), (a, b)

COLOR_PARAM_HINTS = ('Color', 'Emissive')
report = []


def src_file(path, streaming=False):
    pl = path.lower()
    c = sorted(glob.glob(os.path.join(SRC, ('streaming/' if streaming else '') + pl + '.*')))
    return c[0] if c else None


def out_file(newpath, src):
    ext = src[src.index('.', src.rindex('/')):]          # keep ".pfb.18" etc.
    ext = ext[ext.index('.', 1):] if ext.count('.') > 1 else ext
    p = os.path.join(OUT, newpath + ext)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def repoint(d):
    """Replace every remapped path (UTF-16LE, case-insensitive) in-place."""
    d = bytearray(d)
    low = bytes(d).lower()
    n = 0
    for a, b in REMAP.items():
        ea = a.lower().encode('utf-16-le'); eb = b.encode('utf-16-le')
        i = low.find(ea)
        while i >= 0:
            if i % 2 == 0 or True:
                d[i:i + len(eb)] = eb; n += 1
            i = low.find(ea, i + 2)
    return bytes(d), n


# ------------------------------------------------------------------ efx recolour
def all_param_names():
    names = set()
    for f in glob.glob(os.path.join(SRC, '**/*.mdf2.*'), recursive=True):
        try:
            for m in mdfpeek.read(open(f, 'rb').read()):
                for n, cc, v, o in m['params']:
                    if cc == 4 and any(k in n for k in COLOR_PARAM_HINTS):
                        names.add(n)
        except Exception:
            pass
    return {mmh3.hash(n.encode(), 0xffffffff, signed=False): n for n in names}


COLOR_HASH = None
EXTRA_OFFS = {'RgbWater': (0, 12), 'TypeRibbonLengthMaterial': (4, 8)}


def recolor_color_at(d, off, tag):
    old = bytes(d[off:off + 4]); new = shift_bytes(old)
    if new != old:
        d[off:off + 4] = new
        report.append((tag, tuple(old), tuple(new)))


def recolor_float3_at(d, off, tag):
    r, g, b = struct.unpack_from('<3f', d, off)
    nr, ng, nb = shift_rgb(r, g, b)
    if (nr, ng, nb) != (r, g, b):
        struct.pack_into('<3f', d, off, nr, ng, nb)
        report.append((tag, (round(r, 3), round(g, 3), round(b, 3)), (round(nr, 3), round(ng, 3), round(nb, 3))))


def recolor_clip(d, clips_at, frames_at, chans, nframes_per_clip, vt, tag):
    """chans: list of channel index (0=R,1=G,2=B,3=A) per clip, in clip order. Int clips are 0..255."""
    if not all(c in chans for c in (0, 1, 2)):
        return
    starts = []
    k = 0
    for fc in nframes_per_clip:
        starts.append(k); k += fc
    ci = {c: i for i, c in enumerate(chans)}
    n = nframes_per_clip[ci[0]]
    if not (n == nframes_per_clip[ci[1]] == nframes_per_clip[ci[2]]):
        return
    for j in range(n):
        offs = [frames_at + 12 * (starts[ci[c]] + j) for c in (0, 1, 2)]
        times = [struct.unpack_from('<f', d, o)[0] for o in offs]
        if max(times) - min(times) > 1e-3:
            return
    for j in range(n):
        offs = [frames_at + 12 * (starts[ci[c]] + j) + 8 for c in (0, 1, 2)]
        if vt[ci[0]] == 3:
            vals = [struct.unpack_from('<i', d, o)[0] / 255.0 for o in offs]
            new = shift_rgb(*vals)
            for o, v in zip(offs, new):
                struct.pack_into('<i', d, o, max(0, min(255, int(round(v * 255)))))
        else:
            vals = [struct.unpack_from('<f', d, o)[0] for o in offs]
            new = shift_rgb(*vals)
            for o, v in zip(offs, new):
                struct.pack_into('<f', d, o, v)
        if tuple(new) != tuple(vals):
            report.append((tag, tuple(round(v, 3) for v in vals), tuple(round(v, 3) for v in new)))


def recolor_efx(d, base=0, label=''):
    w = efxwalk.walk(d, base)
    for n, p in w['expr']:
        typ = struct.unpack_from('<I', d, p + 8)[0]
        if typ == 1:
            recolor_color_at(d, p + 12, f'{label}expr:{n}')
    for owner, L in w['entries'] + w['actions']:
        for a in L:
            tag = f'{label}{owner}/{a.name}'
            for o in efxwalk.COLOR_OFFS.get(a.name, ()) + EXTRA_OFFS.get(a.name, ()):
                if o + 4 <= a.size:
                    recolor_color_at(d, a.start + o, tag)
            if a.name == 'PtBehavior':
                for cls, nm, dt, v, sz in efxwalk.behavior_vars(d, a):
                    if dt == 15:
                        recolor_color_at(d, v, f'{tag}.{nm}')
            if a.name == 'PtColorClip':
                bits = struct.unpack_from('<I', d, a.start)[0]
                lt, dur, nc, nf, ni, cs, fs, isz = struct.unpack_from('<ifiiiiii', d, a.start + 8)
                clips = [struct.unpack_from('<ii', d, a.start + 40 + 8 * i) for i in range(nc)]
                chans = [c for c in range(4) if bits >> c & 1]
                recolor_clip(d, None, a.start + 40 + cs, chans, [c[0] for c in clips], [c[1] for c in clips], tag)
            if a.name.endswith('MaterialClip') or a.name == 'TypeMeshClip':
                b0 = a.start
                lt, dur, nc, nf, ni, cs, fs, isz, npr, nidx = struct.unpack_from('<ifiiiiiiii', d, b0 + 8)
                p = b0 + 48
                clips = [struct.unpack_from('<ii', d, p + 8 * i) for i in range(nc)]
                frames_at = p + cs
                props_at = frames_at + fs + isz
                props = [struct.unpack_from('<Iiii', d, props_at + 16 * i) for i in range(npr)]
                if npr == nc:
                    groups = {}
                    for i, (h, ch, u2, u3) in enumerate(props):
                        groups.setdefault(h, []).append((i, ch))
                    for h, lst in groups.items():
                        if h not in COLOR_HASH:
                            continue
                        idxs = [i for i, ch in lst]
                        if idxs != list(range(idxs[0], idxs[0] + len(idxs))):
                            continue
                        first = sum(clips[i][0] for i in range(idxs[0]))
                        recolor_clip(d, None, frames_at + 12 * first, [ch for i, ch in lst],
                                     [clips[i][0] for i in idxs], [clips[i][1] for i in idxs], f'{tag}.{COLOR_HASH[h]}')
            if a.name.startswith('Type') or a.name.endswith('Material'):
                body = bytes(d[a.start:a.start + a.size])
                for i in range(0, len(body) - 31):
                    h = struct.unpack_from('<I', body, i)[0]
                    if h in COLOR_HASH:
                        idx, cnt, typ, fl = struct.unpack_from('<iHHi', body, i + 4)
                        if cnt == 4 and typ == 1:
                            recolor_float3_at(d, a.start + i + 16, f'{tag}.{COLOR_HASH[h]}')
            if a.name == 'PlayEmitter':
                body = bytes(d[a.start:a.start + a.size])
                j = body.find(b'efxr')
                if j >= 0:
                    recolor_efx(d, a.start + j, label=f'{label}{owner}>')


# ------------------------------------------------------------------ textures
def write_tex_rgba(path, im, src_flags, hdr_tail):
    w, h = im.size
    mips = []
    cur = im
    while True:
        mips.append(cur)
        if cur.size == (1, 1):
            break
        cur = cur.resize((max(1, cur.size[0] // 2), max(1, cur.size[1] // 2)), Image.LANCZOS)
    n = len(mips)
    flags = src_flags & ~(1 | 0x2000 | 0x4000 | 0x8000)
    hdr = struct.pack('<IiHHHBBiiII', 0x00584554, 241106027, w, h, 1, 1, 16 * n, 29, -1, 0, flags) + hdr_tail
    table_at = 40 + 16 * n
    data = []
    sizes = []
    for m in mips:
        raw = m.tobytes()
        if raw[:2] == b'\x04\xfb':
            raw = b'\x05' + raw[1:]
        data.append(raw); sizes.append(len(raw))
    mh = b''; ct = b''; acc = 0
    for m, s in zip(mips, sizes):
        mh += struct.pack('<qii', table_at + acc, m.size[0] * 4, s)
        ct += struct.pack('<ii', s, acc)
        acc += s
    blob = hdr + mh + ct + b''.join(data)
    open(path, 'wb').write(blob)
    return len(blob)


def build_tex(old, new):
    s = src_file(old, streaming=True) or src_file(old)
    base = src_file(old)
    im, t = texio.decode(s, 0)
    hdr = open(s, 'rb').read()
    flags = struct.unpack_from('<I', hdr, 28)[0]
    out = shift_image(im)
    dst = out_file(new, base or s)
    n = write_tex_rgba(dst, out, flags, hdr[32:40])
    # preview
    pv = Image.new('RGB', (512, 256))
    pv.paste(im.convert('RGB').resize((256, 256)), (0, 0)); pv.paste(out.convert('RGB').resize((256, 256)), (256, 0))
    os.makedirs(f'{PORT_ROOT}/out/hellfire_preview', exist_ok=True)
    pv.save(f'{PORT_ROOT}/out/hellfire_preview/' + os.path.basename(new) + '.png')
    return dst, im.size, n


# ------------------------------------------------------------------ main
def main():
    global COLOR_HASH
    COLOR_HASH = all_param_names()
    done = []
    for old, new in REMAP.items():
        if old.endswith('.tex'):
            dst, size, n = build_tex(old, new)
            done.append((new, f'tex {size[0]}x{size[1]} RGBA8 {n // 1024} KB'))
            continue
        s = src_file(old)
        assert s, old
        d = bytearray(open(s, 'rb').read())
        before = len(report)
        if old.endswith('.efx'):
            recolor_efx(d)
        elif old.endswith('.mdf2'):
            for m in mdfpeek.read(bytes(d)):
                for name, cc, v, off in m['params']:
                    if cc == 4 and any(k in name for k in COLOR_PARAM_HINTS):
                        recolor_float3_at(d, off, f'{os.path.basename(new)}.{name}')
        d2, nrep = repoint(bytes(d))
        assert len(d2) == len(d)
        dst = out_file(new, s)
        open(dst, 'wb').write(d2)
        done.append((new, f'{len(report) - before} colours, {nrep} paths'))
    for p, s in done:
        print(f'  {p}: {s}')
    with open(f'{PORT_ROOT}/out/hellfire_preview/recolour_report.txt', 'w') as f:
        for tag, a, b in report:
            f.write(f'{tag}: {a} -> {b}\n')
    print(len(report), 'values recoloured')


if __name__ == '__main__':
    main()
