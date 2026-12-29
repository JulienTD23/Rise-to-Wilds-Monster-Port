"""Hellfire wisps from Mizutsune's Soulseer soulfire (0.12.2, reworked in 0.12.3).

Ajarakan's "ember" (meteorattackrolling, efx 326) is mostly a light. Mizutsune (em0082, Mizutsune_VFX.zip) has the
Soulseer eye soulfire: efx 11_em0082_00_051 (P_fire2 flame particles, ribbons, glow, light; EPVStandard ID 90 on
the Head joint in Mizutsune's provider).

0.12.2 re-pointed the Ember container itself, so the gas mines lost Ajarakan's ember. 0.12.3 keeps the ember and uses
three containers of the Ajarakan provider (copied as epvr_em1089) that none of our shells use instead. Each gets the
soulfire, with the provider element's own Scale and Color (alpha) set per use:

  tag                          efx                    scale  alpha  used for
  em0159_00_meteorattackshell  11_em1089_00_951 (purple)  1.00   255  flying hellfire bombs
  em0159_00_backtackleshell    11_em1089_00_951 (purple)  0.55   140  clad parts (purple)
  em0159_00_ceilingattackshell 11_em1089_00_952 (pink)    0.65   170  clad parts in Fury / the pink stage

951 = the soulfire recoloured from Soulseer blue onto hellfire purple (hue 170-255 -> 262-300 deg);
952 = the same onto hot pink (hue 170-255 -> 305-335 deg).
All paths keep their length, so everything is patched in place.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import os, sys, glob, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_hellfire_vfx as H
FIRE_MAP = H.map_hue          # the fire-band mapper, before the soulfire variants replace it

MIZ = sys.argv[1] if len(sys.argv) > 1 else f'{PORT_ROOT}/input/vfx/mizvfx/natives/stm'
OUT = sys.argv[2] if len(sys.argv) > 2 else f'{PORT_ROOT}/out/MagnamaloPort/natives/STM'
# the provider as build_hellfire_vfx left it (before any Mizutsune patch)
BASE_PROVIDER = f'{PORT_ROOT}/out/epvr_em1089_before_0122.pfb.18'
SRC_EFX = 'art/vfx/effecteditor/enemy/em0082/11_em0082_00_051.efx'
EFX = 'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_%s.efx'
AJA = 'Art/VFX/EffectEditor/Enemy/em0159/11_em0159_00_%s.efx'

BLUE_LO, BLUE_HI = 170.0, 255.0
# number -> (hue lo, hue hi, coat copy). 0.12.8: the coats get their own copies (953 purple, 954 pink) without the
# point light (EffectLight) and the screen distortion (dist): each coat keeps ~2 of these alive per part, and with
# four or five clad parts in Fury that was ten dynamic lights and ten distortion passes (user: big frame drop in Fury
# that stopped at the topple). The flying wisps keep 951 with its light.
VARIANTS = {'951': (262.0, 300.0, False), '952': (305.0, 335.0, False)}
# 0.12.17: 953/954 (the soulfire coats, option removed in 0.12.15) are now light-only flashes for the kinsect
# explosions: Nu Udra's point light (TypeNoDraw + via.effect.script.EffectLight5000lm) with every other entry silent,
# recoloured purple / pink and made brighter and wider (user: "brighter, like the coat's point light").
FLASH_VARIANTS = {'953': (262.0, 300.0), '954': (305.0, 335.0)}
FLASH_INTENSITY, FLASH_RANGE = 45.0, 14.0      # Nu Udra: 15, 8 m
STRIP = ('EffectLight', 'dist')
# Ajarakan container (its own efx number) -> (our efx, scale, alpha)
CONTAINERS = {'325': ('951', 1.00, 255), '370': ('953', 1.00, 255), '380': ('954', 1.00, 255),
              # 0.12.9 Nu Udra flame coats: Ajarakan's blazing back-tackle (321) and special-arts impact (315) containers,
              # unused by our shells (0.12.9: pink in SpecialArtsImpact 315, whose element layout matches); 321 is shared by several unused Ajarakan containers, all re-pointed
              '321': ('955', 0.45, 230), '315': ('956', 0.45, 230),
              # 0.12.10: the same flames with Nu Udra's point light kept (panel toggle): LandParadolaExpolosionRock 301
              # and NormalSpecialArtsBlazingSign 385, both single-element, standard layout, unused by our shells
              '301': ('957', 0.45, 230), '385': ('958', 0.45, 230),
              # 0.12.14: Rathalos fireballs for the flying hellfire bombs: BlazingDigUpSign (390) and the unnamed
              # single-element container of efx 350 (tag hash 2545551497), both unused by our shells
              '390': ('959', 0.55, 170), '350': ('960', 0.55, 170)}       # 0.12.30: alpha 255 -> 170, dimmer

# 0.12.14: Rathalos (em0002) breath fireball in flight, 11_em0002_00_100 (provider tag epve_em0002_breathshell):
# flame billboards, sparks, smoke, a red point light, a distortion. Its spawn-time radial blur and camera shake would
# fire on every bomb, so they are emptied. Fire band -> purple (959) / pink (960).
RATH = sys.argv[4] if len(sys.argv) > 4 else f'{PORT_ROOT}/input/vfx/grath/natives/stm'
RATH_SRC = 'art/vfx/effecteditor/enemy/em0002/11_em0002_00_100.efx'
# 0.12.30 (user: the fireball bombs glow too much): their red point light (Light_red) is silenced too
RATH_STRIP = ('camera shake', 'インパクトブラー', 'Light_red')
RATH_VARIANTS = {'959': (262.0, 300.0), '960': (305.0, 335.0)}

# 0.12.9: Nu Udra (em0158) enraged fire. 711 sits on single tentacle joints (12 copies on L/R_Multi*_Leg11/15) and
# has no mesh dependency: base flame ribbons, a chain ribbon trailing the joint, sparks, a fast-move puff.
# Removed: its point light, the GPU fluid particles (they feed Nu Udra's 2D fire simulation, efx 060) and the
# dripping flame (its collision spawns 712, a burning oil puddle). Fire band (-35..75 deg) -> purple / pink.
NUUDRA = sys.argv[3] if len(sys.argv) > 3 else f'{PORT_ROOT}/input/vfx/nuudra/natives/stm'
NU_SRC = 'art/vfx/effecteditor/enemy/em0158/11_em0158_00_711.efx'
NU_STRIP = ('炎ポイントライト1', '流体GPU（腕）', '炎タレ')
NU_VARIANTS = {'955': (262.0, 300.0, True), '956': (305.0, 335.0, True),     # no point light (default)
               '957': (262.0, 300.0, False), '958': (305.0, 335.0, False)}  # point light kept
NU_LIGHT = '炎ポイントライト1'


def strip_entries(d, strip=None):
    """Zero the Spawn counts of the named entries (light, distortion ...), so they emit nothing."""
    import efxwalk as W
    STRIP_ = strip or STRIP
    w = W.walk(bytes(d))
    done = []
    for name, attrs in w['entries']:
        if name in STRIP_:
            for a in attrs:
                if a.name == 'Spawn':
                    # 0.12.12: only the per-burst spawn count (ints 2-3) is zeroed. 0.12.8-0.12.11 zeroed the
                    # particle capacity too (ints 0-1); no vanilla effect has capacity 0 (8800 Spawn blocks checked,
                    # 12 have spawn count 0), and the game aborted with "Heap allocation failed" right as the
                    # coats were made (two user crashes, both just after the enrage roar clad the parts).
                    struct.pack_into('<2i', d, a.start + 8, 0, 0)
                    done.append(name)
    assert sorted(done) == sorted(STRIP_), done
    return done
SCALE_AT, COLOR_AT = 248, 248 + 120         # element Scale / Color, from the start of its Resources string
# 0.12.15: RelationType (S32) and IsLanding / IsUseTerrainNormal (bools), same base. The container 958 came with
# RelationType 1 and landing on: the pink lit flames ignored the shell's scale and stayed hanging where they were when
# the shell ended (user, after a gas break). The working purple 957 has 0 / off / off; coats and fireballs copy it.
REL_AT, LAND_AT = 160, 282
ATTACHED = ('321', '315', '301', '385', '390', '350', '370', '380')


def set_light_param(d, name, value):
    """EffectLight script parameter: ffff, u16 index, f32 value, u32 hash, then the name (one occurrence)."""
    n = name.encode() + b'\0'
    hits, i = [], d.find(n)
    while i >= 0:
        if not (65 <= d[i - 1] <= 90 or 97 <= d[i - 1] <= 122): hits.append(i)      # not the tail of e.g. UsingSameIntensity
        i = d.find(n, i + 1)
    assert len(hits) == 1, (name, hits)
    i = hits[0]
    v = i - 8
    assert d[v - 4:v - 2] == b'\xff\xff', (name, d[v - 8:i].hex())
    old = struct.unpack_from('<f', d, v)[0]
    struct.pack_into('<f', d, v, value)
    print(f'  {name}: {old} -> {value}')


def recolour(lo, hi):
    def m(h):
        if h < BLUE_LO or h > BLUE_HI:
            return None
        return lo + (h - BLUE_LO) * (hi - lo) / (BLUE_HI - BLUE_LO)
    return m


def main():
    H.COLOR_HASH = H.all_param_names()
    src = sorted(glob.glob(os.path.join(MIZ, SRC_EFX + '.*')))[0]
    ext = src[src.rindex('.efx') + 4:]
    for num, (lo, hi, coat) in VARIANTS.items():
        H.map_hue = recolour(lo, hi)
        d = bytearray(open(src, 'rb').read())
        before = len(H.report)
        H.recolor_efx(d)
        if coat:
            print('  stripped', strip_entries(d))
        dst = os.path.join(OUT, EFX % num + ext)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(bytes(d))
        a, b = H.report[before][1], H.report[before][2]
        print(f'wrote {os.path.basename(dst)}: {len(H.report) - before} colours, e.g. {a} -> {b}')
    fire_map = FIRE_MAP
    nsrc = sorted(glob.glob(os.path.join(NUUDRA, NU_SRC + '.*')))[0]
    for num, (lo, hi, nolight) in NU_VARIANTS.items():
        H.map_hue, H.OUT_LO, H.OUT_HI = fire_map, lo, hi
        d = bytearray(open(nsrc, 'rb').read())
        before = len(H.report)
        H.recolor_efx(d)
        print('  stripped', strip_entries(d, NU_STRIP if nolight else tuple(x for x in NU_STRIP if x != NU_LIGHT)))
        dst = os.path.join(OUT, EFX % num + nsrc[nsrc.rindex('.efx') + 4:])
        open(dst, 'wb').write(bytes(d))
        print(f'wrote {os.path.basename(dst)} (Nu Udra flame): {len(H.report) - before} colours')
    for num, (lo, hi) in FLASH_VARIANTS.items():
        H.map_hue, H.OUT_LO, H.OUT_HI = fire_map, lo, hi
        d = bytearray(open(nsrc, 'rb').read())
        H.recolor_efx(d)
        import efxwalk as W
        others = tuple(n for n, at in W.walk(bytes(d))['entries'] if n != NU_LIGHT and any(a.name == 'Spawn' for a in at))
        strip_entries(d, others)
        set_light_param(d, 'Intensity', FLASH_INTENSITY)
        set_light_param(d, 'ReferenceEffectiveRange', FLASH_RANGE)
        dst = os.path.join(OUT, EFX % num + nsrc[nsrc.rindex('.efx') + 4:])
        open(dst, 'wb').write(bytes(d))
        print(f'wrote {os.path.basename(dst)} (explosion flash, light only; silenced {len(others)} entries)')
    rsrc = sorted(glob.glob(os.path.join(RATH, RATH_SRC + '.*')))[0]
    for num, (lo, hi) in RATH_VARIANTS.items():
        H.map_hue, H.OUT_LO, H.OUT_HI = fire_map, lo, hi
        d = bytearray(open(rsrc, 'rb').read())
        before = len(H.report)
        H.recolor_efx(d)
        print('  stripped', strip_entries(d, RATH_STRIP))
        dst = os.path.join(OUT, EFX % num + rsrc[rsrc.rindex('.efx') + 4:])
        open(dst, 'wb').write(bytes(d))
        print(f'wrote {os.path.basename(dst)} (Rathalos fireball): {len(H.report) - before} colours, e.g. '
              f'{H.report[before][1]} -> {H.report[before][2]}' if len(H.report) > before else '')
    prov = glob.glob(os.path.join(OUT, 'Art/VFX/EffectProvider/Enemy/em1089/epvr_em1089.pfb.*'))[0]
    p = bytearray(open(BASE_PROVIDER, 'rb').read())
    for old, (new, scale, alpha) in CONTAINERS.items():
        o, n = (AJA % old).encode('utf-16-le'), (EFX % new).encode('utf-16-le')
        assert len(o) == len(n)
        hits = []
        i = p.find(o)
        while i >= 0:
            hits.append(i); i = p.find(o, i + 1)
        assert hits, old
        patched = 0
        for i in hits:
            sc, col = i + SCALE_AT, i + COLOR_AT
            v = struct.unpack_from('<4f', p, sc)
            if p[col:col + 4] == b'\xff\xff\xff\xff' and v[3] == 0.0 and 0.1 < v[0] < 5:
                struct.pack_into('<4f', p, sc, scale, scale, scale, 0.0)
                p[col + 3] = alpha
                if old in ATTACHED:
                    rel, land = struct.unpack_from('<i', p, i + REL_AT)[0], (p[i + LAND_AT], p[i + LAND_AT + 1])
                    struct.pack_into('<i', p, i + REL_AT, 0)
                    p[i + LAND_AT], p[i + LAND_AT + 1] = 0, 0
                    print(f'  container {old}: relation {rel} -> 0, landing {land} -> (0, 0)')
                patched += 1
            p[i:i + len(o)] = n
        assert patched == 1 or (old == '321' and patched >= 1), (old, patched)
        print(f'container {old} -> {new}: {len(hits)} reference(s), scale {scale}, alpha {alpha}')
    open(prov, 'wb').write(bytes(p))
    print('wrote', prov)


if __name__ == '__main__':
    main()
