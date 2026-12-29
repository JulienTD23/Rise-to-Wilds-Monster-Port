"""Give every shape in an rcol a unique per-shape ID (the int REasy calls ShapeInfo.status, v25+).
kassent's Wilds rcols number every shape uniquely (attack 70-400, body 0-98, shell 11-71); ours were all 0.
Usage: rcol_shape_ids.py RCOL [START]"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W
REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
path = sys.argv[1]; nxt = int(sys.argv[2]) if len(sys.argv) > 2 else 1
raw = open(path, 'rb').read()
r = W.load(path, REG)
assert r.write(38) == raw, 'round trip changed bytes; refusing to edit'
n = 0
for g in r.groups:
    for s in g.shapes:
        s.info.status = nxt; nxt += 1; n += 1
out = r.write(38)
assert len(out) == len(raw)
open(path, 'wb').write(out)
back = W.load(path, REG)
ids = [s.info.status for g in back.groups for s in g.shapes]
assert len(set(ids)) == n and 0 not in ids
diff = sum(1 for a, b in zip(raw, out) if a != b)
print(f'{path.split("/")[-1]}: {n} shapes numbered {ids[0]}..{ids[-1]}, {diff} bytes changed, size unchanged')
