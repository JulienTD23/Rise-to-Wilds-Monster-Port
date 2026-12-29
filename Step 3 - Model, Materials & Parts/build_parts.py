"""Build Magnamalo's Wilds Em0089_00_Param_Parts.user from Rise meat/part/break data.

Structure follows Doshaguma's native EmParamParts (template), conversion rules follow kassent's
Zinogre port (verified): hitzones copied 1:1 (Rise Elect -> Wilds Thunder), part vitals x1.5,
Rise extract colours mapped, one multi-part pool per breakable part, wounds per main part.
Secondary hitzones inside a Rise part group (blades, horn, shell) become weak points linked to
their part, as Doshaguma does for its tongue.

Writes the .user and a JSON map (group/meat -> part or weak-point GUID) for the body rcol builder.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json, re, subprocess, collections
sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U, rcol_wilds as W, rcol_inspect as I

REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
ARM_MEAT, ARM_BLADE_MEAT = 2, 6
RISE_REG = f'{PORT_ROOT}/ref/rszmhrise_fixed.json'
TPL = f'{PORT_ROOT}/input/wilds/natives/stm/gamedesign/enemy/em0152/00/data/em0152_00_param_parts.user.3'
RISE = f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/00'
SG = lambda x: x - 2**32 if x >= 2**31 else x

PARTS_TYPE = {}
for l in open(f'{PORT_ROOT}/input/sdk/wilds_types.jsonl'):
    t = json.loads(l)
    if t['n'] == 'app.EnemyDef.PARTS_TYPE_Fixed':
        PARTS_TYPE = {f['n']: f.get('d') for f in t['f'] if f['n'] != 'value__'}

# Rise part group -> (name, Wilds PARTS_TYPE, wound normal vital, wound size rate)
GROUPS = {0: ('Head', 'HEAD', 380.0, 0.9), 1: ('Torso', 'TORSO', 280.0, 1.0),
          2: ('RightArm', 'RIGHT_FRONT_LEG', 260.0, 0.8), 3: ('LeftArm', 'LEFT_FRONT_LEG', 260.0, 0.8),
          4: ('Back', 'BACK', 260.0, 1.0), 5: ('Tail', 'TAIL', 260.0, 0.9), 6: ('HindLegs', 'HIND_LEGS', 340.0, 0.8)}
EXTRACT = {0: 1, 1: 3, 2: 2, 3: 0}          # Rise Red/White/Orange/None -> Wilds RED/WHITE/ORANGE/NONE
PART_VITAL_SCALE = 1.5

def rdump(path, reg):
    return subprocess.run(['python3', '-I', f'{SCRIPT_DIR}/rdump.py', path, reg], capture_output=True, text=True).stdout

def rise_meats():
    out = []
    for blk in re.findall(r'MeatGroupInfo\n((?:\s+_\w+: .*\n)+)', rdump(f'{RISE}/user_data/em089_00_meat_data.user.2', RISE_REG)):
        v = dict((k, int.from_bytes(eval(x), 'little', signed=True)) for k, x in re.findall(r'(_\w+): (b.*)', blk))
        out.append(v)
    return out

def rise_parts():
    t = rdump(f'{RISE}/user_data/em089_00_datatune.user.2', RISE_REG)
    vit = [int(x) for x in re.findall(r'_Vital: (-?\d+)', t)]
    ext = [int(x) for x in re.findall(r'_ExtractiveType: (\d+)', t)]
    base = int(re.search(r'_baseHpVital: (\d+)', t).group(1))
    return base, vit, ext

def rise_breaks():
    t = rdump(f'{RISE}/user_data/em089_00_parts_break_data.user.2', RISE_REG)
    t = t.split('_PartsLossGroupDataList')[0]
    breaks = {}
    for chunk in t.split('PartsBreakData.PartsBreakGroupData\n')[1:]:
        g = int.from_bytes(eval(re.search(r"_PartsGroup: (b'.*?')", chunk).group(1)), 'little')
        conds = {int(c) for c in re.findall(r'_ConditionId: (\d+)', chunk) if int(c) < 8}
        breaks[g] = max(1, len(conds))
    return breaks

def body_shape_meats():
    R = W.load(f'{RISE}/collision/em089_00_colliders.rcol.20', RISE_REG)
    use, hell = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for rs in R.request_sets:
        root = I.inst(R, rs.instance, maxd=1) if isinstance(rs.instance, int) else {}
        if root.get('$type', '').endswith('EmHitDamageRSData') and root['_Group'] in GROUPS and '嘘' not in rs.info.name:
            for s in rs.group.shapes:
                m = I.inst(R, s.instance, maxd=1)['_Meat']
                (hell if 'おまけ' in s.info.name else use)[root['_Group']][m] += 1   # おまけ = hellfire-state shapes
    return use, hell

def main(out_user, out_map):
    meats = rise_meats(); base_hp, vitals, extracts = rise_parts(); breaks = rise_breaks(); use, hell = body_shape_meats()
    z = U.load(TPL, REG); G = U.Graph(z)
    tf = z.parsed_elements
    root_t = z.object_table[0]
    arr_t = {k: tf[root_t][k].value for k in ('_PartsArray', '_MeatArray', '_MultiPartsArray', '_PartsBreakArray', '_WeakPointArray', '_ScarPointArray')}
    first = {k: tf[v]['_DataArray'].values[0].value for k, v in arr_t.items() if tf[v]['_DataArray'].values}
    gid = lambda n: U.guid(name=f'MagnamaloPort/parts/{n}')
    def vital_list(inst, field, values):
        proto = G.fields(inst)[field].values[0].value
        kids = []
        for v in values:
            c = G.dup(proto); G.fields(c)['_Value'].value = float(v); kids.append(c)
        G.obj_list(inst, field, kids)

    # ---- meats: Rise hitzones 1:1, plus wound hitzones
    meat_guid, meat_insts = {}, []
    def add_meat(key, m):
        i = G.clone(first['_MeatArray'], deep=True); f = G.fields(i)
        u = gid(f'meat/{key}'); U.set_guid(f['_InstanceGuid'], u)
        for k, v in m.items(): f[k].value = int(v)
        meat_guid[key] = u; meat_insts.append(i)
    def wilds_meat(r):
        return {'_Slash': r['_Slash'], '_Blow': r['_Strike'], '_Shot': r['_Shell'], '_Fire': r['_Fire'], '_Water': r['_Water'],
                '_Thunder': r['_Elect'], '_Ice': r['_Ice'], '_Dragon': r['_Dragon'], '_Stun': r['_Piyo'], '_LightPlant': 0}
    for idx, r in enumerate(meats):
        # 0.12.43: the blades share the arm parts (their hurtboxes link to the limbs, category 0), so the arms' normal
        # hitzone (Rise meat 2, Foreleg 38/38/20) takes the Armblade values (meat 6: 45/45/45) - the weak-spot hits
        # are the blades. Wounds still start from Rise's own values (below).
        add_meat(idx, wilds_meat(meats[ARM_BLADE_MEAT] if idx == ARM_MEAT else r))

    # ---- parts (main hitzone = most-used meat of the group's shapes)
    parts, part_insts, mapping = {}, [], {'parts': {}, 'weak_points': {}}
    for g, (name, ptype, _, _) in GROUPS.items():
        main_meat = use[g].most_common(1)[0][0]
        i = G.clone(first['_PartsArray'], deep=True); f = G.fields(i)
        u = gid(f'part/{name}'); U.set_guid(f['_InstanceGuid'], u)
        vital_list(i, '_Vital', [vitals[g] * PART_VITAL_SCALE])
        f['_RodExtract'].value = EXTRACT.get(extracts[g], 0)
        U.set_guid(f['_MeatGuidNormal'], meat_guid[main_meat])
        for k in ('_MeatGuidBreak', '_MeatGuidCustom1', '_MeatGuidCustom2', '_MeatGuidCustom3', '_MeatGuidCustom4', '_MeatGuidCustom5'):
            U.set_guid(f[k], U.guid(raw_hex='00' * 16))
        hell_meat = hell[g].most_common(1)[0][0] if hell[g] else None
        if hell_meat is not None:                              # hellfire-powered hitzone (Rise bonus shapes)
            U.set_guid(f['_MeatGuidCustom1'], meat_guid[hell_meat])
        G.fields(f['_PartsType'].value)['_Value'].value = SG(PARTS_TYPE[ptype])
        f['_IsEnablePartsVital'].value = True
        parts[g] = u; part_insts.append(i)
        mapping['parts'][g] = {'name': name, 'type': ptype, 'guid': str(u), 'main_meat': main_meat, 'hellfire_meat': hell_meat,
                               'vital': vitals[g] * PART_VITAL_SCALE, 'meats': dict(use[g])}

    # ---- weak points for secondary hitzones inside a group
    weak_insts = []
    wp_t = first.get('_WeakPointArray')
    for g, (name, *_ ) in GROUPS.items():
        for m in use[g]:
            if m == mapping['parts'][g]['main_meat']:
                continue
            i = G.clone(wp_t, deep=True); f = G.fields(i)
            u = gid(f'weak/{name}/{m}'); U.set_guid(f['_InstanceGuid'], u)
            U.set_guid(f['_MeatGuid'], meat_guid[m]); U.set_guid(f['_LinkPartsGuid'], parts[g])
            f['_HighLightEffectType'].value = 0
            weak_insts.append(i)
            mapping['weak_points'][f'{g}:{m}'] = str(u)

    # ---- breaks: one multi-part pool per breakable Rise group, break rule targeting it
    multi_insts, break_insts = [], []
    for g, count in sorted(breaks.items()):
        if g not in GROUPS:
            continue
        name, ptype = GROUPS[g][0], GROUPS[g][1]
        v = vitals[g] * PART_VITAL_SCALE
        i = G.clone(first['_MultiPartsArray'], deep=True); f = G.fields(i)
        mu = gid(f'multi/{name}'); U.set_guid(f['_InstanceGuid'], mu)
        vital_list(i, '_Vital', [v * (k + 1) for k in range(count)])
        f['_DefaultEnable'].value = 1; f['_MaxCount'].value = count; f['_Action'].value = 0; f['_Attr'].value = 0
        f['_IsSkipUpdateLinkPartsWhenBroken'].value = True; f['_LinkAll'].value = False
        lg = f['_LinkPartsGuids']; proto = lg.values[0]
        import copy as _c
        e = _c.deepcopy(proto); U.set_guid(e, parts[g]); lg.values = [e]
        f['_IsCustomizePriority'].value = False
        G.fields(f['_PriorityConditions'].value)['_Value'].value = 0
        f['_IsEnableLimitStop'].value = False
        multi_insts.append(i)
        b = G.clone(first['_PartsBreakArray'], deep=True); bf = G.fields(b)
        U.set_guid(bf['_InstanceGuid'], gid(f'break/{name}'))
        bf['_TargetCategory'].value = 1; U.set_guid(bf['_TargetDataGuid'], mu)
        bf['_ExcuteCount'].value = 1; bf['_MaxCount'].value = count; bf['_Condition'].value = 0; bf['_ConditionCount'].value = 0
        G.fields(bf['_PartsType'].value)['_Value'].value = SG(PARTS_TYPE[ptype])
        break_insts.append(b)

    # ---- wounds (scar points), one per main part, kassent's rules
    scar_insts = []
    for g, (name, ptype, normal, size) in GROUPS.items():
        r = meats[mapping['parts'][g]['main_meat']]
        wm = wilds_meat(r)
        for k in ('_Slash', '_Blow', '_Shot'):
            wm[k] = min(100, max(wm[k] + 10, 65))
        add_meat(f'wound/{name}', wm)
        i = G.clone(first['_ScarPointArray'], deep=True); f = G.fields(i)
        U.set_guid(f['_InstanceGuid'], gid(f'scar/{name}'))
        vital_list(i, '_NormalVital', [normal]); vital_list(i, '_TearVital', [100.0 if g == 0 else 30.0]); vital_list(i, '_RawScarVital', [100.0])
        U.set_guid(f['_MeatGuid'], meat_guid[f'wound/{name}']); U.set_guid(f['_LinkPartsGuid'], parts[g])
        f['SizeRate'].value = size; f['_Num'].value = 1; f['StampSizeRate'].value = 1.0
        scar_insts.append(i)

    # ---- containers + root
    def container(key, kids):
        c = G.clone(arr_t[key], deep=False); G.obj_list(c, '_DataArray', kids); return c
    cont = {'_PartsArray': container('_PartsArray', part_insts), '_MeatArray': container('_MeatArray', meat_insts),
            '_MultiPartsArray': container('_MultiPartsArray', multi_insts), '_PartsBreakArray': container('_PartsBreakArray', break_insts),
            '_WeakPointArray': container('_WeakPointArray', weak_insts), '_ScarPointArray': container('_ScarPointArray', scar_insts)}
    leg = [G.clone(x.value, deep=True) for x in tf[root_t]['_LegendaryScarNumArray'].values]
    root = G.clone(root_t, deep=False); rf = G.fields(root)
    for k, c in cont.items(): rf[k].value = c
    G.obj_list(root, '_LegendaryScarNumArray', leg)
    rf['_BaseHealth'].value = base_hp
    data = G.commit(root)
    open(out_user, 'wb').write(data)
    # verify
    V = U.load(out_user, REG)
    vr = V.parsed_elements[V.object_table[0]]
    n = {k: len(V.parsed_elements[vr[k].value]['_DataArray'].values) for k in cont}
    mapping['meat_guids'] = {str(k): str(v) for k, v in meat_guid.items()}
    json.dump(mapping, open(out_map, 'w'), indent=1)
    print(f'{out_user.split("/")[-1]}: {len(data)} bytes, base HP {base_hp}, counts {n}')

if __name__ == '__main__':
    main(*sys.argv[1:3])
