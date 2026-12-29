"""Rise distance-homing windows (EnemyDynamicHomingDistPosAddTrack, unfiltered) with the clip's own root travel
inside each window. Writes out/rise_homing.json {motion_key: [[start, end, min, max, ofs_x, ofs_z, clip_dx, clip_dz], ...]}
(motion_key = bank << 12 | motion id; clip_dx/dz = root translation between start and end, clip space, +z forward)."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, glob, json, re; sys.path.insert(0, f'{SCRIPT_DIR}')
import reasy_env
from reasy_env import read_file
from file_handlers.motion.rules import encoding
from file_handlers.motion.keys import decode_keys
T = json.load(open(f'{PORT_ROOT}/out/MagnamaloPort/rise_timing.json'))
def at(frames, vals, f):
    if f <= frames[0]: return vals[0]
    for i in range(1, len(frames)):
        if f <= frames[i]:
            a, b = frames[i - 1], frames[i]; u = (f - a) / (b - a) if b > a else 0
            return [vals[i - 1][k] + (vals[i][k] - vals[i - 1][k]) * u for k in range(3)]
    return vals[-1]
roots = {}
for p in sorted(glob.glob(f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/00/mot/em089_00_*.motlist.528')):
    bs = p.split('_')[-1].split('.')[0]
    if not bs.isdigit(): continue
    b = int(bs)
    for e in read_file(open(p, 'rb').read()).entries:
        m = e.item
        if m is None or type(m).__name__ != 'Motion' or not m.channels: continue
        t = m.channels[0].translation
        if t is None or t.shares is not None: continue
        v = decode_keys(t, encoding('mot458', t.kind, t.encoding))
        fr = list(t.frames) if t.frames is not None else list(range(len(v)))
        if len(v) >= 2 and len(fr) == len(v):
            roots[(b, e.motion_id)] = (fr, [[float(x) for x in k[:3]] for k in v], bool(e.flags & 1))
out = {}
for bank, ms in T.items():
    mm = re.match(r'^em1089_00_(\d+)$', bank)
    if not mm: continue
    b = int(mm.group(1))
    for m, d in ms.items():
        for t in d['tracks']:
            if t['type'] != 'snow.enemy.EnemyDynamicHomingDistPosAddTrack' or t['filters'] != [0, 0, 0]: continue
            pr = t['params']
            cx = cz = 0.0
            r = roots.get((b, int(m)))
            if r:
                a0 = at(r[0], r[1], t['start']); a1 = at(r[0], r[1], t['end'])
                cx, cz = a1[0] - a0[0], a1[2] - a0[2]
                if r[2]: cx = -cx
            out.setdefault((b << 12) | int(m), []).append([round(t['start'], 1), round(t['end'], 1), float(pr.get('_minDist', 0)),
                float(pr.get('_maxDist', 0)), float(pr.get('_TargetPosOfsX', 0)), float(pr.get('_TargetPosOfsZ', 0)), round(cx, 3), round(cz, 3)])
json.dump({str(k): v for k, v in out.items()}, open(f'{PORT_ROOT}/out/rise_homing.json', 'w'))
print(len(out), 'motions with homing windows;', sum(len(v) for v in out.values()), 'windows')
for k in [(2 << 12) | 214, (2 << 12) | 222, (2 << 12) | 306, (2 << 12) | 246]:
    print(k >> 12, k & 0xfff, out.get(k))
