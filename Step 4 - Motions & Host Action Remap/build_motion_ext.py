"""Build em1089 MotionExtend/MotionConnect data so Doshaguma's native actions play Magnamalo motions.

Writes into out/MagnamaloPort/natives/STM/Motion/Enemy/em1089/00/:
  em1089_00_meb.user.3   MotionExtendBank: Doshaguma group IDs -> Magnamalo motions
  em1089_00_XX_mex.user.3 per-bank MotionExtend (motion -> group, L/R)
  em1089_00_mcb.user.3   MotionConnectBank
  em1089_00_XX_mct.user.3 per-bank MotionConnect (plain 10-frame blends, no redirects)
and patches Em1089_00_CharacterParamPack.user.3 to load the em1089 motbank/meb/mcb.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json, copy, glob, os
sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U
from reasy_env import read_file
from file_handlers.rsz.rsz_data_types import U32Data, U64Data, S32Data
from motion_groups_map import MAP, SKIP_BANKS

REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
DOSHA = f'{PORT_ROOT}/input/wilds/natives/stm/motion/enemy/em0152/00'
OUT = f'{PORT_ROOT}/out/MagnamaloPort/natives/STM/Motion/Enemy/em1089/00'
PACK = f'{PORT_ROOT}/out/MagnamaloPort/natives/STM/GameDesign/Enemy/Em1089/00/Data/Em1089_00_CharacterParamPack.user.3'
OUR_BANKS = [0, 2, 3, 4, 5, 9, 22, 35, 50]
SLOT_REMAP = {6: 22}          # Doshaguma's bank-6 slot carries our bank 22
LIST = lambda b: 'em1089_00_tree' if b == 50 else f'em1089_00_{b:02d}'
MEX_PATH = lambda b: f'Motion/Enemy/em1089/00/{LIST(b)}_mex.user'
MCT_PATH = lambda b: f'Motion/Enemy/em1089/00/{LIST(b)}_mct.user'


def our_motions():
    have = {}
    for b in OUR_BANKS:
        ml = read_file(open(f'{OUT}/{LIST(b)}.motlist.992', 'rb').read())
        have[b] = sorted({int(e.motion_id) for e in ml.entries})
    return have


def group_names():
    d = json.load(open(f'{PORT_ROOT}/out/motgrp_consts.json'))
    names = {}
    for b in (0, 2, 3, 4, 5, 6, 9, 'tree'):
        c = f'app.em0152_{b if b == "tree" else "%02d" % b}_MotGrp.SetID'
        for k, v in d.get(c, {}).items():
            names[(v >> 44, v & ((1 << 44) - 1))] = k
    return names


def u32_list(arr, values):
    proto = arr.values[0] if arr.values else U32Data(0, arr.orig_type if hasattr(arr, 'orig_type') else '')
    arr.values = []
    for v in values:
        x = copy.copy(proto); x.value = v; arr.values.append(x)


def build_meb(have, names, report):
    z = U.load(f'{DOSHA}/em0152_00_meb.user.3', REG)
    P = z.parsed_elements
    root = z.object_table[0]
    membership = {}           # (bank, mid) -> (full group id, LR)
    missing = []
    keep_tables = []
    for ref in P[root]['_GroupTable'].values:
        gb = P[ref.value]['GroupBankId'].value
        if gb in SKIP_BANKS:
            continue
        keep_tables.append(ref)
        for sref in P[ref.value]['GroupSet'].values:
            s = P[sref.value]; gid = s['GroupId'].value
            g = P[s['Group'].value]
            name = names.get((gb, gid))
            if name is None:
                first = g['LList'].values[0].value & 0xfff
                name = f'#{first}'
            key = (gb, name)
            if key not in MAP:
                missing.append(key); L, R = [(0, 3)], []
            else:
                L, R = MAP[key]
            for mb, mid in L + R:
                if mid not in have.get(mb, []):
                    raise SystemExit(f'{key}: Magnamalo motion ({mb},{mid}) is not in em1089 bank {mb}')
            u32_list(g['LList'], [(b << 12) | i for b, i in L])
            u32_list(g['RList'], [(b << 12) | i for b, i in R])
            full = (gb << 44) | gid
            for side, lst in ((0, L), (1, R)):
                for mot in lst:
                    membership.setdefault(mot, (full, side if R else -1))
            report.append((gb, name, L, R))
    P[root]['_GroupTable'].values = keep_tables
    # point SetData at our per-bank mex files
    for ref in P[root]['_MotionExtendList'].values:
        sd = P[ref.value]
        bank = SLOT_REMAP.get(sd['_BankID'].value, sd['_BankID'].value)
        sd['_BankID'].value = bank
        ud = z._rsz_userdata_dict[sd['_MotionExtend'].value]
        z._rsz_userdata_str_map[ud] = MEX_PATH(bank)
    for info, path in list(z._userdata_str_map.items()):
        b = os.path.basename(path).split('_mex')[0].split('_')[-1]
        bank = 50 if b == 'tree' else int(b)
        z._userdata_str_map[info] = MEX_PATH(SLOT_REMAP.get(bank, bank))
    open(f'{OUT}/em1089_00_meb.user.3', 'wb').write(z.build())
    return membership, missing


def build_mex(have, membership):
    for b in OUR_BANKS:
        tpl = U.load(f'{DOSHA}/em0152_00/em0152_00_mex.user.3', REG)   # commit() consumes the template
        root = tpl.object_table[0]
        entry = tpl.parsed_elements[root]['_DataList'].values[0].value
        G = U.Graph(tpl)
        kids = []
        for mid in have[b]:
            i = G.clone(entry, deep=True); f = G.fields(i)
            full, lr = membership.get((b, mid), (0, -1))
            f['_MotionID'].value = mid; f['_LR'].value = lr
            f['_BeginStance'].value = -1; f['_EndStance'].value = -1
            f['_MotionGroupSetID'].value = full.to_bytes(8, 'little') if isinstance(f['_MotionGroupSetID'].value, (bytes, bytearray)) else full
            kids.append(i)
        r = G.clone(root, deep=False)
        rf = G.fields(r)
        G.obj_list(r, '_DataList', kids)
        rf['_MotionBankID'].value = b; rf['_GroupBankID'].value = b
        rf['_MotionListName'].value = LIST(b)
        rf['_BaseMotionExtend'].value = 0
        open(f'{OUT}/{LIST(b)}_mex.user.3', 'wb').write(G.commit(r))


def build_mct(have):
    for b in OUR_BANKS:
        tpl = U.load(f'{DOSHA}/em0152_00/em0152_00_mct.user.3', REG)   # commit() consumes the template
        root = tpl.object_table[0]
        entry = tpl.parsed_elements[root]['_DataList'].values[0].value   # motion 1: 10-frame default blend
        f0 = tpl.parsed_elements[entry]
        assert not f0['_IsRedirect'].value and not f0['_LinkMotionList'].values
        G = U.Graph(tpl)
        kids = []
        for mid in have[b]:
            i = G.clone(entry, deep=True); G.fields(i)['_MotionID'].value = mid; kids.append(i)
        rf_t = tpl.parsed_elements[root]
        meb = G.add_userdata(rf_t['_MotionExtendBank'].value, 'Motion/Enemy/em1089/00/em1089_00_meb.user')
        addon = G.clone(rf_t['_AddOn'].value, deep=True)
        r = G.clone(root, deep=False)
        G.obj_list(r, '_DataList', kids)
        rf = G.fields(r)
        rf['_MotionExtendBank'].value = meb
        rf['_AddOn'].value = addon
        for k in ('_JointGroup', '_InheritMct'):
            assert rf[k].value == 0, k
        for info in list(tpl._userdata_str_map):
            tpl._userdata_str_map[info] = 'Motion/Enemy/em1089/00/em1089_00_meb.user'
        open(f'{OUT}/{LIST(b)}_mct.user.3', 'wb').write(G.commit(r))


def build_mcb():
    z = U.load(f'{DOSHA}/em0152_00_mcb.user.3', REG)
    P = z.parsed_elements; root = z.object_table[0]
    for ref in P[root]['_MotionConnectList'].values:
        sd = P[ref.value]
        bank = SLOT_REMAP.get(sd['_BankID'].value, sd['_BankID'].value)
        sd['_BankID'].value = bank
        z._rsz_userdata_str_map[z._rsz_userdata_dict[sd['_MotionConnect'].value]] = MCT_PATH(bank)
    for info, path in list(z._userdata_str_map.items()):
        b = os.path.basename(path).split('_mct')[0].split('_')[-1]
        bank = 50 if b == 'tree' else int(b)
        z._userdata_str_map[info] = MCT_PATH(SLOT_REMAP.get(bank, bank))
    open(f'{OUT}/em1089_00_mcb.user.3', 'wb').write(z.build())


def patch_pack():
    data = open(PACK, 'rb').read()
    swaps = [('Motion/Enemy/em0152/00/em0152_00.motbank', 'Motion/Enemy/em1089/00/em1089_00.motbank'),
             ('Motion/Enemy/em0152/00/em0152_00_meb.user', 'Motion/Enemy/em1089/00/em1089_00_meb.user'),
             ('Motion/Enemy/em0152/00/em0152_00_mcb.user', 'Motion/Enemy/em1089/00/em1089_00_mcb.user')]
    for a, b in swaps:
        A, B = a.encode('utf-16le'), b.encode('utf-16le')
        assert len(A) == len(B)
        n = data.count(A)
        if n == 0 and data.count(B):
            continue
        assert n >= 1, a
        data = data.replace(A, B)
    open(PACK, 'wb').write(data)


if __name__ == '__main__':
    have = our_motions()
    names = group_names()
    report = []
    membership, missing = build_meb(have, names, report)
    build_mex(have, membership)
    build_mct(have)
    build_mcb()
    patch_pack()
    json.dump([[gb, n, L, R] for gb, n, L, R in report], open(f'{PORT_ROOT}/out/MagnamaloPort/motion_group_map.json', 'w'), indent=0)
    print('groups mapped', len(report), 'fallback-to-idle', missing)
    print('motions tagged', len(membership))
