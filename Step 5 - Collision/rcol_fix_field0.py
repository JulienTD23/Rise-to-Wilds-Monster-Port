"""Restore Rise's request-set lookup IDs (field0) where they differ from the set index: Rise em089_00 sets 65-67
are looked up by motion tracks as 150, 151 and 161. Usage: rcol_fix_field0.py WILDS_RCOL RISE_RCOL"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W
path, rise = sys.argv[1], sys.argv[2]
raw = open(path, 'rb').read()
r = W.load(path, f'{PORT_ROOT}/ref/rszmhwilds_v38.json')
assert r.write(38) == raw, 'round trip changed bytes; refusing to edit'
R = W.load(rise, f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
want = {x.info.id: x.info.field0 for x in R.request_sets}
n = 0
for x in r.request_sets:
    f = want.get(x.info.id)
    if f is not None and f != x.info.field0:
        print(f'set {x.info.id} {x.info.name}: field0 {x.info.field0} -> {f}')
        x.info.field0 = f; n += 1
r.header.max_request_set_id = max(x.info.field0 for x in r.request_sets)
out = r.write(38)
open(path, 'wb').write(out)
back = W.load(path, f'{PORT_ROOT}/ref/rszmhwilds_v38.json')
print(n, 'sets fixed; max id', back.header.max_request_set_id, '; size', len(raw), '->', len(out),
      '; lookup ids', sorted(x.info.field0 for x in back.request_sets)[-5:])
