"""Root-bone yaw change (degrees) of every Rise Magnamalo motion; mirrored entries get the opposite sign.
Writes out/rise_root_yaw.json {bank: {motion_id: [yaw_deg, mirrored]}} for motions turning >= 20 degrees."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, glob, math, json; sys.path.insert(0, f'{SCRIPT_DIR}')
import reasy_env
from reasy_env import read_file
from file_handlers.motion.rules import encoding
from file_handlers.motion.keys import decode_keys
def yaw(q):
    x, y, z, w = q[:4]; return math.degrees(math.atan2(2 * (w * y + x * z), 1 - 2 * (x * x + y * y)))
out = {}
for p in sorted(glob.glob(f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/00/mot/em089_00_*.motlist.528')):
    b = p.split('_')[-1].split('.')[0]
    if not b.isdigit(): continue
    ml = read_file(open(p, 'rb').read())
    for e in ml.entries:
        m = e.item
        if m is None or type(m).__name__ != 'Motion' or not m.channels: continue
        t = m.channels[0].rotation
        if t is None or t.shares is not None: continue
        v = decode_keys(t, encoding('mot458', t.kind, t.encoding))
        if len(v) < 2: continue
        # unwrap the yaw curve so 180-degree turns keep their sign
        tot, prev = 0.0, yaw(v[0])
        for q in v[1:]:
            y = yaw(q); d = (y - prev + 180) % 360 - 180; tot += d; prev = y
        mir = bool(e.flags & 1)
        if abs(tot) >= 20: out.setdefault(int(b), {})[e.motion_id] = [round(-tot if mir else tot, 1), mir]
json.dump(out, open(f'{PORT_ROOT}/out/rise_root_yaw.json', 'w'))
print({b: len(v) for b, v in out.items()})
print('mirrored turning motions:', sum(1 for v in out.values() for x in v.values() if x[1]))
