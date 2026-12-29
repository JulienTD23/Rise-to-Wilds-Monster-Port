"""Last effect stage: the 0.12.59-0.12.65 effects, which were edited by hand and are re-applied from records.

  python apply_late_overlay.py RELEASE_ZIP [PORT_DIR]

Two parts, both checked before anything is written.

1. Recorded value edits (late_patches_0.12.6x.json), applied in place to files the VFX builders made:
     11_em1089_00_340 / 360 (Ajarakan spin explosion / dig-up copies): two 1-byte flags per file turned off
     11_em1089_00_959 / 960 (Rathalos fireball copies): three float curve keys 0.9 / 0.99 -> 1.0 and their flags off
     epvr_em1089.pfb: one element float 7.0 -> 0.0
   Each entry is [offset, bytes the builders write, bytes the release has]. A file whose bytes at an offset aren't
   the expected "before" bytes is refused (re-run the builders first). These were tuned in game; the release has them.

2. The Teostra effect layer, copied from the released mod (RELEASE_ZIP, e.g. MagnamaloWilds_install.zip):
     Art/VFX/EffectProvider/Enemy/em1089/epvr_em1089_ts.pfb        Teostra's provider (from the Ascendance beta's
                                                                    epvr_em0027_00, re-pathed and extended)
     Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_70[1-7], _799,  its powder / detonation / hot-air efx and the
       _collision                                                   collision effect
     vfx/efx/em/em1089/shared/...                                   9 shared enemy efx it calls (seal, camshake...)
     GameDesign/Enemy/Em1089/00/Shell/em1089_00_TeoOEM.pfb          the OEM the Teo* shells call (build_shells.py)
   They were hand-edited from Ascendance's Teostra effects, so they aren't rebuilt. They are game-derived files, so the toolkit doesn't ship them; this step takes them from your copy of
   the released mod.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, json, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PATCHES = os.path.join(HERE, 'late_patches_0.12.6x.json')
OVERLAY = ['Art/VFX/EffectProvider/Enemy/em1089/epvr_em1089_ts.pfb.18',
           *[f'Art/VFX/EffectEditor/Enemy/em1089/11_em1089_00_{n}.efx.5571972' for n in
             ('701', '702', '703', '704', '705', '706', '707', '799', 'collision')],
           'GameDesign/Enemy/Em1089/00/Shell/em1089_00_TeoOEM.pfb.18']
SHARED = 'vfx/efx/em/em1089/shared/'


def main(release_zip, port=f'{PORT_ROOT}/out/MagnamaloPort'):
    stm = os.path.join(port, 'natives', 'STM')
    # 1. value edits
    patches = json.load(open(PATCHES))
    staged = {}
    for rel, edits in patches.items():
        b = bytearray(open(os.path.join(stm, rel), 'rb').read())
        for off, old, new in edits:
            old, new = bytes.fromhex(old), bytes.fromhex(new)
            if b[off:off + len(new)] == new: continue                    # already applied
            assert b[off:off + len(old)] == old, f'{rel} @{off}: unexpected bytes {b[off:off + len(old)].hex()}'
            b[off:off + len(new)] = new
        staged[rel] = b
    for rel, b in staged.items():
        open(os.path.join(stm, rel), 'wb').write(b)
    print(f'value edits: {sum(len(v) for v in patches.values())} in {len(patches)} files')
    # 2. overlay from the release
    z = zipfile.ZipFile(release_zip)
    names = {n.split('natives/STM/', 1)[1]: n for n in z.namelist() if 'natives/STM/' in n and not n.endswith('/')}
    want = OVERLAY + [k for k in names if k.startswith(SHARED)]
    missing = [w for w in want if w not in names]
    assert not missing, f'not in {release_zip}: {missing}'
    for w in want:
        dst = os.path.join(stm, w)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with z.open(names[w]) as src, open(dst, 'wb') as out:
            out.write(src.read())
    print(f'overlay: {len(want)} files from {os.path.basename(release_zip)}')


if __name__ == '__main__':
    main(*sys.argv[1:3])
