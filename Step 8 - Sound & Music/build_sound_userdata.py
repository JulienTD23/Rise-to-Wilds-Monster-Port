"""Trigger list and container list for Magnamalo's sound bank (see build_se_bank.py).

- Em1089_00_0_SoundTriggerInfoListData.user: one SoundTriggerInfo per cue (TriggerId = cue id, EventId =
  the sound's event, offset joint = the Rise event list's joint), _Bank = our sbnk. Template:
  templates/trigger_list_template.user.3 (a working custom-bank trigger list).
- Em1089_00_0_ContainerListData.user: Doshaguma's container list plus that trigger list, so the
  SoundEnemyContainer loads our bank with everything Doshaguma's had.
- The character prefab's container-list path is swapped to ours (same length)."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json, mmh3
sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U

REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
PORT = f'{PORT_ROOT}/out/MagnamaloPort/natives/STM'
# template (templates/ next to this script): this port's released trigger list; its first SoundTriggerInfo is cloned
TRIG_TPL = f'{SCRIPT_DIR}/templates/trigger_list_template.user.3'
CONT_SRC = f'{PORT_ROOT}/input/wilds/natives/stm/sound/userdata/02_container/enemy/enemyboss/em0152_00_0_containerlistdata.user.3'
TRIG_PATH = 'Sound/UserData/11_TriggerInfoList/Enemy/EnemyBoss/Em1089_00_0_SoundTriggerInfoListData.user'
CONT_OLD = 'Sound/UserData/02_Container/Enemy/EnemyBoss/Em0152_00_0_ContainerListData.user'
CONT_NEW = 'Sound/UserData/02_Container/Enemy/EnemyBoss/Em1089_00_0_ContainerListData.user'
BANK = '@Sound/Wwise/MagnamaloPort/MagnamaloPort.sbnk'
PFB = f'{PORT}/GameDesign/Enemy/_Prefab/Character/Em0152_00_1.pfb.18'
COG = mmh3.hash('Cog'.encode('utf-16le'), 0xffffffff, signed=False)

def build_trigger_list(cues):
    tpl = U.load(TRIG_TPL, REG)
    root = tpl.object_table[0]
    proto = tpl.parsed_elements[root]['_TriggerInfoList'].values[0].value
    G = U.Graph(tpl)
    kids = []
    for cue, event, joint in cues:
        i = G.clone(proto, deep=True)
        f = G.fields(i)
        f['_TriggerId'].value = cue
        f['_EventId'].value = event
        f['_OffsetJointHash'].value = joint or COG
        kids.append(i)
    r = G.clone(root, deep=False)
    G.obj_list(r, '_TriggerInfoList', kids)
    G.fields(r)['_Bank'].value = BANK
    for ri in tpl.resource_infos:                  # header resource list still names the template's bank
        tpl.set_resource_string(ri, BANK)
    data = G.commit(r)
    path = f'{PORT}/{TRIG_PATH}.3'
    import os; os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'wb').write(data)
    return path

def build_container_list():
    tpl = U.load(CONT_SRC, REG)
    root = tpl.object_table[0]
    refs = [x.value for x in tpl.parsed_elements[root]['_UserDataList'].values]
    G = U.Graph(tpl)
    kids = [G.add_userdata(i) for i in refs]
    first_trig = next(i for i in refs if U.tname(tpl, i) == 'soundlib.SoundTriggerInfoListData')
    kids.append(G.add_userdata(first_trig, TRIG_PATH))
    r = G.clone(root, deep=False)
    G.obj_list(r, '_UserDataList', kids)
    # header userdata list: every external file appears there too
    import copy
    trig_hash = tpl._rsz_userdata_dict[first_trig].hash
    hi = copy.copy(next(u for u in tpl.userdata_infos if u.hash == trig_hash))
    tpl.userdata_infos.append(hi); tpl._userdata_str_map[hi] = TRIG_PATH
    data = G.commit(r)
    path = f'{PORT}/{CONT_NEW}.3'
    import os; os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'wb').write(data)
    return path, len(kids)

def swap_pfb():
    b = open(PFB, 'rb').read()
    a, c = CONT_OLD.encode('utf-16le'), CONT_NEW.encode('utf-16le')
    assert len(a) == len(c)
    n = b.count(a)
    if n == 0: assert b.count(c) == 2; return 0
    assert n == 2, n
    open(PFB, 'wb').write(b.replace(a, c)); return n

if __name__ == '__main__':
    cues = json.load(open(f'{PORT_ROOT}/out/se_build.json'))['cues']
    t = build_trigger_list(cues)
    c, n = build_container_list()
    s = swap_pfb()
    print('trigger list', t, len(cues), 'cues'); print('container list', c, n, 'entries'); print('pfb swaps', s)
