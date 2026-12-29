"""Hellfire gas clouds from the Insect Glaive kinsect's blast dust (0.12.16).

The kinsect's blast powder (KinsectBlast_VFX.zip) is two shells, each with its own effect-param tag in
Art/VFX/EffectProvider/Weapon/it10/epvr_it10_shell.pfb:
  wp10DustExplode        tag 771152714   body loop (1, 12)        efx 11_it10_011  the hanging cloud
  wp10DustExplodeIgnite  tag 3030760366  body single (1, -136147582) efx 11_it10_012  the detonation
All four dust types (blast, heal, paralysis, poison) share those two efx. Each provider element picks its look with an
extern parameter COLOR (blast: ff4a00) and a GroupNameParameter (blast: Group_3); the efx colours are almost all
neutral and tinted by COLOR (only two spark colours sit in the fire band).

Here (paths keep their length, so everything is patched in place):
  * 11_it10_911 / 912: copies of 011 / 012, the two fire-band sparks moved to magenta (hue 275-318).
  * epvr_it10_mgdst.pfb: a copy of the provider with 011 -> 911, 012 -> 912; the blast elements get COLOR = hellfire
    purple, the paralysis elements (tags 332195413 cloud / 2608839763 ignite) become the pink ones: COLOR = hot pink
    and Group_2 -> Group_3 (the blast group). Every dust element is scaled to DUST_SCALE and attached (RelationType 0),
    so the shell's own scale (the runtime swell and size slider) carries through, as with the coats.
  * em1089_00_DustOEM.pfb: Wp10ShellOEM.pfb pointing at that provider; our dust shells call it.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import os, sys, glob, struct, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_hellfire_vfx as H

SRC = sys.argv[1] if len(sys.argv) > 1 else f'{PORT_ROOT}/input/vfx/kinsect/natives/stm'
OUT = sys.argv[2] if len(sys.argv) > 2 else f'{PORT_ROOT}/out/MagnamaloPort/natives/STM'
EFX_DIR = 'Art/VFX/EffectEditor/Weapon/it10/'
PROV_SRC = 'art/vfx/effectprovider/weapon/it10/epvr_it10_shell.pfb.18'
PROV_OUT = 'Art/VFX/EffectProvider/Weapon/it10/epvr_it10_mgdst.pfb.18'
OEM_SRC = 'gamedesign/player/actiondata/wp10/shell/_prefab/wp10shelloem.pfb.18'
OEM_OUT = 'GameDesign/Enemy/Em1089/00/Shell/em1089_00_DustOEM.pfb.18'
PURPLE, PINK = bytes((150, 40, 255, 255)), bytes((255, 70, 200, 255))
DUST_SCALE = 2.5          # the kinsect's cloud is hunter-sized; Rise's gas mine blast is 2.0 m x0.9
COPIES = {'011': '911', '012': '912'}

def al(x, a): return (x + a - 1) // a * a

def rel_offset(p, st, slen):
    """RelationType of an app.EPVExpertCommonData.Element whose Resources string starts at st (slen bytes incl. null)."""
    x = al(st + slen, 4) + 8                      # TriggerId, StopTriggerId
    x = al(x, 8) + 16 + 3                         # GUID, EffectCache, IgnoreEffectCache, AntiFlickerOffset
    x = al(x, 4); x += 4 + 4 * struct.unpack_from('<I', p, x)[0]      # GroupInfoList
    x += 4                                        # RenderOutputID
    for _ in range(2):                            # AssetGroupNameListLv0 / Lv1
        x = al(x, 4); x += 4 + 2 * struct.unpack_from('<I', p, x)[0]
    return al(x, 4) + 4                           # after ID

def hits(p, b):
    out, i = [], p.find(b)
    while i >= 0: out.append(i); i = p.find(b, i + 1)
    return out

def main():
    H.COLOR_HASH = H.all_param_names()
    H.OUT_LO, H.OUT_HI = 275.0, 318.0
    for a, b in COPIES.items():
        src = sorted(glob.glob(os.path.join(SRC, 'art/vfx/effecteditor/weapon/it10/11_it10_%s.efx.*' % a)))[0]
        d = bytearray(open(src, 'rb').read())
        before = len(H.report); H.recolor_efx(d)
        dst = os.path.join(OUT, EFX_DIR + '11_it10_%s.efx' % b + src[src.rindex('.efx') + 4:])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(bytes(d))
        print(f'wrote {os.path.basename(dst)}: {len(H.report) - before} colours', H.report[before:])

    p = bytearray(open(os.path.join(SRC, PROV_SRC), 'rb').read())
    # tint and group of the four elements we use (each extern COLOR / GroupName instance precedes its element)
    blast, para = hits(p, bytes.fromhex('ff4a00ff')), hits(p, bytes.fromhex('89ff4fff'))
    assert len(blast) == 2 and len(para) == 2, (blast, para)
    for i in blast: p[i:i + 4] = PURPLE
    for i in para: p[i:i + 4] = PINK
    g2 = hits(p, 'Group_2'.encode('utf-16le'))
    assert len(g2) == 2, g2
    for i in g2: p[i:i + 14] = 'Group_3'.encode('utf-16le')
    # the blast ignite has no group filter; the paralysis ignite's (now the pink one) is switched off to match
    assert p[g2[1] - 7] == 1 and struct.unpack_from('<I', p, g2[1] - 4)[0] == 8
    p[g2[1] - 7] = 0
    for a, b in COPIES.items():
        A = (EFX_DIR + '11_it10_%s.efx' % a).encode('utf-16le'); B = (EFX_DIR + '11_it10_%s.efx' % b).encode('utf-16le')
        n = len(hits(p, A)); assert n == 5, n          # header + 4 dust types
        p[:] = bytes(p).replace(A, B)
        for k, st in enumerate(hits(p, B)[1:]):         # the element copies (skip the header resource list)
            sc = p.find(struct.pack('<4f', 1, 1, 1, 0), st, st + 300)
            assert sc > 0, st
            struct.pack_into('<3f', p, sc, DUST_SCALE, DUST_SCALE, DUST_SCALE)
            r = rel_offset(p, st, len(B) + 2)
            old = struct.unpack_from('<i', p, r)[0]; assert old in (0, 1), old
            struct.pack_into('<i', p, r, 0)
            print(f'  {b} element {k}: scale {DUST_SCALE}, relation {old} -> 0')
    dst = os.path.join(OUT, PROV_OUT); os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(bytes(p)); print('wrote', PROV_OUT)

    o = open(os.path.join(SRC, OEM_SRC), 'rb').read()
    A = 'Art/VFX/EffectProvider/Weapon/it10/epvr_it10_shell.pfb'.encode('utf-16le')
    B = 'Art/VFX/EffectProvider/Weapon/it10/epvr_it10_mgdst.pfb'.encode('utf-16le')
    assert len(A) == len(B) and o.count(A) >= 1
    dst = os.path.join(OUT, OEM_OUT); os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(o.replace(A, B)); print('wrote', OEM_OUT)

if __name__ == '__main__':
    main()
