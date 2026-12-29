"""0.12.47: set a body request set's hit priority (_PriorityFixed._Value) in place.
Usage: rcol_body_priority.py BODY_RCOL SET_ID VALUE"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W
path, sid, val = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
raw = open(path, 'rb').read()
r = W.load(path, REG); assert r.write(38) == raw
E = r.rsz.parsed_elements
users = {}
for x in r.request_sets:
    ud = E[r.rsz.object_table[x.info.request_set_userdata_index]]
    if '_PriorityFixed' in ud: users.setdefault(ud['_PriorityFixed'].value, []).append(x.info.field0)
for x in r.request_sets:
    if x.info.field0 != sid: continue
    ud = E[r.rsz.object_table[x.info.request_set_userdata_index]]
    pi = ud['_PriorityFixed'].value
    assert users[pi] == [sid], ('priority object shared with', users[pi])
    old = E[pi]['_Value'].value; E[pi]['_Value'].value = val
    print(f'set {sid} {x.info.key_name}: priority {old} -> {val}')
out = r.write(38); open(path, 'wb').write(out); W.load(path, REG)
