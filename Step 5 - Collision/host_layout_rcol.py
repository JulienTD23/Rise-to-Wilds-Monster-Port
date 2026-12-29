"""Body and sensor rcols in Doshaguma's own request-set layout, filled with Magnamalo's shapes.

The host's code activates collision request sets by Doshaguma's IDs/keys (field0 = request-set ID,
key_name = 'Head', 'BodyPress', 'SensorReceiver', ...). The first build used kassent's layout (meant for
his own runtime), so none of Magnamalo's hurtboxes, press shapes or sensors were ever switched on:
no aggro, no collision, no damage. Here Doshaguma's current layout is the template (converted
rcol.28 -> rcol.38), and only the shapes and part links change.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, copy, json, uuid
sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W, rcol_inspect as I
from rise2wilds_body import MultiBuilder
from file_handlers.rcol.rcol_structures import calc_hash
from file_handlers.rsz.rsz_data_types import U32Data
import build_host_remap as HR

V28 = f'{PORT_ROOT}/ref/rszmhwilds_merged2.json'
V38 = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
DOSHA = f'{PORT_ROOT}/input/wilds/natives/stm/gamedesign/enemy/em0152/00/collision/collider'
OUT = f'{PORT_ROOT}/out/MagnamaloPort/natives/STM/GameDesign/Enemy/Em1089/00/Collision/Collider'
PREFIX = 'Em1089_00'

PART = dict(head='0cc7dac3009ba35593ea8aa3cc20cd6a', torso='d34f8cee5f51335487b42dfbd2526985',
            rarm='ef8c65cbd1cd565f96a7f4ec345dfe15', larm='083a319024e27b58b8974189274f24db',
            back='2322d9fb9839255b978a71c72ca39bee', tail='8838ee3e71b4b459b2edfeb17776160f',
            hind='1a03654dce85235fbfdb2b8c93a4a1b5')
WEAK = dict(rarm='93947037a56e165fa9e2d83323beb107', larm='d5bd1f19184df45fa22080407a46f515',
            tail='1745eb026315fc5389e738fc155b2bd1')
WEAK_TO_PART = {WEAK['rarm']: PART['rarm'], WEAK['larm']: PART['larm'], WEAK['tail']: PART['tail']}


def to_v38(r):
    """Re-type a rcol.28 loaded with the v28 templates so it writes as rcol.38 (adds the request-set index
    field that current RequestSetColliderUserData types carry, and current CRCs)."""
    reg38 = W.registry(V38)
    z = r.rsz
    owner = {}
    for rs in r.request_sets:
        owner[z.object_table[rs.info.request_set_userdata_index]] = rs.index
        for k in range(len(rs.group.shapes)):
            owner[z.object_table[rs.info.group_userdata_index_start + k]] = rs.index
    for i, ii in enumerate(z.instance_infos):
        if i == 0:
            continue
        t38 = reg38.get_type_info(ii.type_id)
        if not t38:
            continue
        ii.crc = int(t38['crc'], 16)
        names = [f['name'] for f in t38['fields']]
        f = z.parsed_elements.get(i)
        if f is not None and 'v2' in names and 'v2' not in f:
            new = {}
            for k, v in f.items():
                new[k] = v
                if k == 'v1':
                    new['v2'] = U32Data(owner.get(i, 0), 'System.UInt32')
            z.parsed_elements[i] = new
    r.type_registry = reg38
    z.type_registry = reg38
    return r


def remap_joint(name):
    if not name:
        return name
    return HR.magna_joint(name)


def clean(shapes):
    out = []
    for s in shapes:
        s = copy.deepcopy(s); s.info.ignore_tag_bits = 0; s.info.status = 0; s.info.cmat_path = None; out.append(s)
    return out


# Request-set status = whether the set is live from spawn (Doshaguma: 1 for the always-on hurtboxes and
# press, 0 for sets its motions switch on with DamageCollision_Em tracks, 2 for one sensor). Magnamalo's
# motions have no such tracks, so the sets that carry its back and blade hitzones must start live.
FORCE_LIVE = {'body': {'L_Arm_Enchant', 'R_Arm_Enchant', 'Vitals_Tongue', 'Tongue'}, 'sensor': set()}
# Fifth and sixth tests: with sets live from spawn the game crashed while instantiating the monster. Every set
# now starts off (status 0, as in the build that loaded and ran), and the Lua runtime registers the body
# sets itself a moment after spawn, in stages, logging before each step.
ALL_OFF = True


def build(kind, roles, out_name):
    T = to_v38(W.load(f'{DOSHA}/em0152_00_{kind}.rcol.28', V28))
    B = MultiBuilder(T)
    groups, sets, report = [], [], []
    for rs in T.request_sets:
        key = rs.info.key_name
        shapes, edit = roles[key](rs)
        g = copy.deepcopy(rs.group)
        g.shapes = shapes; g.info.num_shapes = len(shapes)
        n = len(sets)
        rs_ud, start, ids = B.add(rs, n, len(shapes), f'{PREFIX}_{kind.title()}', edit)
        x = copy.copy(rs); x.info = copy.copy(rs.info)
        x.info.request_set_index = n; x.info.group_index = len(groups)
        if ALL_OFF: x.info.status = 0
        elif key in FORCE_LIVE[kind]: x.info.status = 1      # otherwise keep Doshaguma's status
        x.info.request_set_userdata_index = rs_ud; x.info.group_userdata_index_start = start
        x.group = g; x.shape_userdata = ids; x.instance = B.objtab[rs_ud]
        groups.append(g); sets.append(x)
        report.append((rs.info.field0, key, len(shapes), x.info.status))
    B.commit()
    T.groups, T.request_sets = groups, sets
    T.header.num_groups = len(groups); T.header.num_request_sets = len(sets)
    T.header.num_user_data = sum(len(x.shape_userdata) for x in sets)
    T.header.max_request_set_id = max(x.info.field0 for x in sets)
    data = T.write(38)
    path = f'{OUT}/{out_name}'
    open(path, 'wb').write(data)
    V = W.load(path, V38)
    assert [(x.info.field0, x.info.key_name, len(x.group.shapes), x.info.status) for x in V.request_sets] == report
    print(out_name, len(data), 'bytes')
    for r in report: print('   f0 %-4s %-22s %d shapes, status %d' % r)


# Seventh test: the game still crashed while instantiating the monster, before the Lua runtime ever saw it.
# Since the build that loaded, the rcols' only other change is that the part links became valid (the GUID
# byte-order fix). Doshaguma and kassent's Zinogre only ever link request sets to parts (category 0); the
# weak-point links (category 1) here are the unusual ones, so they now link to their parts instead.
WEAK_AS_PARTS = True    # 0.12.43: reverted (blade weak-point links misbehaved in game); arm parts use armblade values instead
NO_PART_LINKS = False        # fallback build: no part links at all (as in the build that loaded)


def damage(guid, category, priority):
    if NO_PART_LINKS:
        guid, category = None, 0
    elif WEAK_AS_PARTS and category == 1:
        guid, category = WEAK_TO_PART[guid], 0
    def edit(b, E):
        p = b.elems[E['_Parts'].value]
        raw = bytes.fromhex(guid) if guid else b'\0' * 16      # GUIDs above are file byte order
        p['_PartsDataGuid'].raw_bytes = raw
        p['_PartsDataGuid'].guid_str = str(uuid.UUID(bytes_le=raw))
        p['_Category'].value = category
        b.elems[E['_PriorityFixed'].value]['_Value'].value = priority
    return edit


def trim_press(shapes):
    """Rise's press group has 52 capsules; Doshaguma's BodyPress has 12 and its arm press sets 2 each (kassent's
    Zinogre also uses a handful). Keep 12 in the same spread: 5 core (spine, neck, head), 2 per arm (the
    largest, plus the largest forearm/hand one), 1 per hind leg, 1 tail."""
    j = lambda x: x.info.primary_joint_name_str or ''
    r = lambda x: getattr(x.shape, 'radius', 0.0)
    top = lambda xs, n: sorted(xs, key=r, reverse=True)[:n]
    core = top([x for x in shapes if j(x).startswith(('Spine', 'Neck', 'Head', 'Tongue'))], 5)
    arms = {}
    for side in ('L_', 'R_'):
        a = [x for x in shapes if j(x).startswith((side + 'Arm', side + 'Finger')) and 'Blade' not in j(x)]
        big = top(a, 1)
        far = top([x for x in a if j(x).startswith((side + 'Arm_02', side + 'Arm_03', side + 'Finger')) and x not in big], 1)
        arms[side] = big + far
    legs = top([x for x in shapes if j(x).startswith(('L_Leg', 'L_Foot'))], 1) + top([x for x in shapes if j(x).startswith(('R_Leg', 'R_Foot'))], 1)
    tail = top([x for x in shapes if j(x).startswith('Tail')], 1)
    body = core + arms['L_'] + arms['R_'] + legs + tail
    assert len(body) == 12, len(body)
    return body, arms


def body():
    M = W.load(f'{PORT_ROOT}/out/work/Em1089_00_Body_rise.rcol.38', V38)   # Magnamalo shapes from the Rise conversion (rise2wilds_body.py output)
    G = {str(g.info.name): g.shapes for g in M.groups}
    press_all = clean(G['押しアタリ'])
    press, arm_press = trim_press(press_all)
    side = lambda shapes, s: [x for x in shapes if (x.info.primary_joint_name_str or '').startswith(s)] or shapes[:1]
    arm = lambda s: clean(arm_press[s])
    keep = lambda rs: None
    roles = {
        'SoundReaction': lambda rs: (clean(G['']), damage(None, 0, 7)),
        'L_Arm_Enchant': lambda rs: (clean(G['左腕_弱点6']), damage(WEAK['larm'], 1, 5)),
        'R_Arm_Enchant': lambda rs: (clean(G['右腕_弱点6']), damage(WEAK['rarm'], 1, 5)),
        'Head': lambda rs: (clean(G['頭部']), damage(PART['head'], 0, 6)),
        'Body': lambda rs: (clean(G['胴体']), damage(PART['torso'], 0, 7)),
        'L_Arm': lambda rs: (clean(G['左腕']), damage(PART['larm'], 0, 6)),
        'R_Arm': lambda rs: (clean(G['右腕']), damage(PART['rarm'], 0, 6)),
        'L_Leg': lambda rs: (clean(side(G['後ろ足'], 'L_')), damage(PART['hind'], 0, 8)),
        'R_Leg': lambda rs: (clean(side(G['後ろ足'], 'R_')), damage(PART['hind'], 0, 8)),
        'Vitals_Tongue': lambda rs: (clean(G['尻尾_弱点7']), damage(WEAK['tail'], 1, 5)),
        'Hip': lambda rs: (clean(G['尻尾']), damage(PART['tail'], 0, 6)),
        'BodyPress': lambda rs: (press, lambda b, E: None),
        'Press_R_Arm': lambda rs: (clean(arm('R_')), lambda b, E: None),
        'Press_L_Arm': lambda rs: (clean(arm('L_')), lambda b, E: None),
        'Press_L_Arm_Enchant': lambda rs: (clean(arm('L_')), lambda b, E: None),
        'Press_R_Arm_Enchant': lambda rs: (clean(arm('R_')), lambda b, E: None),
        'Tongue': lambda rs: (clean(G['背中']), damage(PART['back'], 0, 6)),   # 0.12.47: 6 (was 7, lost to the torso it sits in)
        'Push_Boss': lambda rs: (clean(G['敵同士押しアタリ']), lambda b, E: None),
    }
    build('body', roles, 'Em1089_00_Body.rcol.38')


def sensor():
    def own(rs):
        shapes = clean(rs.group.shapes)
        for s in shapes:
            for a in ('primary', 'secondary'):
                n = getattr(s.info, f'{a}_joint_name_str')
                m = remap_joint(n)
                setattr(s.info, f'{a}_joint_name_str', m); setattr(s.info, f'{a}_joint_name_hash', calc_hash(m))
        return shapes, (lambda b, E: None)
    roles = {k: own for k in ('Hagitori', 'DownSensorPLPut', 'SensorReceiver', 'CameraAdjust')}
    build('sensor', roles, 'Em1089_00_Sensor.rcol.38')


if __name__ == '__main__':
    which = sys.argv[1:] or ['sensor', 'body']
    if 'sensor' in which: sensor()
    if 'body' in which: body()
