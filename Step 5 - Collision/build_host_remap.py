"""Give Magnamalo its own copies of the Doshaguma data files that refer to Doshaguma's body.

Several host files still loaded for Em0152_00_1 point at Doshaguma's part GUIDs (from its Param_Parts)
and Doshaguma joints (murmur3 hashes of joint names). Magnamalo has different part GUIDs and a different
skeleton, so the lookups return -1 and the game crashed in app.cEmModuleRide.clearOnUpdate (ride
constraints link to Doshaguma part GUIDs).

Every fix here is a same-length binary replacement:
  * 16-byte part/meat/break/weak-point GUIDs -> Magnamalo's equivalents
  * 4-byte aligned joint hashes -> the hash of the anatomically closest Magnamalo joint
  * path strings in the files that load them (UTF-16, Em0152 -> Em1089 / em0152 -> em1089)
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import os, re, struct, json, mmh3, shutil

W = f'{PORT_ROOT}/input/wilds/natives/stm'
OUT = f'{PORT_ROOT}/out/MagnamaloPort/natives/STM'
H = lambda n: mmh3.hash(n.encode('utf-16le'), 0xffffffff, signed=False)

# ---- GUIDs: Doshaguma Param_Parts -> Magnamalo Param_Parts ----
P = dict(head='0cc7dac3009ba35593ea8aa3cc20cd6a', torso='d34f8cee5f51335487b42dfbd2526985',
         rarm='ef8c65cbd1cd565f96a7f4ec345dfe15', larm='083a319024e27b58b8974189274f24db',
         back='2322d9fb9839255b978a71c72ca39bee', tail='8838ee3e71b4b459b2edfeb17776160f',
         hind='1a03654dce85235fbfdb2b8c93a4a1b5')
GUIDS = {
    # parts: HEAD, TORSO, LEFT_FRONT_LEG, RIGHT_FRONT_LEG, LEFT/RIGHT_HIND_LEG, ASS, TONGUE
    '9d0cfcc95f453d478ee18dcedd7e0378': P['head'], '155b486892a52749a194281cdf5ae724': P['torso'],
    '1ad698fc7dc78849b309bbd885069098': P['larm'], 'bc170077a40e1a43b85c7f848c8ab279': P['rarm'],
    'fdb8d512c6e351429a2390f59c150e4c': P['hind'], '909595c20cec0a47bf14c48ed37ce328': P['hind'],
    'ea9918b23bf6814991cdb498e2421620': P['tail'], 'dfee6b87390ca4479910adb3c4904454': P['head'],
    # meats used by the ride constraints (Doshaguma head-type and body-type meat)
    'd3fd0b3b5a36df478a97a48715b0c8e6': 'b6e8fe6092c54555acc4e2e7ec346c2b',
    '496061b60782cb478479d1efca664cae': '66cde3feece72551bc645bcd0da3ba11',
    # breaks: left/right foreleg -> Magnamalo arm breaks; the repeatable mud-arm breaks alternate L/R
    'b360fb1b45ca744699fb0631cb7762ad': 'e81f454f7cf92058b0f99c110a1f6a7f',
    '1412435d70458444ae5b22f8b0eba8c5': '18f1987addf04b5285e8559e026d79aa',
    'f12ed96fd1c20649b45c1a100487ea48': 'e81f454f7cf92058b0f99c110a1f6a7f',
    '71811ff87b3f5d4b997b87fc8f499b1a': '18f1987addf04b5285e8559e026d79aa',
    '73794bc59f76da4da3ffba17bf8d0f9b': 'e81f454f7cf92058b0f99c110a1f6a7f',
    '1ab6e4cf2d15aa4f8ad696185741cc16': '18f1987addf04b5285e8559e026d79aa',
    '77a316d55c752048826cf4e994baeb01': 'e81f454f7cf92058b0f99c110a1f6a7f',
    '8b2a81d71c047f4f96e467a3d5a607ba': '18f1987addf04b5285e8559e026d79aa',
    # weak point used by the ride constraints -> right-arm blade
    '06cb8fc893d9f547b063b2896857178f': '93947037a56e165fa9e2d83323beb107',
}

# ---- joints: Doshaguma name -> Magnamalo name ----
def magna_joint(n):
    s = n[:2] if n[:2] in ('L_', 'R_') else ''
    b = n[len(s):]
    rules = [
        (r'^root$', 'Root'), (r'^Hip', 'Cog'), (r'^Spine0', 'Spine_00'), (r'^Chest', 'Spine_01'),
        (r'^Neck0$', 'Neck_00'), (r'^Neck1', 'Neck_01'), (r'^Neck', 'Neck_01'),
        (r'^(Jaw|lips|cheek)', 'Chin_00'), (r'^Tongue[01]', 'Tongue_00'), (r'^Tongue[23]', 'Tongue_01'),
        (r'^Tongue', 'Tongue_02'), (r'^MOT_Prey', 'PL_Catch'),
        (r'^(Head|Eye|Lookat|Membrane|Eyeball|Eyelid)', 'Head_00'),
        (r'^Scapula', 'Arm_00'), (r'^ArmU0', 'Arm_00'), (r'^ArmU', 'Arm_01'), (r'^ArmL', 'Arm_02'),
        (r'^Hand0', 'Arm_03'), (r'^(Hand|Index|Middle|Ring|Thumb|Palm)', 'Finger_00'),
        (r'^Neck_HJ_Scapula', 'Arm_00'),
        (r'^LegU0', 'Leg_00'), (r'^LegU', 'Leg_01'), (r'^LegL', 'Leg_02'), (r'^Foot0', 'Leg_03'),
        (r'^Foot_HJ', 'Leg_03'), (r'^(Foot|IndexF|MiddleF|RingF)', 'Foot_00'),
        (r'^Tail0', 'Tail_00'), (r'^Tail', 'Tail_05'),
    ]
    for pat, rep in rules:
        if re.search(pat, b):
            limb = rep in ('Arm_00', 'Arm_01', 'Arm_02', 'Arm_03', 'Finger_00', 'Leg_00', 'Leg_01', 'Leg_02', 'Leg_03', 'Foot_00')
            if limb:
                return (s or 'L_') + rep
            return rep
    return 'Cog'


def dosha_joints():
    raw = open(f'{W}/art/model/character/ch90/152/0000/ch90_152_0000.mesh.241111606', 'rb').read().decode('latin1')
    start = raw.index('root'); out = []
    for n in re.findall(r'[A-Za-z_][A-Za-z0-9_]*', raw[start:start + 6000]):
        if n in out: break
        out.append(n)
    return out[:out.index('Tail_Dummy') + 1]


MAGNA = set(re.findall(r'[A-Za-z_][A-Za-z0-9_]*', open(
    [os.path.join(r, f) for r, _, fs in os.walk(f'{OUT}/Art/Model/Character/ch90/089/0000') for f in fs
     if f.startswith('ch90_089_0000.mesh')][0], 'rb').read().decode('latin1')))
JOINTS = {}
for n in dosha_joints():
    m = magna_joint(n)
    assert m in MAGNA, (n, m)
    JOINTS[H(n)] = (n, m, H(m))

# ---- files to copy (Doshaguma source -> Magnamalo path) ----
def em(p):  # same-length rename of a Doshaguma data path
    return p.replace('Em0152', 'Em1089').replace('em0152', 'em1089')

GD = 'GameDesign/Enemy/Em0152/00'
COPIES = [f'{GD}/Data/Em0152_00_Param_Constraint.user', f'{GD}/Data/Em0152_00_Param_ControlGm.user',
          f'{GD}/Data/Em0152_00_Param_PartsEffect.user', f'{GD}/Data/Em0152_00_Param_PartsBreakReward.user',
          f'{GD}/Data/Em0152_00_Param_Basic.user', f'{GD}/Data/Em0152_00_Param_Visual.user',
          f'{GD}/Data/Em0152_00_Param_KeepOffsetFilter.user', f'{GD}/Shell/Em0152_00_ShellCreatorInfo.user',
          f'{GD}/BTable/Em0152_00_BTable_Ride.user', f'{GD}/BTable/Em0152_00_BTableList.user',
          'Motion/Enemy/em0152/00/Common/BendFilter/em0152_BendDash.user',
          'Motion/Enemy/em0152/00/Common/BendFilter/em0152_BendWalk.user',
          'Motion/Enemy/em0152/00/Common/em0152_TrapIvy.user',
          'Motion/Enemy/em0152/00/Common/IK/em0152_ShockAbsorberParameter.user',
          f'{GD}/Data/Em0152_00_Param_EraseDie.user', f'{GD}/Data/Em0152_00_MeshConstraintData.user',
          f'{GD}/Data/Em0152_00_ParamPack.user']
# Which already-shipped Magnamalo files load the copies (paths swapped in place).
LOADERS = {
    'GameDesign/Enemy/Package/Em0152_00_1_pkg.user.3': [f'{GD}/Data/Em0152_00_ParamPack.user'],
    'GameDesign/Enemy/CommonData/StageResident/Data/Em0152_00_1_StageResident.user.3': [f'{GD}/Data/Em0152_00_Param_Constraint.user'],
    'GameDesign/Enemy/Resident/Em0152_00_1_Resident.user.3': [f'{GD}/Data/Em0152_00_Param_PartsBreakReward.user'],
    'GameDesign/Enemy/Em1089/00/Data/Em1089_00_CharacterParamPack.user.3': [f'{GD}/Data/Em0152_00_Param_KeepOffsetFilter.user'],
}


def src_file(rel):
    return f'{W}/{rel.lower()}.3'


def swap_paths(data, paths):
    for p in paths:
        a, b = p.encode('utf-16le'), em(p).encode('utf-16le')
        assert len(a) == len(b)
        data = data.replace(a, b)
    return data


def remap(data, report):
    for d, m in GUIDS.items():
        n = data.count(bytes.fromhex(d))
        if n: report['guids'] += n; data = data.replace(bytes.fromhex(d), bytes.fromhex(m))
    b = bytearray(data)
    for off in range(0, len(b) - 3, 4):
        v = struct.unpack_from('<I', b, off)[0]
        if v in JOINTS:
            struct.pack_into('<I', b, off, JOINTS[v][2]); report['joints'].append(f'{JOINTS[v][0]}->{JOINTS[v][1]}')
    return bytes(b)


def rename_joint_strings(paths):
    """Joint names stored as strings (not hashes): rewrite them through REasy, since lengths differ."""
    import subprocess
    names = {n: m for _, (n, m, _) in JOINTS.items()}
    code = rf'''
import sys, json; sys.path.insert(0, "{SCRIPT_DIR}"); import rsz_user as U
names = json.loads(sys.argv[1]); done = {{}}
for p in sys.argv[2:]:
    try:
        z = U.load(p, "{PORT_ROOT}/ref/rszmhwilds_v38.json")
    except Exception as e:
        done[p.split("/")[-1]] = "UNREADABLE: " + str(e)[:80]; continue
    hit = []
    def walk(v):
        if hasattr(v, "values") and isinstance(v.values, list):
            for x in v.values: walk(x)
        elif isinstance(getattr(v, "value", None), str) and v.value in names:
            hit.append(v.value + "->" + names[v.value]); v.value = names[v.value]
    for i, f in z.parsed_elements.items():
        for v in f.values(): walk(v)
    if hit:
        open(p, "wb").write(z.build()); done[p.split("/")[-1]] = hit
print(json.dumps(done))
'''
    import re as _re
    has = [p for p in paths if any(f'\x00{n}\x00'.encode('utf-16le')[1:-1] in open(p, 'rb').read() for n in names)]
    r = subprocess.run([f'{PORT_ROOT}/tools/venv315/bin/python', '-I', '-c', code, json.dumps(names), *has],
                       capture_output=True, text=True)
    lines = [l for l in r.stdout.splitlines() if l.startswith('{')]
    if r.returncode or not lines:
        raise SystemExit(r.stderr[-2000:])
    return json.loads(lines[-1])


def remap_mesh_constraints(path):
    """Hunter attach points: JointElement = (joint index << 16) | weight (weights sum to 511).
    Doshaguma indices (up to 168) are out of range on Magnamalo's 110 joints, so map each through the joint table.
    Positions stay Doshaguma's for now; snapping them onto Magnamalo's surface is a later step."""
    import subprocess
    dosha = dosha_joints()
    magna_mesh = [os.path.join(r, f) for r, _, fs in os.walk(f'{OUT}/Art/Model/Character/ch90/089/0000') for f in fs
                  if f.startswith('ch90_089_0000.mesh')][0]
    code = rf'''
import sys, json; sys.path.insert(0, "{SCRIPT_DIR}"); import rsz_user as U, mesh_skel, copy
dosha, table, path, mesh = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3], sys.argv[4]
magna = mesh_skel.skeleton(mesh)[0]
z = U.load(path, "{PORT_ROOT}/ref/rszmhwilds_v38.json"); n = 0
for i, f in z.parsed_elements.items():
    if "v2_JointElement" not in f: continue
    arr = f["v2_JointElement"]; acc = {{}}
    for x in arr.values:
        idx, w = x.value >> 16, x.value & 0xffff
        mi = magna.index(table[dosha[idx]]); acc[mi] = acc.get(mi, 0) + w
    proto = arr.values[0]; arr.values = []
    for mi, w in sorted(acc.items(), key=lambda t: -t[1]):
        y = copy.copy(proto); y.value = (mi << 16) | w; arr.values.append(y)
    n += 1
open(path, "wb").write(z.build()); print(json.dumps({{"points": n, "joints": len(magna)}}))
'''
    table = {n: magna_joint(n) for n in dosha}
    r = subprocess.run([f'{PORT_ROOT}/tools/venv315/bin/python', '-I', '-c', code, json.dumps(dosha), json.dumps(table), path,
                        magna_mesh], capture_output=True, text=True)
    lines = [l for l in r.stdout.splitlines() if l.startswith('{')]
    if r.returncode or not lines:
        raise SystemExit(r.stderr[-2000:])
    return json.loads(lines[-1])


def disable_ziva(path):
    """Doshaguma's Param_Visual turns on Ziva (muscle/skin simulation) with Doshaguma's combiner and vertex
    maps. On Magnamalo's mesh that sim indexes vertices that don't exist; the game crashed intermittently
    while instantiating the monster. Clear IsUseZiva (the bool just before the combiner path string)."""
    b = bytearray(open(path, 'rb').read())
    s = '@Art/Model/Character/ch90/152/0000/ziva/ch90_152_0000.zivacomb'.encode('utf-16-le')
    i = b.find(s, 100)                       # second occurrence: the RSZ field (first is the resource list)
    assert i > 0 and b[i - 4] == len(s) // 2 + 1 and b[i - 8] in (0, 1), 'ZivaParam layout changed'
    b[i - 8] = 0
    open(path, 'wb').write(b)


def main():
    copied = set(COPIES)
    log = {}
    for rel in COPIES:
        data = open(src_file(rel), 'rb').read()
        rep = {'guids': 0, 'joints': []}
        data = remap(data, rep)
        # files inside the chain load other copies (ParamPack -> params, BTableList -> BTable_Ride)
        data = swap_paths(data, [p for p in copied if p != rel])
        # Our parts file is built separately (build_parts.py) but replaces Doshaguma's too: PartsEffect
        # resolves its part GUIDs through it.
        data = swap_paths(data, [f'{GD}/Data/Em0152_00_Param_Parts.user'])
        dst = f'{OUT}/{em(rel)}.3'
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(data)
        log[em(rel)] = {'guids': rep['guids'], 'joints': sorted(set(rep['joints']))}
    for rel, paths in LOADERS.items():
        p = f'{OUT}/{rel}'
        data = open(p, 'rb').read()             # read fully before reopening for write
        new = swap_paths(data, paths)
        assert len(new) == len(data) and new != data, f'{rel}: expected path swap did not happen'
        open(p, 'wb').write(new)
    log['mesh_constraints'] = remap_mesh_constraints(f'{OUT}/{em(GD + "/Data/Em0152_00_MeshConstraintData.user")}.3')
    log['strings'] = rename_joint_strings([f'{OUT}/{em(rel)}.3' for rel in COPIES])
    disable_ziva(f'{OUT}/{em(GD + "/Data/Em0152_00_Param_Visual.user")}.3')
    json.dump(log, open(f'{PORT_ROOT}/out/MagnamaloPort/host_remap.json', 'w'), indent=1)
    for k, v in log.items():
        print(k, v if k in ('strings', 'mesh_constraints') else f"{v['guids']} guids, joints {v['joints']}")


if __name__ == '__main__':
    main()
