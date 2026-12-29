"""Magnamalo's hellfire shells for Wilds (first pass: explosions and warning signs).

Builds, under natives/STM/GameDesign/Enemy/Em1089/00/Shell/:
  Em1089_00_Shell.pfb.18              templates/shell_template.pfb.18, rcol path re-pointed
  Em1089_00_Shell_Attack.rcol.38      Rise's em089_00_shell_collider converted (rise2wilds_rcol.py); Blast in place of
                                      Hellfireblight, request-set IDs = Rise hit-data IDs
  Em1089_00_Hellfire{Blast,Sign}_MainParam.user.3   templates/shell_mainparam_template.user.3 (Common + AppColHit), life patched
  Em1089_00_Hellfire{Blast,BigBlast,Sign}_EffectParam.user.3   templates/shell_effectparam_template.user.3 re-pointed at
                                      Ajarakan's shell OEM (base game) and one of its effect tags
  Em1089_00_ShellList.user.3          one package per Magnamalo hit set (+ a no-damage sign package)
  Em1089_00_ShellCreatorInfo.user.3   one creator entry per package (UniqueID = 108900 + n, ShellListNo = FixedID)
and reframework/autorun/magnamalo_port/shells_data.lua: the package table and every default-path Rise shell track
(frame, Rise shell id, joint, offset) per motion, for the Lua runtime.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, json, copy, struct, subprocess, collections, re
sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U, mmh3

REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
# Templates (templates/ next to this script): a working Wilds shell prefab, main param, effect param, shell list and
# shell attack rcol. They are this port's own released files; the structure goes back to kassent's Wilds Zinogre
# shells, the first working custom shells, which these were first built from. Only the fields below are rewritten.
TPL = f'{SCRIPT_DIR}/templates/'
TPL_SHELL_RCOL = 'GameDesign/Enemy/Em1089/00/Shell/Em1089_00_Shell_Attack.rcol'   # rcol path inside the template prefab
TPL_SHELL_NAME = 'Em1089_00_Shell'                                               # its GameObject name
TPL_LIFE = 0.25                                                                  # _LifeSec in the template main param
TPL_OEM = 'em1089_00_ShellOEM'                                                   # OEM named by the template effect param
PORT = f'{PORT_ROOT}/out/MagnamaloPort/natives/STM/'
OUT = PORT + 'GameDesign/Enemy/Em1089/00/Shell/'
REL = 'GameDesign/Enemy/Em1089/00/Shell/'
AJA_OEM = 'GameDesign/Enemy/Em1089/00/Shell/em1089_00_ShellOEM.pfb'   # purple copy of Ajarakan's (build_hellfire_vfx.py)
AJA = json.load(open(f'{PORT_ROOT}/out/ajarakan_effects.json'))
# 0.12.14: the unnamed single-element container of efx 350 (no Ajarakan shell names it): referenced by its tag hash
AJA['tag_2545551497'] = dict(AJA['em0159_00_blazingdigupsign'], tag=[2545551497])
# 0.12.16 kinsect blast dust (build_dust_vfx.py): the dust tags live in our copy of the Insect Glaive shell provider,
# called through em1089_00_DustOEM.pfb. Effect-type IDs are in the same order as Ajarakan's (checked).
DUST_OEM = 'GameDesign/Enemy/Em1089/00/Shell/em1089_00_DustOEM.pfb'
for k, t in (('dust_cloud', 771152714), ('dust_cloud_pink', 332195413), ('dust_ignite', 3030760366), ('dust_ignite_pink', 2608839763)):
    AJA[k] = dict(AJA['em0159_00_blazingdigupsign'], tag=[t], oem=DUST_OEM)
# 0.12.60 roar blur: Ajarakan's roar effect (its distortion ring) through our Ajarakan OEM copy.
# 0.12.61 Teostra powder: the effect-provider tags of epvr_em1089_ts (Teostra's provider from the Ascendance beta,
# re-pathed and recoloured; see the guide's "Teostra effects" note), called through em1089_00_TeoOEM.pfb. Effect-type
# IDs are Ajarakan's again (same 12-entry layout).
TEO_OEM = 'GameDesign/Enemy/Em1089/00/Shell/em1089_00_TeoOEM.pfb'
for k, t in (('teo_cloud', 2416827836), ('teo_cloud_pink', 2262925411), ('teo_blast', 3389042857),
             ('teo_blast_pink', 2426016895), ('teo_emit', 3434009259), ('teo_land', 149851399), ('teo_hot', 3815020068)):
    AJA[k] = dict(AJA['em0159_00_blazingdigupsign'], tag=[t], oem=TEO_OEM)
TIMING = json.load(open(f'{PORT_ROOT}/out/MagnamaloPort/rise_timing.json'))
LUA_OUT = f'{PORT_ROOT}/out/MagnamaloPort/reframework/autorun/magnamalo_port/shells_data.lua'
os.makedirs(OUT, exist_ok=True)
FIXED_BASE = 108900

# Rise hit-data ID per Rise shell (em089/00/shell/*/user_data/hit, _hitDataIDList[0]). These are the shell
# collider's LOOKUP IDs (field0), not set indices: sets 4-20 answer to 5-17, 28, 50, 25, 51. Up to 0.11.8 the
# converter wrote field0 = index, so this table held hand-picked indices and several shells used a neighbouring
# set (OnibiExplosionB/C/D, GroundingExplosionA, AirKickExplosion, GrappleBurstLast).
#   blasts at the end of a flight use the landing / "with warning" set: OnibiBomb* -> 1 (鬼火爆弾着弾),
#   GasAreaBomb* -> 13 (【予兆付き】ガスエリア爆弾; 12 is its radius-0 warning part).
#   original2tailstapexplosion has no hit in Rise (-1): 14, a radius-0 set, keeps it a visual.
RISE_HIT = {
    'AirKickExplosion': 15, 'GasAreaEndL': 3, 'GasAreaEndM': 13, 'GasAreaEndS': 3, 'GigaDrillBreak': 2,
    'GrappleBurstLast': 16, 'GrappleOnibiExplosion': 51, 'GrappleOnibiExplosion_Start': 51, 'HyakuryuGigaDrillBreak': 17,
    'OnibiBombLanding': 1, 'OnibiExplosionA': 3, 'OnibiExplosionB': 5, 'OnibiExplosionC': 8, 'OnibiExplosionD': 10,
    'RotationHeatEnd': 8, 'GroundingExplosionA': 9, 'GroundingExplosion': 7, 'BackBiteExplosion': 50,
    'original2tailstapexplosion': 14, 'original2tailstapexplosiondetonation': 25,
    'GasAreaBomb': 13, 'OnibiBomb': 1,
}
NO_DAMAGE_SET = 12          # 【予兆部分】ガスエリア爆弾: radius 0, attack 0 (warning signs, in-flight orbs)
def rise_hit(sid):
    if sid in RISE_HIT: return RISE_HIT[sid]
    if sid.startswith('OnibiBomb'): return 1          # the bomb's landing blast
    if sid.startswith('GasAreaBomb'): return 13
    return 8
# how the runtime places each Rise shell
def mode(sid, cls):
    if sid.startswith('OnibiBomb'): return 'thrown'       # flies at the hunter: warning at their feet, then blast
    if sid.startswith('GasAreaBomb'): return 'mine'       # left on the ground: warning, then blast
    if cls == 'Em089_00_CreateEmShell008Track': return 'ground'
    return 'here'                                         # explodes where it is made

def write(path, data): open(path, 'wb').write(data); return path

# ------------------------------------------------------------------ attack rcol
# 0.12.20: gas-mine (GasAreaBomb, lookup 13) hitbox tiers: sphere radii the runtime picks from to match the blast's
# drawn size (Rise's set is a 6 m-long capsule lying along world X), new lookup IDs from TIER_BASE
TIER_R = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 16]
TIER_BASE = 100
# 0.12.24: HeatEndBite's grab finisher, 60 % harder (user): bite 10 + toss 20 + finisher 50 = 80 -> 128, so the
# finisher (GrappleBurstLast, lookup 16, 50) becomes 98 on its own copy
GRAB_HEAVY_SET, GRAB_HEAVY_ATTACK = 120, 285.75   # 0.12.32 +30 % (98 -> 127), 0.12.33 +50 % (-> 190.5), 0.12.39 +50 % (-> 285.75)
GUARD_POWER = 100.0     # 0.12.20: every damaging blast guardable from any side, with a heavy push (user)
def build_rcol():
    out = OUT + 'Em1089_00_Shell_Attack.rcol.38'
    env = dict(os.environ, RCOL_GUARD_POWER=str(GUARD_POWER),
               RCOL_TIERS=json.dumps([[13, TIER_BASE + i, r] for i, r in enumerate(TIER_R)] +
                                     [[16, GRAB_HEAVY_SET, None, GRAB_HEAVY_ATTACK]]))
    r = subprocess.run([f'{PORT_ROOT}/tools/venv315/bin/python', f'{SCRIPT_DIR}/rise2wilds_rcol.py',
                        f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/00/shell/collision/em089_00_shell_collider.rcol.20',
                        TPL + 'shell_attack_template.rcol.38', out, 'Em1089_00_Shell'], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    rep = out + '.report.json'
    # 0.12.27 (user): the tail thrust beam (GigaDrillBreak 2, its rampage copy 17) knocks back through a perfect
    # guard; the grab finishers (GrappleBurstLast 16, its heavy copy 120) hit a held hunter in full
    fix = f'{SCRIPT_DIR}/rcol_set_block.py'
    # 0.12.29 (user): the wisp bombs (OnibiBomb 0, its landing 1) stay guardable from every side but only push a guard
    # back lightly: guard power 0 (Rise's value; 0.12.20 had raised every shell to 100)
    for ids, field, val in (('2,17', '_IsTechGuardBreak', 'true'), ('16,' + str(GRAB_HEAVY_SET), '_GuardType', '2'),
                            ('0,1', '_VersusGuardPower', '0.0'),
                            ('16', '_Attack', str(GRAB_HEAVY_ATTACK)),
                            # 0.12.37 (user): the BackBiteExplosion embers (28, 50) and the hellfire dive's ember
                            # (OnibiExplosionB, 5) break perfect guards and push a guard back harder
                            ('5,28,50', '_IsTechGuardBreak', 'true'), ('5,28,50', '_VersusGuardPower', '200.0')):   # rolling-bite finisher = HeatEndBite's (user, 0.12.33)
        r2 = subprocess.run([f'{PORT_ROOT}/tools/venv315/bin/python', fix, out, ids, field, val], capture_output=True, text=True)
        assert r2.returncode == 0, r2.stderr[-2000:]
        print(r2.stdout.strip())
    import rcol_wilds as W
    rc = W.load(out, REG)
    lookup = {rs.info.id: rs.info.field0 for rs in rc.request_sets}      # set index -> lookup ID
    sets = {lookup[x['id']]: x for x in json.load(open(rep))}
    os.replace(rep, f'{PORT_ROOT}/out/shell_rcol_report.json')
    radius = {}
    for rs in rc.request_sets:
        g = rc.groups[rs.info.group_index]
        radius[rs.info.field0] = max((getattr(s.shape, 'radius', 0.0) for s in g.shapes), default=0.0)
    return sets, radius

# ------------------------------------------------------------------ prefab (binary, same-length path edits)
def build_pfb():
    b = open(TPL + 'shell_template.pfb.18', 'rb').read()
    for a, c in [(TPL_SHELL_RCOL, REL + 'Em1089_00_Shell_Attack.rcol'), (TPL_SHELL_NAME, 'Em1089_00_Shell')]:
        A, C = a.encode('utf-16le'), c.encode('utf-16le')
        assert len(A) == len(C) and b.count(A) >= 1, a
        b = b.replace(A, C)
    return write(OUT + 'Em1089_00_Shell.pfb.18', b)

# ------------------------------------------------------------------ main params (binary: two _LifeSec floats)
def build_main(name, life):
    b = bytearray(open(TPL + 'shell_mainparam_template.user.3', 'rb').read())
    old = struct.pack('<f', TPL_LIFE)
    hits = [m.start() for m in re.finditer(re.escape(old), bytes(b))]
    assert len(hits) == 2, hits                       # cShellminiParamCommon twice (mini list + _CommonParam)
    for h in hits: b[h:h + 4] = struct.pack('<f', life)
    return write(OUT + f'Em1089_00_{name}_MainParam.user.3', bytes(b))

# ------------------------------------------------------------------ effect params (REasy)
def build_effect(name, tag_source, follow=False):
    src = AJA[tag_source]
    z = U.load(TPL + 'shell_effectparam_template.user.3', REG)
    ids = [i for i in range(1, len(z.instance_infos)) if U.tname(z, i).endswith('EFFECT_TYPE_ID')]
    assert len(ids) == len(src['ids']) == 12, (len(ids), len(src['ids']))
    for i, (cat, el) in zip(ids, src['ids']):
        z.parsed_elements[i]['_CategoryID_Fixed'].value = cat
        z.parsed_elements[i]['_ElementID_Fixed'].value = el
    tag = next(i for i in range(1, len(z.instance_infos)) if U.tname(z, i) == 'ace.cStrHash')
    z.parsed_elements[tag]['_Hash'].value = src['tag'][0]
    cce = next(i for i in range(1, len(z.instance_infos)) if U.tname(z, i).endswith('cShellminiParamCallCommonEffect'))
    z.parsed_elements[cce]['_IsBodySingleFollow'].value = follow      # orbs: the effect rides the moving shell
    pf = next(i for i in range(1, len(z.instance_infos)) if U.tname(z, i) == 'via.Prefab'
              and TPL_OEM in str(getattr(z.parsed_elements[i].get('v1'), 'value', '')))
    oem = src.get('oem', AJA_OEM)
    z.parsed_elements[pf]['v1'].value = oem
    for ri in z.resource_infos:
        if TPL_OEM in z.get_resource_string(ri) if hasattr(z, 'get_resource_string') else True:
            z.set_resource_string(ri, oem)
    return write(OUT + f'Em1089_00_{name}_EffectParam.user.3', z.build())

# ------------------------------------------------------------------ shell list (REasy graph)
def build_list(packages):
    z = U.load(TPL + 'shelllist_template.user.3', REG)
    root = z.object_table[0]
    proto_data = z.parsed_elements[root]['_DataList'].values[0].value          # ShellList.cData
    pkg_tpl = z.parsed_elements[proto_data]['_ShellPackage'].value
    mp_ud = z.parsed_elements[pkg_tpl]['_MainParam'].value
    ep_ud = z.parsed_elements[pkg_tpl]['_EffectParam'].value
    G = U.Graph(z)
    kids, ud_paths = [], set()
    for p in packages:
        mpath, epath = REL + p['main'] + '_MainParam.user', REL + p['effect'] + '_EffectParam.user'
        m = G.add_userdata(mp_ud, mpath)
        e = G.add_userdata(ep_ud, epath)
        d = G.clone(proto_data, deep=True)
        pk = G.fields(d)['_ShellPackage'].value
        f = G.fields(pk)
        f['_MainParam'].value = m; f['_MainParam'].string = mpath
        f['_EffectParam'].value = e; f['_EffectParam'].string = epath
        f['_AttackCollisionID'].value = p['set']
        f['_ShellPoolMin'].value = 2; f['_ShellPoolMax'].value = 12
        f['_ShellNameHash'].value = mmh3.hash(p['name'].encode('utf-16le'), 0xffffffff, signed=False)
        pf = f['_ShellPrefab'].value
        G.fields(pf)['v1'].value = REL + 'Em1089_00_Shell.pfb'
        G.fields(d)['_FixedID'].value = p['fixed']
        kids.append(d)
        ud_paths |= {mpath, epath}
    r = G.clone(root, deep=False)
    G.obj_list(r, '_DataList', kids)
    # header lists: resources (the prefab) and userdata files
    for ri in z.resource_infos: z.set_resource_string(ri, REL + 'Em1089_00_Shell.pfb')
    mp_hash = z._rsz_userdata_dict[mp_ud].hash; ep_hash = z._rsz_userdata_dict[ep_ud].hash
    mp_hi = next(u for u in z.userdata_infos if u.hash == mp_hash); ep_hi = next(u for u in z.userdata_infos if u.hash == ep_hash)
    z.userdata_infos = []; z._userdata_str_map = {}
    for path in sorted(ud_paths):
        hi = copy.copy(mp_hi if 'MainParam' in path else ep_hi)
        z.userdata_infos.append(hi); z._userdata_str_map[hi] = path
    return write(OUT + 'Em1089_00_ShellList.user.3', G.commit(r))

# ------------------------------------------------------------------ creator info (REasy graph)
def build_creator(packages):
    src = OUT + 'Em1089_00_ShellCreatorInfo.user.3'
    keep = f'{PORT_ROOT}/out/MagnamaloPort/host_shell_creator_backup.user.3'
    if not os.path.exists(keep): open(keep, 'wb').write(open(src, 'rb').read())
    z = U.load(keep, REG)
    root = z.object_table[0]
    entries = [x.value for x in z.parsed_elements[root]['_ShellCreatorInfos'].values]
    proto = next(e for e in entries if U.tname(z, z.parsed_elements[z.parsed_elements[e]['_ArgumentHolder'].value]['_Argument'].value).endswith('DefaultClass'))
    list_ud = z.parsed_elements[root]['_ShellList'].value
    G = U.Graph(z)
    kids = []
    cog = mmh3.hash('Cog'.encode('utf-16le'), 0xffffffff, signed=False)
    for p in packages:
        i = G.clone(proto, deep=True)
        f = G.fields(i)
        f['_Name'].value = p['name']; f['_Comment'].value = p['name']
        f['_UniqueID'].value = p['uid']; f['_ShellListNo'].value = p['fixed']
        f['_StartJointName'].value = 'Cog'
        G.fields(f['_StartJointHash'].value)['_Hash'].value = cog
        kids.append(i)
    l = G.add_userdata(list_ud, REL + 'Em1089_00_ShellList.user')
    r = G.clone(root, deep=False)
    G.obj_list(r, '_ShellCreatorInfos', kids)
    G.fields(r)['_ShellList'].value = l
    G.fields(r)['_ShellList'].string = REL + 'Em1089_00_ShellList.user'
    for hi in z.userdata_infos: z._userdata_str_map[hi] = REL + 'Em1089_00_ShellList.user'
    return write(src, G.commit(r))

# ------------------------------------------------------------------ Rise shell tracks -> Lua
def collect_tracks():
    out = collections.defaultdict(list)
    used = collections.Counter()
    for bank, ms in TIMING.items():
        if not re.match(r'^em1089_00_\d+$', bank): continue
        b = int(bank.split('_')[-1])
        for m, d in ms.items():
            for t in d['tracks']:
                cls = t['type'].split('.')[-1]
                if not cls.startswith('Em089_00_CreateEmShell'): continue
                # 0.12.0: variant tracks too. filters[0] / invalid[0] are bit masks over the motion's filter list
                # (rise_motseq_filters.json: index -> name hash); an action selects one by its _motSeqFilterHashKey.
                fmask, inv = t['filters'][0], (t.get('invalid') or [0])[0]
                p = t['params']; sid = p.get('_shellID')
                if not sid: continue
                ji = (p.get('_ShellTrackBaseParam') or {}).get('_JointInfo') or {}
                off = ji.get('_Offset') or {}
                if cls == 'Em089_00_CreateEmShell301Track' and (p.get('_directPosParam') or {}).get('_posSettingChar') == 'Player' and p.get('_isShootVecNullBase'):
                    md = 'at_target'
                else:
                    md = mode(sid, cls)
                out[(b << 12) | int(m)].append([round(t['start'], 1), sid, ji.get('JointName') or '', round(off.get('x', 0.0), 3),
                                                 round(off.get('y', 0.0), 3), round(off.get('z', 0.0), 3), md, fmask, inv])
                used[sid] += 1
    return out, used

def lua(v):
    if isinstance(v, bool): return 'true' if v else 'false'
    if isinstance(v, (int, float)): return repr(v)
    if isinstance(v, str): return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list): return '{' + ','.join(lua(x) for x in v) + '}'
    if isinstance(v, dict): return '{' + ','.join(f'[{lua(k)}]={lua(x)}' for k, x in v.items()) + '}'
    raise TypeError(type(v))

if __name__ == '__main__':
    sets, radius = build_rcol()
    tracks, used = collect_tracks()
    hit_sets = sorted({rise_hit(s) for s in used})
    packages = []
    for sid in hit_sets:
        big = radius.get(sid, 0) >= 4.0
        packages.append(dict(name=f'Hellfire_{sid:02d}', set=sid, main='Em1089_00_HellfireBlast',
                             effect='Em1089_00_HellfireBigBlast' if big else 'Em1089_00_HellfireBlast'))
    packages.append(dict(name='Hellfire_Sign', set=NO_DAMAGE_SET, main='Em1089_00_HellfireSign', effect='Em1089_00_HellfireSign'))
    # 0.11.9 in-flight orbs (no damage: the sign's radius-0 set); the script moves them and detonates at the end
    packages.append(dict(name='Hellfire_OrbRock', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_HellfireOrbRock'))
    packages.append(dict(name='Hellfire_OrbEmber', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_HellfireOrbEmber'))
    # 0.12.3 Mizutsune soulfire (build_mizutsune_vfx.py re-points three spare Ajarakan containers): flying wisp,
    # and the clad-part auras (purple / pink), which live an hour and are killed by the script
    packages.append(dict(name='Hellfire_OrbWisp', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_HellfireOrbWisp'))
    packages.append(dict(name='Hellfire_OrbAura', set=NO_DAMAGE_SET, main='Em1089_00_HellfireAura', effect='Em1089_00_HellfireAura'))
    packages.append(dict(name='Hellfire_OrbAuraPink', set=NO_DAMAGE_SET, main='Em1089_00_HellfireAura', effect='Em1089_00_HellfireAuraPink'))
    # 0.12.9 Nu Udra's enraged tentacle flame (efx 955 purple / 956 pink, build_mizutsune_vfx.py) as an alternative coat
    packages.append(dict(name='Hellfire_OrbFlame', set=NO_DAMAGE_SET, main='Em1089_00_HellfireAura', effect='Em1089_00_HellfireFlame'))
    packages.append(dict(name='Hellfire_OrbFlamePink', set=NO_DAMAGE_SET, main='Em1089_00_HellfireAura', effect='Em1089_00_HellfireFlamePink'))
    # 0.12.10 the same with Nu Udra's point light (efx 957 / 958), for the panel's light toggle
    packages.append(dict(name='Hellfire_OrbFlameLit', set=NO_DAMAGE_SET, main='Em1089_00_HellfireAura', effect='Em1089_00_HellfireFlameLit'))
    packages.append(dict(name='Hellfire_OrbFlameLitPink', set=NO_DAMAGE_SET, main='Em1089_00_HellfireAura', effect='Em1089_00_HellfireFlameLitPink'))
    # 0.12.14 Rathalos breath fireball (efx 959 purple / 960 pink) for the flying hellfire bombs
    packages.append(dict(name='Hellfire_OrbFireball', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_HellfireFireball'))
    packages.append(dict(name='Hellfire_OrbFireballPink', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_HellfireFireballPink'))
    # 0.12.16 hellfire gas clouds from the kinsect's blast dust: the hanging cloud (no damage, rides the mine) and its
    # detonation on the gas mines' own hit set (13), purple and pink
    packages.append(dict(name='Hellfire_OrbDust', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_HellfireDust'))
    packages.append(dict(name='Hellfire_OrbDustPink', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_HellfireDustPink'))
    packages.append(dict(name='Hellfire_DustBlast', set=rise_hit('GasAreaBomb'), main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireDustBlast'))
    packages.append(dict(name='Hellfire_DustBlastPink', set=rise_hit('GasAreaBomb'), main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireDustBlastPink'))
    # 0.12.17: light-only explosion flashes (efx 953 / 954, Nu Udra's point light; build_mizutsune_vfx.py) in the two
    # containers the removed soulfire coats used, on a half-second main param
    packages.append(dict(name='Hellfire_OrbFlash', set=NO_DAMAGE_SET, main='Em1089_00_HellfireFlash', effect='Em1089_00_HellfireAura'))
    packages.append(dict(name='Hellfire_OrbFlashPink', set=NO_DAMAGE_SET, main='Em1089_00_HellfireFlash', effect='Em1089_00_HellfireAuraPink'))
    # 0.12.17: every hellfire blast gets kinsect-explosion twins (same hit set: same damage and radius), purple and
    # pink; the runtime swaps the Ajarakan ember for them (the homing dive keeps its ember). Appended so the older
    # uids stay put.
    for sid in hit_sets:
        packages.append(dict(name=f'Twin_{sid:02d}_Dust', set=sid, main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireDustBlast', twin=sid, pink=False))
        packages.append(dict(name=f'Twin_{sid:02d}_DustPink', set=sid, main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireDustBlastPink', twin=sid, pink=True))
    # 0.12.20: gas-mine blasts split in two so the explosion can be lifted off the ground while the hit stays on it:
    # the damage on a radius tier with only the flash light for a look, and the dust explosion on a no-damage shell
    packages.append(dict(name='Hellfire_OrbBoom', set=NO_DAMAGE_SET, main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireDustBlast'))
    packages.append(dict(name='Hellfire_OrbBoomPink', set=NO_DAMAGE_SET, main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireDustBlastPink'))
    for i, r in enumerate(TIER_R):
        packages.append(dict(name=f'Tier_R{r:02d}', set=TIER_BASE + i, main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireAura', tier=r, pink=False))
        packages.append(dict(name=f'Tier_R{r:02d}_Pink', set=TIER_BASE + i, main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireAuraPink', tier=r, pink=True))
    packages.append(dict(name='Grab_Heavy', set=GRAB_HEAVY_SET, main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireDustBlast'))
    packages.append(dict(name='Grab_HeavyPink', set=GRAB_HEAVY_SET, main='Em1089_00_HellfireBlast', effect='Em1089_00_HellfireDustBlastPink'))
    # 0.12.60: the roar's blur ring, made by the runtime at the roar's hit frame (M.roar); no damage
    packages.append(dict(name='Roar_Blur', set=NO_DAMAGE_SET, main='Em1089_00_RoarBlur', effect='Em1089_00_RoarBlur'))
    # 0.12.61: Teostra's powder cloud (rides the mine, purple / pink), its detonation, and the hot-air burst pieces
    # (emit, landing, heat); all no-damage looks - the damage stays on the hellfire blasts
    packages.append(dict(name='Teo_Cloud', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_TeoCloud'))
    packages.append(dict(name='Teo_CloudPink', set=NO_DAMAGE_SET, main='Em1089_00_HellfireOrb', effect='Em1089_00_TeoCloudPink'))
    packages.append(dict(name='Teo_Blast', set=NO_DAMAGE_SET, main='Em1089_00_TeoBlast', effect='Em1089_00_TeoBlast'))
    packages.append(dict(name='Teo_BlastPink', set=NO_DAMAGE_SET, main='Em1089_00_TeoBlast', effect='Em1089_00_TeoBlastPink'))
    packages.append(dict(name='Teo_Emit', set=NO_DAMAGE_SET, main='Em1089_00_TeoBurst', effect='Em1089_00_TeoEmit'))
    packages.append(dict(name='Teo_Land', set=NO_DAMAGE_SET, main='Em1089_00_TeoBurst', effect='Em1089_00_TeoLand'))
    packages.append(dict(name='Teo_Hot', set=NO_DAMAGE_SET, main='Em1089_00_TeoBurst', effect='Em1089_00_TeoHot'))
    for n, p in enumerate(packages):
        p['fixed'] = FIXED_BASE + n; p['uid'] = FIXED_BASE + n
    print('pfb', build_pfb())
    print('main', build_main('HellfireBlast', 0.25), build_main('HellfireSign', 1.6), build_main('HellfireOrb', 8.0), build_main('HellfireAura', 3600.0), build_main('HellfireFlash', 0.5))
    print('effects', build_effect('HellfireBlast', 'em0159_00_spinattackexplosion'),
          build_effect('HellfireBigBlast', 'em0159_00_blazingdigup'),
          build_effect('HellfireSign', 'em0159_00_spinattackexplosionsign'),
          build_effect('HellfireOrbRock', 'em0159_00_parabolaexplosionrock', follow=True),
          build_effect('HellfireOrbEmber', 'em0159_00_meteorattackrolling', follow=True),
          build_effect('HellfireOrbWisp', 'em0159_00_meteorattackshell', follow=True),
          build_effect('HellfireAura', 'em0159_00_backtackleshell', follow=True),
          build_effect('HellfireAuraPink', 'em0159_00_ceilingattackshell', follow=True),
          build_effect('HellfireFlame', 'em0159_00_blazingbacktackleshell', follow=True),
          build_effect('HellfireFlamePink', 'em0159_00_specialartsimpact', follow=True),
          build_effect('HellfireFlameLit', 'em0159_00_landingparabolaexplosionrock', follow=True),
          build_effect('HellfireFlameLitPink', 'em0159_00_normalspecialartsblazingsign', follow=True),
          build_effect('HellfireFireball', 'em0159_00_blazingdigupsign', follow=True),
          build_effect('HellfireFireballPink', 'tag_2545551497', follow=True),
          build_effect('HellfireDust', 'dust_cloud', follow=True),
          build_effect('HellfireDustPink', 'dust_cloud_pink', follow=True),
          build_effect('HellfireDustBlast', 'dust_ignite'),
          build_effect('HellfireDustBlastPink', 'dust_ignite_pink'))
    print('roar / teo', build_main('RoarBlur', 2.5), build_main('TeoBlast', 3.0), build_main('TeoBurst', 4.0),
          build_effect('RoarBlur', 'em0159_00_roar'),
          build_effect('TeoCloud', 'teo_cloud', follow=True), build_effect('TeoCloudPink', 'teo_cloud_pink', follow=True),
          build_effect('TeoBlast', 'teo_blast'), build_effect('TeoBlastPink', 'teo_blast_pink'),
          build_effect('TeoEmit', 'teo_emit'), build_effect('TeoLand', 'teo_land'), build_effect('TeoHot', 'teo_hot'))
    print('list', build_list(packages))
    print('creator', build_creator(packages))
    by_set = {p['set']: p['uid'] for p in packages if p['name'] != 'Hellfire_Sign' and not p['name'].startswith(('Hellfire_Orb', 'Hellfire_Dust', 'Twin_', 'Tier_', 'Grab_'))}
    uid_of = {p['name']: p['uid'] for p in packages}
    shell_uid = {sid: by_set[rise_hit(sid)] for sid in used}
    with open(LUA_OUT, 'w', encoding='utf-8') as f:
        f.write('-- generated by scripts/build_shells.py; do not edit\nlocal M = {}\n')
        f.write(f'M.sign_uid = {uid_of["Hellfire_Sign"]}\n')
        f.write(f'M.orb_uid = {{rock = {uid_of["Hellfire_OrbRock"]}, ember = {uid_of["Hellfire_OrbEmber"]}, '
                f'wisp = {uid_of["Hellfire_OrbWisp"]}, aura = {uid_of["Hellfire_OrbAura"]}, '
                f'aura_pink = {uid_of["Hellfire_OrbAuraPink"]}, flame = {uid_of["Hellfire_OrbFlame"]}, '
                f'flame_pink = {uid_of["Hellfire_OrbFlamePink"]}, flame_lit = {uid_of["Hellfire_OrbFlameLit"]}, '
                f'flame_lit_pink = {uid_of["Hellfire_OrbFlameLitPink"]}, fireball = {uid_of["Hellfire_OrbFireball"]}, '
                f'fireball_pink = {uid_of["Hellfire_OrbFireballPink"]}, dust = {uid_of["Hellfire_OrbDust"]}, '
                f'dust_pink = {uid_of["Hellfire_OrbDustPink"]}, flash = {uid_of["Hellfire_OrbFlash"]}, '
                f'flash_pink = {uid_of["Hellfire_OrbFlashPink"]}, boom = {uid_of["Hellfire_OrbBoom"]}, '
                f'boom_pink = {uid_of["Hellfire_OrbBoomPink"]}}}\n')
        tiers = {}
        for p in packages:
            if 'tier' in p: tiers.setdefault(p['tier'], {'r': p['tier']})['pink' if p['pink'] else 'purple'] = p['uid']
        f.write(f'M.grab_heavy = {{purple = {uid_of["Grab_Heavy"]}, pink = {uid_of["Grab_HeavyPink"]}}}\n')
        f.write('-- 0.12.20: gas-mine hit tiers (sphere radius r, flash look only), smallest first\n')
        f.write(f'M.mine_tiers = {lua([tiers[r] for r in TIER_R])}\n')
        twins = {by_set[p['twin']]: {} for p in packages if 'twin' in p}
        for p in packages:
            if 'twin' in p: twins[by_set[p['twin']]]['pink' if p['pink'] else 'purple'] = p['uid']
        f.write('-- 0.12.17: ember blast uid -> its kinsect-explosion twins (same hit set)\n')
        f.write(f'M.dust_twin = {lua(twins)}\n')
        f.write(f'M.dust_blast = {{purple = {uid_of["Hellfire_DustBlast"]}, pink = {uid_of["Hellfire_DustBlastPink"]}}}\n')
        f.write(f'M.roar_uid = {uid_of["Roar_Blur"]}\n')
        f.write('-- 0.12.61: Teostra powder cloud / detonation (purple, pink) and hot-air burst pieces (pink)\n')
        f.write('M.teo = {' + ', '.join(f'{k} = {uid_of[n]}' for k, n in (
            ('cloud', 'Teo_Cloud'), ('cloud_pink', 'Teo_CloudPink'), ('blast', 'Teo_Blast'), ('blast_pink', 'Teo_BlastPink'),
            ('emit', 'Teo_Emit'), ('land', 'Teo_Land'), ('hot', 'Teo_Hot'))) + '}\n')
        roar = {}
        for bank, ms in TIMING.items():
            mb = re.match(r'^em1089_00_(\d+)$', bank)
            if not mb: continue
            for m, d in ms.items():
                st = [t['start'] for t in d['tracks'] if t['type'].endswith('EnemyHitAttackTrack') and t['params'].get('_hitDataId') == 28]
                if st: roar[(int(mb.group(1)) << 12) | int(m)] = min(st)
        f.write('-- 0.12.60: roar motions (Rise motion hit 28) -> frame the roar blur is made\n')
        f.write(f'M.roar = {lua(dict(sorted(roar.items())))}\n')
        f.write(f'M.shell_uid = {lua(shell_uid)}\n')
        f.write(f'M.damage = {lua({p["uid"]: sets[p["set"]]["wilds"]["_Attack"] for p in packages})}\n')
        f.write(f'M.radius = {lua({p["uid"]: round(radius.get(p["set"], 0), 2) for p in packages})}\n')
        f.write('-- motion (bank<<12|id) -> { {frame, rise shell id, joint, ox, oy, oz, placement, filter mask, invalid mask}, ... }\n')
        f.write(f'M.tracks = {lua(dict(sorted(tracks.items())))}\n')
        FIL = json.load(open(f'{PORT_ROOT}/out/rise_motseq_filters.json'))
        fil = {int(k): {int(h): int(i) for i, h in v.items()} for k, v in FIL.items() if int(k) in tracks}
        f.write('-- motion -> { [filter name hash] = bit index } (Rise motion-sequence filters)\n')
        f.write(f'M.filters = {lua(dict(sorted(fil.items())))}\n')
        f.write('return M\n')
    print('packages', len(packages), 'tracks in', len(tracks), 'motions;', dict(used))
    # gas-mine launch data (yaw, slide, fuse) and shell-shape IDs (0.11.6) on the regenerated shell rcol
    import subprocess
    subprocess.run([f"{PORT_ROOT}/tools/venv315/bin/python", f"{SCRIPT_DIR}/rise_mines.py"], check=True)
    subprocess.run([f"{PORT_ROOT}/tools/venv315/bin/python", f"{SCRIPT_DIR}/rcol_shape_ids.py", OUT + "Em1089_00_Shell_Attack.rcol.38"], check=True)

