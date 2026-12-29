"""Compile Magnamalo's Rise Master Rank AI and attack programs into a Lua data module.

Inputs (made by rise_ai_export.py / rise_fsm_export.py / rise_ai_reach.py):
  out/rise_em089_ai.json        every Rise ThinkData file (ai_fsm_user_data + act_tbl_user_data)
  out/rise_mr_reach.json        files reachable from the Master Rank hub
  out/rise_em089_fsm_full.json  the whole Rise motion FSM (em089.motfsm2)
  out/rise_em089_actno.json     category -> ActionNo -> FSM state
  out/rise_tree_leaves.json     Rise motion tree (bank 50) -> leaf motions
  out/rise_motnames.json        motion names and end frames
  rise_timing.json              EnemyMotEndTrack frames
  redirect.lua                  M.exists: motions present in the Wilds motbank

Output: reframework/autorun/magnamalo_port/moveset_data.lua
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import json, re, sys, collections

OUT = sys.argv[1] if len(sys.argv) > 1 else f'{PORT_ROOT}/out/MagnamaloPort/reframework/autorun/magnamalo_port/moveset_data.lua'
AI = json.load(open(f'{PORT_ROOT}/out/rise_em089_ai.json'))
REACH = json.load(open(f'{PORT_ROOT}/out/rise_mr_reach.json'))
FSM = json.load(open(f'{PORT_ROOT}/out/rise_em089_fsm_full.json'))
ACTNO = json.load(open(f'{PORT_ROOT}/out/rise_em089_actno.json'))
LEAVES = json.load(open(f'{PORT_ROOT}/out/rise_tree_leaves.json'))
NAMES = json.load(open(f'{PORT_ROOT}/out/rise_motnames.json'))
TIMING = json.load(open(f'{PORT_ROOT}/out/MagnamaloPort/rise_timing.json'))
REDIR = open(f'{PORT_ROOT}/out/MagnamaloPort/reframework/autorun/magnamalo_port/redirect.lua').read()
EXISTS = {int(x) for x in re.findall(r'\[(\d+)\] = true', REDIR.split('M.exists')[1])}
HUB = 'em089_00_attack_stance_same_main_master'

def short(k): return k.split('/')[-1].split('.user')[0]
byshort = {short(k): k for k in AI}
warn = collections.Counter()

# Tables Rise starts outside the Master Rank hub, which the runtime's hellfire state pushes itself:
#   unique interrupts (Large Breath into the pink stage, Gas Burst when it times out) and the anger-start routine
#   (Fury expand / clad roar). Add them and everything they reference.
EXTRA_ROOTS = ['em089_act_209', 'em089_act_023', 'em089_act_103']
def _refs(k):
    out = []
    for root in AI[k]:
        if not root: continue
        for st in root.get('_StateList', []):
            r = (st.get('_ReferenceThinkData') or {}).get('$ref')
            if r and short(r) in byshort: out.append(byshort[short(r)])
    return out
REACH = list(REACH)
_todo = [byshort[n] for n in EXTRA_ROOTS]
while _todo:
    k = _todo.pop()
    if k in REACH: continue
    REACH.append(k); _todo.extend(_refs(k))

# ----------------------------------------------------------------- Lua writer
def lua(v, ind=''):
    if v is None: return 'nil'
    if v is True: return 'true'
    if v is False: return 'false'
    if isinstance(v, (int,)): return str(v)
    if isinstance(v, float): return repr(round(v, 4))
    if isinstance(v, str): return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        return '{' + ','.join(lua(x, ind) for x in v) + '}'
    if isinstance(v, dict):
        parts = []
        for k, x in v.items():
            key = k if isinstance(k, str) and re.match(r'^[A-Za-z_]\w*$', k) else f'[{lua(k)}]'
            parts.append(f'{key}={lua(x, ind)}')
        return '{' + ','.join(parts) + '}'
    raise TypeError(type(v))

# ----------------------------------------------------------------- think data
def tname(o): return o['$t'].split('.')[-1]
def cond(c):
    t = tname(c); neg = c.get('v2_Condition', True) is False
    if t == 'EnemyAiFsmCondition': r = ['T']
    elif t == 'EnemyActionEnd': r = ['AE']
    elif t == 'EnemyRoutineLotCase': r = ['Lot', c.get('_TransitionValue', 0)]
    elif t == 'EnemyTargetDistanceCheck': r = ['Dist', c['_checkDistance'], c.get('_DistanceType', 0)]
    elif t == 'EnemyCheckMultiPartsEnable': r = ['Parts', c.get('_selectMultiPartsName', '')]
    elif t == 'EnemyBTCTargetRange': r = ['Range', c.get('rangeType', 0)]
    elif t == 'Em089CheckThinkTimer': r = ['Timer', c['_TimerUniqueId']]
    elif t == 'EnemyRandomIntCase': r = ['Rnd', c['PercentValue']]
    elif t == 'EnemyTargetLRCheck': r = ['LR', c.get('lrCheck', 0)]
    elif t == 'EnemyTargetLRAngleCheck': r = ['Ang', c['VisionRange']]
    elif t == 'EnemyCheckQuestRank': r = ['Rank', c['_EnemyLevel']]
    elif t == 'EnemyBTCFeelingCheck': r = ['Feel', c.get('check_type', 0)]
    elif t == 'Em089_FsmCheckUniqueStance': r = ['Stance', c.get('_stance', 0)]
    elif t == 'Em089_CheckFuryStatus': r = ['Fury']
    elif t == 'Em089CheckThinkCounter': r = ['Cnt', c['_CounterUniqueId'], c.get('_CheckType', 0), c.get('_CheckValue', 0)]
    elif t == 'EnemyCheckHpRate': r = ['Hp', c['_Rate']]
    # not modelled: hunter-vs-otomo target type, wirebug binds, Rise status checks -> never true
    elif t in ('EnemyCheckTargetType', 'EnemyBindWireCheck', 'EnemyCheckConditionDamage'): r = ['F']
    else:
        warn['cond ' + t] += 1; r = ['?', t]
    if neg: r = ['Not', r]
    return r

CATS = {'Em089_00ActionSetAttack': 'Attack', 'Em089_00ActionSetMove': 'Move', 'Em089_00ActionSetNormal': 'Normal'}
def tbl(o): return [o.get('_Category', 0), o.get('_TableNo', 0)]
def action(a):
    t = tname(a)
    if t == 'EnemyBTAActionTableSet':
        info = a.get('_ActionTableInfo') or {}
        if a.get('set_type', 0) == 0 and info.get('_Category', 0) in (0, 1):
            return ['Reg', info.get('_Category', 0), info.get('_TableNo', 0)]
        return None
    if t == 'EnemyRoutineLotSet':
        return ['LotSet', [[ci['_TransitionRate'], tbl(ci['_TransitionActTbl']), [tbl(x) for x in ci.get('_CheckPrevTableInfoList') or []]]
                           for ci in a['_ConditionInfoList']]]
    if t == 'EnemyRemoveActionTableHistory': return ['Unreg', a.get('_Category', 0), a.get('_TableNo', 0)]
    if t == 'EnemyRandomIntSet': return ['RndSet', a.get('RandomValueSum', 100)]
    if t == 'Em089ThinkCounterClear': return ['CntClr', a['_CounterUniqueId']]
    if t == 'Em089ThinkCounterAdd': return ['CntAdd', a['_CounterUniqueId'], a.get('_AddValue', 1)]
    if t == 'Em089ThinkTimerReset': return ['TmrRst', a['_TimerUniqueId']]
    if t in CATS:
        r = ['Act', CATS[t], a['_ActionNo'], a.get('_motSeqFilterHashKey', 0)]
        parts = None
        if t == 'Em089_00ActionSetNormal' and any(a.get(k) for k in ('_arm', '_face', '_tail')):
            parts = {'arm': a.get('_arm', 0), 'face': a.get('_face', 0), 'tail': a.get('_tail', 0)}
        var = a.get('_ActionTuneVariationDataID', 0)
        if parts or var:
            r.append(parts)
        if var:
            r.append(var)
        return r
    if t == 'Em089_05ActionSetAttack': return ['Act05', a['_ActionNo']]
    if t in ('EnemyNoCancelSet', 'EnemyNoCancelReset', 'EnemyDummyCommandTrace', 'EnemySetTargetOffset',
             'EnemyUpdateTarget', 'WwiseSituationVoiceEvent'): return None
    warn['action ' + t] += 1
    return None

think = {}
for k in REACH:
    roots = [r for r in AI[k] if r]
    if not roots: continue
    states = {}
    for st in roots[0].get('_StateList', []):
        acts = [x for x in (action(a) for a in st['_ActionList']) if x]
        tr = []
        for c in st['_ConditionList']:
            e = {'to': c['_NextStateID'], 'c': cond(c['_Condition'])}
            if c.get('_IsUnderLayerEnd'): e['u'] = True
            if c.get('_IsActionEnd'): e['e'] = True
            tr.append(e)
        s = {}
        if acts: s['a'] = acts
        if tr: s['t'] = tr
        ref = st.get('_ReferenceThinkData')
        if ref and '$ref' in ref:
            r = short(ref['$ref'])
            if r in byshort: s['ref'] = r
            else: warn['missing ref ' + r] += 1
        states[st['_ID']] = s
    think[short(k)] = states

# ----------------------------------------------------------------- params
def rsz_user(path):
    sys.path.insert(0, f'{SCRIPT_DIR}'); import rszparse, struct
    T = rszparse.load(f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
    out, _, _ = rszparse.parse(open(path, 'rb').read(), T)
    return out
base = f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/'
timers = {}
for x in rsz_user(base + 'common/user_data/em089_think_param_data.user.2'):
    if x and x[0].endswith('EnemyThinkTimerData'): timers[x[1]['_UniqueId']] = x[1]['_Timer']
ranges = None
for x in rsz_user(base + '00/user_data/em089_00_range_data.user.2'):
    if x and x[0].endswith('EnemyRange.RangeInfo') and ranges is None: ranges = [round(v, 3) for v in x[1]['_RangeDistance']]

# ----------------------------------------------------------------- programs
byid = {(n['id'], n['ex']): n for n in FSM}
def mid(b, m): return (b << 12) | m
def nm(b, m): return NAMES.get('em089_00_%02d' % b, {}).get(str(m))
missing_mot = collections.Counter()
def mot_ok(b, m):
    if mid(b, m) in EXISTS: return True
    missing_mot[(b, m)] += 1; return False
def leaf_spec(b, m):
    """A direct motion id; bank-50 trees become their leaf list (picked by blend ratio at runtime)."""
    if b == 50:
        lf = LEAVES.get(str(m))
        if not lf: missing_mot[(b, m)] += 1; return None
        ids = [mid(x, y) for x, y in lf[1] if mot_ok(x, y)]
        return {'leaf': ids, 'tree': lf[0]} if ids else None
    if b == 0 and m in (0, 0xFFFFFFFF): return None
    return mid(b, m) if mot_ok(b, m) else None
def single(mi): return leaf_spec(mi['_Id']['_BankID'], mi['_Id']['_MotionID'])
def multi(mi):
    ids = mi['_Id']; out = {}
    for k in 'ABCDEF':
        x = ids['_' + k]
        if x['_BankID'] or x['_MotionID']:
            s = leaf_spec(x['_BankID'], x['_MotionID'])
            if s is not None: out[k] = s
    return out or None
def play_spec(a):
    pt = a.get('_PlayType', 0); mi = a.get('_MotInfo') or {}; t = mi.get('$t', '').split('.')[-1]
    if pt == 0 or t == 'SingleMotInfo':
        if a.get('v3_BankID') or a.get('v4_MotionID'):
            s = leaf_spec(a['v3_BankID'], a['v4_MotionID'])
        else:
            s = single(mi) if t == 'SingleMotInfo' else None
        return s and {'k': 'd', 'm': s}
    if t == 'MultiMotInfo': s = multi(mi); return s and {'k': 'm', 'v': s}
    if t == 'LeftRightSingleMotInfo':
        l, r = single(mi['_LeftInfo']), single(mi['_RightInfo'])
        return (l or r) and {'k': 'lr', 'l': l or r, 'r': r or l}
    if t == 'LeftRightMultiMotInfo':
        l, r = multi(mi['_LeftInfo']), multi(mi['_RightInfo'])
        return (l or r) and {'k': 'lrm', 'l': l or r, 'r': r or l}
    if t == 'SequenceMotInfo':
        seq = [single(p['_MotInfo']) for p in mi['_MotList'] if p['_MotInfo']['$t'].endswith('SingleMotInfo')]
        seq = [x for x in seq if x is not None]
        return seq and {'k': 'seq', 'v': seq}
    warn['play ' + t] += 1
    return None

def pcond(c):
    if not c: return ['T']
    t = tname(c)
    if t == 'EnemyMotionEnd': return ['ME']
    if t == 'Em089CheckMotionDirection': return ['Dir', c.get('CheckDir', 0)]
    if t == 'EnemyGroundCheck': return ['Ground']
    # GasBreakDown: the three-motion loop flags are for a re-entered (chained) down, false on a fresh one;
    # the down loop lasts the action-tune time (hash 639851111 = 8 s in em089_actiontune_data)
    if t == 'EnemyThreeMotionLoopTimerFlag': return ['No']
    if t == 'EnemyMotionFsmTimerCheck':
        return ['Timer', {639851111: 8.0}.get((c.get('_CheckTime') or {}).get('_hash'), 8.0)]
    warn['pcond ' + t] += 1
    return ['ME']

progs, index = [], {}
for cat in ('Attack', 'Move', 'Normal', 'Damage'):
    for no, (key, name) in ACTNO[cat].items():
        if cat == 'Damage' and no != '5': continue      # only the hellfire topple (GasBreakDown)
        top = byid[tuple(key)]
        kids = [tuple(c) for c in top['children']]
        local = {k: i + 1 for i, k in enumerate(kids)}
        states = []
        for k in kids:
            n = byid[k]; st = {'n': n['name']}
            for a in n['actions']:
                t = tname(a)
                if t == 'EnemyPlayMotion':
                    sp = play_spec(a)
                    if sp:
                        if a.get('_IsLoop'): sp['loop'] = True
                        if a.get('_EnableSetStartFrame'): sp['sf'] = a['_StartFrame']
                        if a.get('_EnableSetEndFrame'): sp['ef'] = a['_EndFrame']
                        if a.get('_EnableSetInterpolation'): sp['ip'] = a['_InterpolationFrame']
                        # Rise EnemyPlayMotion._LrSelectType: 0 Target (pick the side now), 1 UseOld (keep the side
                        # chosen earlier, also across actions), 2 LastFoot, 3 OwnerWall, 4 NaviDir, 5 TargetDir
                        if a.get('_LrSelectType'): sp['lrs'] = a['_LrSelectType']
                        st['p'] = sp
                elif t == 'EnemyCalcBlendRatioFromAngle':
                    st['ba'] = [a.get('_maxAngL', 90.0), a.get('_maxAngR', 90.0)]
                elif t == 'EnemyCalcBlendRatioFromTargetDistance':
                    st['bd'] = [a.get('_minDist', a.get('_MinDistance', 0.0)), a.get('_maxDist', a.get('_MaxDistance', 20.0))]
                elif t in ('EnemyActionEndNotify', 'EnemyDieActionEndNotify'):
                    st['fin'] = True
                elif t in ('EnemyDynDistMovToTgtAlongSpline', 'EnemyDynamicDistPosAddToTarget'):
                    # move the body to (target + offset) over N frames, distance clamped; values from action tune data
                    st['mv'] = {'k': 'spline' if 'Spline' in t else 'dyn', 'init': bool(a.get('_IsInit')),
                                'rev': bool(a.get('_IsReverseDirWhenOpposite'))}
                elif t == 'EnemyPosAddToTarget':
                    st['home'] = True
            tr = []
            for t in n['trans']:
                to = local.get(tuple(t['to']))
                if to: tr.append([to, pcond(t['cond'])])
            if tr: st['t'] = tr
            states.append(st)
        start = local.get(tuple(top['start'][0])) if top['start'] else 1
        index.setdefault(cat, {})[int(no)] = len(progs) + 1
        progs.append({'name': name, 'cat': cat, 'no': int(no), 's0': start, 'st': states})

# Rise action tune data (move distances / frames for the pounces)
import rszparse, struct
_RT = rszparse.load(f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
_objs = rszparse.parse(open(f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/common/user_data/em089_actiontune_data.user.2', 'rb').read(), _RT)[0]
PNAME = {2746837270: 'ofs', 831858355: 'min', 3597572977: 'max', 2817271020: 'fmin', 3723130704: 'fmax',
         4099177456: 'ofs', 1152148149: 'frames', 4276462785: 'min', 4224805048: 'max'}
_parent = {}
for x in _objs:
    if x and x[0].endswith('EnemyActionTuneActionData'):
        for v in x[1]['_VariationDataList']: _parent[v] = x[1]['_ActionDataID']
TUNE = {}
for k, x in enumerate(_objs):
    if not x or not x[0].endswith('VariationData'): continue
    vals = {}
    for L in ('_FloatParamList', '_IntParamList', '_UIntParamList', '_Vec3ParamList', '_BoolParamList'):
        for q in x[1][L]:
            q = _objs[q][1] if isinstance(q, int) else q
            nmq = PNAME.get(q['ParamID'])
            if not nmq: continue
            v = q['Value']
            if isinstance(v, (bytes, bytearray)):
                v = list(struct.unpack_from('<3f', v, 0))
                v = [round(c, 3) for c in v]
            elif isinstance(v, float):
                v = round(v, 3)
            vals[nmq] = v
    if 'min' in vals and k in _parent:
        TUNE.setdefault(_parent[k], {})[x[1]['_VariationDataID']] = vals
# root-bone horizontal distance per clip (to know how far the animation itself travels)
_rt = json.load(open(f'{PORT_ROOT}/out/rise_root_trans.json'))
ROOT_XZ = {mid(int(b), int(m)): v[0] for b, ms in _rt.items() for m, v in ms.items() if v[0] >= 0.05}

# EnemyMotEndTrack: earlier logical end frames
mot_end = {}
for bank, ms in TIMING.items():
    if not re.match(r'^em1089_00_\d+$', bank): continue
    b = int(bank.split('_')[-1])
    for m, d in ms.items():
        for t in d['tracks']:
            if t['type'] == 'snow.enemy.EnemyMotEndTrack' and t['filters'] == [0, 0, 0]:
                mot_end[mid(b, int(m))] = t['start']
# Rise turn-toward-target windows (native RotAdjustTargetRange too; the runtime tops them up if they don't act)
turns = collections.defaultdict(list)
for bank, ms in TIMING.items():
    if not re.match(r'^em1089_00_\d+$', bank): continue
    b = int(bank.split('_')[-1])
    for m, d in ms.items():
        for t in d['tracks']:
            if t['type'] in ('snow.enemy.EnemyTurnTargetRangeTrack', 'snow.enemy.EnemyTurnTargetTrack') and t['filters'] == [0, 0, 0]:
                pr = t['params']
                turns[mid(b, int(m))].append([round(t['start'], 2), round(max(t['end'], t['start'] + 1), 2),
                                             float(pr.get('_turnAng', 0.0)), float(pr.get('_ofsAng', 0.0))])
end_frames = {}
for bank, ms in NAMES.items():
    if not re.match(r'^em089_00_\d+$', bank): continue
    b = int(bank.split('_')[-1])
    for m, (n, e) in ms.items(): end_frames[mid(b, int(m))] = e

# ----------------------------------------------------------------- write
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('-- generated by scripts/build_moveset.py from Magnamalo\'s Rise data; do not edit\n')
    f.write('-- THINK: Rise ThinkData state machines reachable from the Master Rank hub.\n')
    f.write('-- PROG: Rise motion-FSM programs (one per Attack/Move/Normal ActionNo).\n')
    f.write('local M = {}\n')
    f.write(f'M.hub = {lua(HUB)}\n')
    f.write(f'M.timers = {lua(timers)}\n')
    f.write(f'M.ranges = {lua(ranges)}\n')
    f.write('M.think = {}\n')
    for k, st in sorted(think.items()):
        f.write(f'M.think[{lua(k)}] = {{\n')
        for sid, s in sorted(st.items()):
            f.write(f'  [{sid}]={lua(s)},\n')
        f.write('}\n')
    f.write(f'M.index = {lua(index)}\n')
    f.write('M.prog = {\n')
    for p in progs:
        f.write(f'  {lua(p)},\n')
    f.write('}\n')
    f.write('-- Rise action tune data used by body moves: tune[ActionNo][variation] (Attack category)\n')
    f.write(f'M.tune = {lua(TUNE)}\n')
    f.write(f'M.root_xz = {lua(ROOT_XZ)}\n')
    hom = json.load(open(f'{PORT_ROOT}/out/rise_homing.json'))
    f.write('-- Rise distance homing windows per motion: {start, end, min, max, ofs_x, ofs_z, clip_dx, clip_dz}\n')
    f.write(f'M.homing = {lua({int(k): v for k, v in hom.items() if int(k) in EXISTS})}\n')
    f.write(f'M.mot_end = {lua(mot_end)}\n')
    f.write(f'M.end_frame = {lua(end_frames)}\n')
    f.write(f'M.turn = {lua(dict(turns))}\n')
    ry = json.load(open(f'{PORT_ROOT}/out/rise_root_yaw.json'))
    root_yaw = {mid(int(b), int(m)): v[0] for b, ms in ry.items() for m, v in ms.items() if mid(int(b), int(m)) in EXISTS}
    mirrored = {mid(int(b), int(m)): True for b, ms in ry.items() for m, v in ms.items() if v[1] and mid(int(b), int(m)) in EXISTS}
    f.write('-- root yaw change of each turning motion (deg, + = left; mirrored entries already negated)\n')
    f.write(f'M.root_yaw = {lua(root_yaw)}\n')
    f.write(f'M.mirrored = {lua(mirrored)}\n')
    f.write('-- hellfire tracks (frame per motion): clad parts applied, gas level raised, gas detonated, burst ended\n')
    hf = {'apply': {}, 'raise': {}, 'detonate': {}, 'burst_end': {}}
    HT = {'Em089_ApplyOnibiPartsActivationTrack': 'apply', 'Em089_RaiseGasBuildingLevelTrack': 'raise',
          'Em089_DetonateGasTrack': 'detonate', 'Em089_BurstEndProcessTrack': 'burst_end'}
    for bank, ms in TIMING.items():
        if not re.match(r'^em1089_00_\d+$', bank): continue
        b = int(bank.split('_')[-1])
        for m, d in ms.items():
            for t in d['tracks']:
                k = HT.get(t['type'].split('.')[-1])
                if k and mid(b, int(m)) in EXISTS: hf[k][mid(b, int(m))] = t['start']
    f.write(f'M.hellfire = {lua(hf)}\n')
    f.write('return M\n')

used_mots = set()
need = collections.Counter()
for k, st in think.items():
    for s in st.values():
        for a in s.get('a', []):
            if a[0] == 'Act': need[(a[1], a[2])] += 1
noprog = [x for x in need if x[1] not in index.get(x[0], {})]
empty = [x for x in need if x[1] in index.get(x[0], {}) and not any('p' in s for s in progs[index[x[0]][x[1]] - 1]['st'])]
print(f'think tables: {len(think)}, programs: {len(progs)}, timers: {len(timers)}, ranges: {ranges}')
print('actions used by MR AI:', len(need), ' without program:', noprog, ' programs with no playable motion:', empty)
print('missing motions:', len(missing_mot), sorted(missing_mot)[:40])
print('warnings:', dict(warn))
