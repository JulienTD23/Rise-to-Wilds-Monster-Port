"""Generate Magnamalo's host files (identity EM0152_00_1) from Doshaguma's, by same-length UTF-16
string replacement, so no byte moves and every untouched field stays exactly as the game wrote it.
(The same trick the Rajang port uses for its Em0022_00_1 prefab.)
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import os, re, shutil, sys

W = f'{PORT_ROOT}/input/wilds/natives/stm/gamedesign'
OUT = f'{PORT_ROOT}/out/MagnamaloPort/natives/STM/GameDesign'
# placeholder reward table (templates/ next to this script): no items, valid layout
REWARD_TPL = f'{SCRIPT_DIR}/templates/reward_placeholder.user.3'

def u16(s):
    return s.encode('utf-16-le')

def swap(src, dst, pairs, exact=()):
    """pairs: substring replacements (same length). exact: whole-string replacements (string + null)."""
    b = bytearray(open(src, 'rb').read())
    counts = {}
    for old, new in pairs:
        assert len(old) == len(new), (old, new)
        o, n = u16(old), u16(new); c = 0; i = b.find(o)
        while i >= 0:
            b[i:i + len(o)] = n; c += 1; i = b.find(o, i + len(o))
        counts[old] = c
    for old, new in exact:
        assert len(old) == len(new), (old, new)
        o, n = u16(old) + b'\0\0', u16(new) + b'\0\0'; c = 0; i = b.find(o)
        while i >= 0:
            if i >= 4 and int.from_bytes(b[i - 4:i], 'little') == len(old) + 1:   # RSZ length-prefixed string
                b[i:i + len(o)] = n; c += 1
            i = b.find(o, i + len(o))
        counts['=' + old] = c
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(bytes(b))
    left = [s for s in re.findall(rb'((?:[\x20-\x7e]\x00){4,})\x00\x00', bytes(b))]
    return counts, [x.decode('utf-16-le') for x in left]

CHAR_PAIRS = [
    ('Art/Model/Character/ch90/152/0000/ch90_152_0000.mesh', 'Art/Model/Character/ch90/089/0000/ch90_089_0000.mesh'),
    ('Art/Model/Character/ch90/152/0000/ch90_152_0000.mdf2', 'Art/Model/Character/ch90/089/0000/ch90_089_0000.mdf2'),
    ('GameDesign/Enemy/Em0152/00/Collision/Collider/Em0152_00_Attack.rcol', 'GameDesign/Enemy/Em1089/00/Collision/Collider/Em1089_00_Attack.rcol'),
    ('GameDesign/Enemy/Em0152/00/Collision/Collider/Em0152_00_Body.rcol', 'GameDesign/Enemy/Em1089/00/Collision/Collider/Em1089_00_Body.rcol'),
    ('GameDesign/Enemy/Em0152/00/Collision/Collider/Em0152_00_Sensor.rcol', 'GameDesign/Enemy/Em1089/00/Collision/Collider/Em1089_00_Sensor.rcol'),
    ('GameDesign/Enemy/Em0152/00/Data/Em0152_00_CharacterParamPack.user', 'GameDesign/Enemy/Em1089/00/Data/Em1089_00_CharacterParamPack.user'),
    ('Motion/Enemy/em0152/00/em0152_00.motbank', 'Motion/Enemy/em1089/00/em1089_00.motbank'),
]

JOBS = [
    ('enemy/_prefab/character/em0152_00_0.pfb.18', 'Enemy/_Prefab/Character/Em0152_00_1.pfb.18', CHAR_PAIRS, [('Em0152_00_0', 'Em0152_00_1')]),
    ('enemy/_prefab/package/em0152_00_0_pkg.pfb.18', 'Enemy/_Prefab/Package/Em0152_00_1_pkg.pfb.18',
     [('Package/Em0152_00_0_pkg.user', 'Package/Em0152_00_1_pkg.user')], [('Em0152_00_0_pkg', 'Em0152_00_1_pkg')]),
    ('enemy/package/em0152_00_0_pkg.user.3', 'Enemy/Package/Em0152_00_1_pkg.user.3',
     [('_Prefab/Character/Em0152_00_0.pfb', '_Prefab/Character/Em0152_00_1.pfb')], []),
    ('enemy/_prefab/stageresident/em0152_00_0_stageresidentholder.pfb.18', 'Enemy/_Prefab/StageResident/Em0152_00_1_StageResidentHolder.pfb.18',
     [('Data/Em0152_00_0_StageResident.user', 'Data/Em0152_00_1_StageResident.user')],
     [('EM0152_00_0_StageResidentHolder', 'EM0152_00_1_StageResidentHolder')]),
    ('enemy/commondata/stageresident/data/em0152_00_0_stageresident.user.3', 'Enemy/CommonData/StageResident/Data/Em0152_00_1_StageResident.user.3', [], []),
    ('enemy/resident/em0152_00_0_resident.user.3', 'Enemy/Resident/Em0152_00_1_Resident.user.3',
     [('GameDesign/Enemy/Em0152/00/Data/Em0152_00_Param_Parts.user', 'GameDesign/Enemy/Em1089/00/Data/Em1089_00_Param_Parts.user')], []),
    ('enemy/em0152/00/data/em0152_00_characterparampack.user.3', 'Enemy/Em1089/00/Data/Em1089_00_CharacterParamPack.user.3', [], []),
]

def main():
    for src, dst, pairs, exact in JOBS:
        counts, strings = swap(f'{W}/{src}', f'{OUT}/{dst}', pairs, exact)
        miss = [k for k, v in counts.items() if v == 0]
        print(f'{dst}: {counts}' + (f'  MISSING {miss}' if miss else ''))
        assert not miss, f'no match for {miss} in {src}'
    dst = f'{OUT}/Common/Enemy/EM0152_00_1.user.3'
    os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy(REWARD_TPL, dst)
    print('Common/Enemy/EM0152_00_1.user.3: placeholder reward table')

if __name__ == '__main__':
    main()
