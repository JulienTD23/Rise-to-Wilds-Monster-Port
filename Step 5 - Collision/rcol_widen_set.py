"""0.12.32: give one attack request set its own copy of its shape group, every shape's radius grown by GROW m
(width +2*GROW). Usage: rcol_widen_set.py WILDS_RCOL LOOKUP_ID GROW
Used on the dashing tail stab (set 35, RapidTailThrust_Phase2), which shares group 3 with the pounce (set 5)."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, copy, uuid
sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W
path, fid, grow = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
r = W.load(path, REG)
x = [x for x in r.request_sets if x.info.field0 == fid][0]
src = r.groups[x.info.group_index]
users = [y.info.field0 for y in r.request_sets if y.info.group_index == x.info.group_index]
g = copy.deepcopy(src)
g.info.guid = uuid.uuid5(uuid.UUID(bytes=bytes(g.info.guid)), f'widen/{fid}').bytes   # deterministic (shipped 0.12.32/36 copies used uuid4)
for sh in g.shapes:
    sh.info.guid = uuid.uuid5(uuid.UUID(bytes=bytes(sh.info.guid)), f'widen/{fid}').bytes
    sh.shape.radius = float(sh.shape.radius) + grow
    if hasattr(sh.shape, 'padding'): sh.shape.padding = [float(sh.shape.radius)] * 3
r.groups.append(g)
gi = len(r.groups) - 1
x.info.group_index = gi
if hasattr(x, 'group'): x.group = g
r.header.num_groups = len(r.groups)
if hasattr(r.header, 'ukn_count') and r.header.ukn_count == len(r.groups) - 1: r.header.ukn_count = len(r.groups)
out = r.write(38)
open(path, 'wb').write(out)
b = W.load(path, REG)
y = [y for y in b.request_sets if y.info.field0 == fid][0]
radii = [round(s.shape.radius, 2) for s in b.groups[y.info.group_index].shapes]
others = [z.info.field0 for z in b.request_sets if z.info.group_index == x.info.group_index - 0 and z.info.field0 != fid]
print(f'set {fid} ({x.info.name}): own group {gi} (was shared with {users}), {len(radii)} shapes, radii {sorted(set(radii))}; '
      f'pounce group untouched: {sorted(set(round(s.shape.radius,2) for s in b.groups[[z for z in b.request_sets if z.info.field0 == 5][0].info.group_index].shapes))}')
