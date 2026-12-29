"""Convert Rise motlists (528/495, clip 43) to Wilds motlists (992/932, clip 85).

* Bone animation is kept as-is (encodings shared by both games; quaternion code 96 byte-swapped).
* Rise gameplay tracks (snow.enemy.*) that have a native Wilds equivalent are rebuilt as
  app.motion_track.* nodes, cloned from Doshaguma's own motlists so field layouts match the game.
* Everything else (hellfire, shells, grapple, sound, vfx, variant-only tracks) is exported to a
  JSON timing table for the Lua runtime.

Usage: rise2wilds_mot.py --templates <dir of Wilds motlists> --jmap <Wilds jmap path> --out <dir> <rise motlists...>
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, json, copy, argparse, collections
sys.path.insert(0, f'{SCRIPT_DIR}')
import reasy_env  # noqa: F401  (puts REasy on sys.path)
import numpy as np
from reasy_env import read_file, write_file
from file_handlers.motion.rules import encoding
from file_handlers.motion.keys import decode_keys
from file_handlers.motion.model import SequenceTrack
from file_handlers.clip.model import walk_nodes, TrackInterval
from file_handlers.clip.validation import validate

RISE, WILDS = 'mot458', 'mot932'
CLIP_VER = 85

# ---------------------------------------------------------------- bones
def fix_track(t):
    if t is None or t.shares is not None:
        return
    if t.kind == 'quaternion' and t.encoding == 96:
        t.data = np.frombuffer(t.data, np.uint8).reshape(-1, 6)[:, ::-1].tobytes()
    encoding(WILDS, t.kind, t.encoding)

def max_key_diff(src_ml, dst_ml):
    worst = 0.0
    for ea, eb in zip(src_ml.entries, dst_ml.entries):
        for ca, cb in zip(ea.item.channels, eb.item.channels):
            for f in ('translation', 'rotation', 'scale'):
                ta, tb = getattr(ca, f), getattr(cb, f)
                if ta is None or ta.shares is not None:
                    continue
                va = decode_keys(ta, encoding(RISE, ta.kind, ta.encoding))
                vb = decode_keys(tb, encoding(WILDS, tb.kind, tb.encoding))
                if va.size:
                    d = float(np.max(np.abs(va - vb)))
                    if ta.kind == 'quaternion':
                        d = min(d, float(np.max(np.abs(va + vb))))
                    worst = max(worst, d)
    return worst

# ---------------------------------------------------------------- Rise track reading
def prop_value(p):
    """First key value of a property; structs become dicts."""
    if p.children:
        return {c.name: prop_value(c) for c in p.children}
    return p.keys[0].value if p.keys else None

def node_span(n):
    bs, es = [], []
    def walk(ps):
        for p in ps:
            if p.keys:
                bs.append(p.begin_frame); es.append(p.end_frame)
            walk(p.children)
    walk(n.properties)
    return (min(bs), max(es)) if bs else (0.0, 0.0)

def rise_tracks(entry, motion, include_motion=True):
    """Yield (category, node, seqtrack) for every gameplay node of a Rise motion."""
    for s in list(entry.overrides) + (list(motion.sequences) if include_motion else []):
        root = s.clip.roots[0] if s.clip.roots else None
        kids = root.children if root is not None and root.name == 'Root' else list(walk_nodes(s.clip.roots))
        for i, n in enumerate(kids):
            st = s.tracks[i] if i < len(s.tracks) else SequenceTrack()
            yield s.category, n, st

def jsonable(v):
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if isinstance(v, float):
        return round(v, 6)
    return v

# ---------------------------------------------------------------- Wilds templates
class Templates:
    def __init__(self, paths):
        self.node = {}
        self.seq = {}
        for p in paths:
            ml = read_file(open(p, 'rb').read())
            for e in ml.entries:
                m = e.item
                if type(m).__name__ != 'Motion':
                    continue
                for s in list(e.overrides) + list(m.sequences):
                    if s.category not in self.seq:
                        self.seq[s.category] = s
                    for iv in (s.clip.intervals or [[]])[0]:
                        name = iv.track.name
                        if name not in self.node and iv.ranges:
                            ts, w = iv.ranges[0]
                            self.node[name] = (iv.track, float(ts), float(ts + w - 1), float(s.clip.total_frame))

    def empty_sequence(self, category, total):
        s = copy.deepcopy(self.seq[category])
        s.category = category
        cl = s.clip
        cl.total_frame = float(total)
        root = cl.roots[0]
        root.children = []
        s.tracks = []
        cl.intervals = [[], []]
        cl.version = CLIP_VER
        return s

    def build(self, name, s, e, total, values):
        """Clone template node `name`, retimed to [s, e], with property values overridden."""
        tnode, ts, te, ttotal = self.node[name]
        node = copy.deepcopy(tnode)
        s, e, total = float(s), float(e), float(total)
        width_t, width = int(te - ts + 1), int(e - s + 1)

        def fmap(f):
            if f == ts: return s
            if f == te: return e
            if f == te + 1: return e + 1
            if f == ttotal: return total
            if f < ts: return 0.0
            return s + (f - ts) * (e - s) / max(te - ts, 1)

        def retime(p, path):
            p.begin_frame = fmap(p.begin_frame) if p.begin_frame else 0.0
            p.end_frame = fmap(p.end_frame)
            keys = []
            for k in p.keys:
                if k.frame < ts and s == 0:
                    continue                      # no "off before" key when the range starts at 0
                k.frame = fmap(k.frame)
                if k.width == width_t:
                    k.width = width
                if path in values:
                    k.value = values[path]
                keys.append(k)
            p.keys = keys
            for c in p.children:
                retime(c, f'{path}.{c.name}')

        for p in node.properties:
            retime(p, p.name)
        return node, [(s, width)]

    def add(self, seq, node, ranges):
        seq.clip.roots[0].children.append(node)
        seq.tracks.append(SequenceTrack())
        seq.clip.intervals[0].append(TrackInterval(node, ranges))

# ---------------------------------------------------------------- Rise -> Wilds mappings
def group(v):
    return 'GROUP_%02d' % int(v[5:]) if isinstance(v, str) and v.startswith('Group') else 'NONE'

def vec(d, keys=('x', 'y', 'z')):
    return [d.get(k, 0.0) for k in keys] if isinstance(d, dict) else [0.0, 0.0, 0.0]

MAP = {
    'snow.enemy.EnemyHitAttackTrack': (0, 'app.motion_track.AttackCollision_Em', lambda v: {
        '_RequestSetID': int(v['_hitDataId']), '_HitIDGroup': group(v['_HitIdGroup']),
        '_IsHoldGroup': bool(v['_HidIdContinue'])}),
    'snow.enemy.EnemyTurnTargetRangeTrack': (0, 'app.motion_track.EmMotionTrack.RotAdjustTargetRange', lambda v: {
        '_MaxAngle': float(v['_turnAng']), '_AdvancedSettings._AngleOffset': float(v['_ofsAng'])}),
    'snow.enemy.EnemyTurnTargetTrack': (0, 'app.motion_track.EmMotionTrack.RotAdjustTargetRange', lambda v: {
        '_MaxAngle': float(v['_turnAng']), '_AdvancedSettings._AngleOffset': float(v['_ofsAng'])}),
    'snow.enemy.EnemyRefreshTargetPosTrack': (0, 'app.motion_track.EmMotionTrack.TargetPosRefresh', lambda v: {}),
    'snow.enemy.EnemyMotSpeedChgTrack': (0, 'app.motion_track.EmMotionTrack.MotSpeedScale', lambda v: {
        '_Scale': float(v['_speed'])}),
    'snow.enemy.EnemyDynamicHomingDistPosAddTrack': (0, 'app.motion_track.EmMotionTrack.PosAdjustTargetDynamic', lambda v: {
        '_MoveMode': v['_PosAddType'] if v['_PosAddType'] in ('XZ', 'XYZ', 'Y') else 'XZ',
        '_MinDist': float(v['_minDist']), '_MaxDist': float(v['_maxDist']),
        '_AdvancedSettings._TargetOffset.x': float(v['_TargetPosOfsX']),
        '_AdvancedSettings._TargetOffset.y': float(v['_TargetPosOfsY']),
        '_AdvancedSettings._TargetOffset.z': float(v['_TargetPosOfsZ'])}),
    'snow.enemy.EnemyDisableLookAtIKTrack': (7, 'app.motion_track.EmMotionTrack.DisableLookAt', lambda v: {}),
    'snow.enemy.EnemyEyeCloseTrack': (7, 'app.motion_track.EmMotionTrack.EyeClose', lambda v: {}),
    'snow.enemy.EnemyDisableFourLegFootIKTrack': (7, 'ace.motion_track.IkLegSpineFootSkipTrack', lambda v: {
        'FootSkipLHind': bool(v.get('BackLeftFootDisable')), 'FootSkipRHind': bool(v.get('BackRightFootDisable')),
        'FootSkipLFore': bool(v.get('FrontLeftFootDisable')), 'FootSkipRFore': bool(v.get('FrontRightFootDisable'))}),
}

def mot_trans_scale(v):
    sc = v.get('_scale')
    x, y, z = vec(sc) if isinstance(sc, dict) else (sc, sc, sc)
    return {'_Scale.x': float(x), '_Scale.y': float(y), '_Scale.z': float(z)}
MAP['snow.enemy.EnemyMotTransScaleTrack'] = (0, 'app.motion_track.EmMotionTrack.MotTransScale', mot_trans_scale)

# ---------------------------------------------------------------- per list
def convert_list(path, tpl, jmap, stats):
    raw = open(path, 'rb').read()
    src = read_file(raw)
    ml = read_file(raw)
    ml.version = 992
    timing = {}
    done = set()
    for e in ml.entries:
        m = e.item
        if type(m).__name__ != 'Motion':
            continue
        first = id(m) not in done
        done.add(id(m))
        total = m.end_frame
        native = {0: tpl.empty_sequence(0, total), 7: tpl.empty_sequence(7, total)}
        lua = []
        for cat, n, st in rise_tracks(e, m, first):
            if n.name == 'Root':
                continue
            s, end = node_span(n)
            vals = {p.name: prop_value(p) for p in n.properties}
            variant = tuple(st.filters) != (0, 0, 0)
            rec = {'type': n.name, 'cat': cat, 'start': s, 'end': end,
                   'filters': list(st.filters), 'invalid': list(st.invalid), 'params': jsonable(vals)}
            mapped = MAP.get(n.name)
            if mapped and not variant and mapped[1] in tpl.node:
                wcat, wname, fn = mapped
                try:
                    node, ranges = tpl.build(wname, s, end, total, fn(vals))
                    tpl.add(native[wcat], node, ranges)
                    stats['native'][wname] += 1
                    rec['native'] = wname
                except (KeyError, TypeError, ValueError) as ex:
                    rec['native_error'] = str(ex)
            if 'native' not in rec and not n.name.startswith(('snow.wwise.', 'via.effect.', 'via.motion.')):
                stats['lua'][n.name] += 1
            lua.append(rec)
        e.overrides = [native[0]] if native[0].clip.roots[0].children else []
        e.tag_hash = 0
        e.source_key = 0xFFFFFFFF
        timing[e.motion_id] = {'name': m.name, 'end': total, 'tracks': lua}
        if not first:
            continue
        # keep Rise's sync points (via.* type exists in Wilds), drop sound/vfx/Rise-only categories
        keep = []
        for sq in m.sequences:
            if sq.category == 3:
                sq.clip.version = CLIP_VER
                keep.append(sq)
        m.sequences = keep + [native[7]] if native[7].clip.roots[0].children else keep
        m.version = 932
        m.append = None
        m.jmap_path = jmap or None
        for c in m.channels:
            for t in (c.translation, c.rotation, c.scale):
                fix_track(t)
        for p in m.properties:
            fix_track(p.track)
    return src, ml, timing

def check(ml):
    problems = []
    for e in ml.entries:
        for s in list(e.overrides) + list(e.item.sequences):
            for issue in validate(s.clip):
                if issue.error:
                    problems.append(f'{e.item.name} cat{s.category}: {issue.message}')
    return problems

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--templates', required=True)
    ap.add_argument('--jmap', default='')
    ap.add_argument('--out', required=True)
    ap.add_argument('--rename', nargs=2, metavar=('OLD', 'NEW'), help='rename prefix in list/motion names')
    ap.add_argument('lists', nargs='+')
    a = ap.parse_args()
    tpaths = [os.path.join(r, f) for r, _, fs in os.walk(a.templates) for f in fs
              if f.endswith('.motlist.992') and 'tree' not in f]
    tpl = Templates(tpaths)
    os.makedirs(a.out, exist_ok=True)
    stats = {'native': collections.Counter(), 'lua': collections.Counter()}
    alltiming = {}
    for p in a.lists:
        src, ml, timing = convert_list(p, tpl, a.jmap, stats)
        base = os.path.basename(p).split('.')[0]
        if a.rename:
            base = base.replace(a.rename[0], a.rename[1])
            ml.name = ml.name.replace(a.rename[0], a.rename[1])
            for m in {id(e.item): e.item for e in ml.entries}.values():
                m.name = m.name.replace(a.rename[0], a.rename[1])
        out = write_file(ml)
        dst = os.path.join(a.out, base + '.motlist.992')
        open(dst, 'wb').write(out)
        back = read_file(out)                                    # must re-read with REasy's strict reader
        probs = check(back)
        diff = max_key_diff(src, back)
        print(f'{base}: {len(back.entries)} motions, {len(out)} bytes, bone max diff {diff:.1e}, '
              f'clip issues {len(probs)}')
        for x in probs[:5]:
            print('   ', x)
        alltiming[base] = timing
    json.dump(alltiming, open(os.path.join(a.out, 'rise_timing.json'), 'w'), indent=1)
    print('native tracks:', dict(stats['native']))
    print('left for Lua :', dict(stats['lua'].most_common()))

if __name__ == '__main__':
    main()
