"""Lengthen the spear-tail tip capsule (Tail_05 -> Tail_05, along -Z = toward the tip) in chosen attack groups.
Usage: rcol_tailtip.py RCOL SET_ID[,SET_ID...] NEW_START_Z RADIUS_SCALE"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W
REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
path, ids, z, rs_ = sys.argv[1], {int(x) for x in sys.argv[2].split(',')}, float(sys.argv[3]), float(sys.argv[4])
raw = open(path, 'rb').read()
r = W.load(path, REG)
assert r.write(38) == raw, 'round trip changed bytes; refusing to edit'
groups = {x.info.group_index for x in r.request_sets if x.info.id in ids}
n = 0
for gi in groups:
    for s in r.groups[gi].shapes:
        if s.info.primary_joint_name_str == 'Tail_05' and s.info.secondary_joint_name_str == 'Tail_05':
            sh = s.shape
            print('group', r.groups[gi].info.name, 'start', sh.start, '->', z, 'radius', sh.radius, '->', sh.radius * rs_)
            sh.start = [sh.start[0], sh.start[1], z]
            sh.radius *= rs_
            if hasattr(sh, 'padding'): sh.padding = [v * rs_ for v in sh.padding]
            n += 1
out = r.write(38)
open(path, 'wb').write(out)
W.load(path, REG)
print(f'edited {n} tip capsules; {len(raw)} -> {len(out)} bytes')
