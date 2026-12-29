"""Root-bone translation of every Rise Magnamalo motion: horizontal distance covered, peak height, key count.
Writes out/rise_root_trans.json {bank: {motion_id: [xz_dist, peak_y, end_y, frames]}}."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, glob, math, json; sys.path.insert(0, f'{SCRIPT_DIR}')
import reasy_env
from reasy_env import read_file
from file_handlers.motion.rules import encoding
from file_handlers.motion.keys import decode_keys
out = {}
for p in sorted(glob.glob(f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/00/mot/em089_00_*.motlist.528')):
    b = p.split('_')[-1].split('.')[0]
    if not b.isdigit(): continue
    ml = read_file(open(p, 'rb').read())
    for e in ml.entries:
        m = e.item
        if m is None or type(m).__name__ != 'Motion' or not m.channels: continue
        t = m.channels[0].translation
        if t is None or t.shares is not None: continue
        v = decode_keys(t, encoding('mot458', t.kind, t.encoding))
        if len(v) < 2: continue
        x0, y0, z0 = v[0][:3]
        xz = math.hypot(v[-1][0] - x0, v[-1][2] - z0)
        peak = max(k[1] for k in v) - y0
        out.setdefault(int(b), {})[e.motion_id] = [round(float(xz), 3), round(float(peak), 3), round(float(v[-1][1] - y0), 3), len(v)]
json.dump(out, open(f'{PORT_ROOT}/out/rise_root_trans.json', 'w'))
print({b: len(v) for b, v in out.items()})
