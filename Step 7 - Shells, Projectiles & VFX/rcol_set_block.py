"""Set an app.col_user_data.AttackParamEm field on chosen attack sets (by lookup ID), in place.
0.12.25: _IsBlockEnable (power clash). 0.12.27: any field.
Usage: rcol_set_block.py WILDS_RCOL ID[,ID...] [off]            (sets _IsBlockEnable)
       rcol_set_block.py WILDS_RCOL ID[,ID...] FIELD VALUE       (true/false, int or float)"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W, rcol_inspect as I
path, ids = sys.argv[1], {int(x) for x in sys.argv[2].split(',')}
FIELD = '_IsBlockEnable'
if len(sys.argv) > 4:
    FIELD, raw_v = sys.argv[3], sys.argv[4]
    value = {'true': True, 'false': False}.get(raw_v.lower())
    if value is None: value = float(raw_v) if '.' in raw_v else int(raw_v)
else:
    value = not (len(sys.argv) > 3 and sys.argv[3] == 'off')
REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
raw = open(path, 'rb').read()
r = W.load(path, REG)
assert r.write(38) == raw, 'round trip changed bytes; refusing to edit'
done = []
def find_field(idx, name, depth=0):
    f = r.rsz.parsed_elements.get(idx, {})
    if name in f: return f[name]
    if depth > 2: return None
    for v in f.values():
        x = I.val(v)
        if isinstance(x, tuple) and x[0] == 'obj' and x[1] > 0:
            got = find_field(x[1], name, depth + 1)
            if got is not None: return got
    return None
for x in r.request_sets:
    if x.info.field0 not in ids: continue
    fld = find_field(r.rsz.object_table[x.info.request_set_userdata_index], FIELD)
    assert fld is not None, x.info.name
    fld.value = value
    done.append(f'{x.info.field0} {x.info.name}')
out = r.write(38)
open(path, 'wb').write(out)
back = W.load(path, REG)
for x in back.request_sets:
    if x.info.field0 in ids:
        b = I.inst(back, back.rsz.object_table[x.info.request_set_userdata_index], maxd=2)
        assert b[FIELD] == value, (x.info.name, b[FIELD])
print(f'{FIELD}={value} on {len(done)} sets: ' + '; '.join(done), f'; size {len(raw)} -> {len(out)}')
