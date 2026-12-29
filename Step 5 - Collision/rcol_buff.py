"""Scale the hit shapes of chosen attack request sets in a Wilds rcol (radius, plus capsule length).
Usage: rcol_buff.py RCOL SET_ID[,SET_ID...] RADIUS_SCALE [LENGTH_SCALE]"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, copy; sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W
REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
path, ids, rs_ = sys.argv[1], {int(x) for x in sys.argv[2].split(',')}, float(sys.argv[3])
ls_ = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
raw = open(path, 'rb').read()
r = W.load(path, REG)
assert r.write(38) == raw, 'round trip changed bytes; refusing to edit'
groups = {x.info.group_index for x in r.request_sets if x.info.id in ids}
users = sorted({x.info.id for x in r.request_sets if x.info.group_index in groups})
n = 0
for gi in groups:
    for s in r.groups[gi].shapes:
        sh = s.shape
        if hasattr(sh, 'radius'):
            sh.radius *= rs_
            if hasattr(sh, 'padding'): sh.padding = [v * rs_ for v in sh.padding]
            if hasattr(sh, 'start') and ls_ != 1.0:
                mid = [(a + b) / 2 for a, b in zip(sh.start, sh.end)]
                sh.start = [m + (a - m) * ls_ for a, m in zip(sh.start, mid)]
                sh.end = [m + (b - m) * ls_ for b, m in zip(sh.end, mid)]
            n += 1
out = r.write(38)
open(path, 'wb').write(out)
back = W.load(path, REG)
print(f'scaled {n} shapes in groups {sorted(groups)} (used by request sets {users}); {len(raw)} -> {len(out)} bytes; re-read ok, {len(back.request_sets)} sets')
