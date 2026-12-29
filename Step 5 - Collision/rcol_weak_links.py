"""0.12.39: link the blade hurtboxes (arm blades 9/10, tail blade 8) to their weak points (category 1), as
Doshaguma links Vitals_Tongue, so blade hits use the Armblade/Tailblade hitzones instead of the limb's.
Usage: rcol_weak_links.py BODY_RCOL PARAM_PARTS"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W, rsz_user as U, uuid
path, parts = sys.argv[1], sys.argv[2]
REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
z = U.load(parts, REG)
weak = {}
for i, f in z.parsed_elements.items():
    if U.tname(z, i) == 'app.user_data.EmParamParts.cWeakPoint':
        weak[bytes(f['_LinkPartsGuid'].raw_bytes)] = bytes(f['_InstanceGuid'].raw_bytes)
raw = open(path, 'rb').read()
r = W.load(path, REG)
assert r.write(38) == raw
E = r.rsz.parsed_elements
seen, done = set(), []
for x in r.request_sets:
    if x.info.key_name not in ('L_Arm_Enchant', 'R_Arm_Enchant', 'Vitals_Tongue'): continue
    pi = E[r.rsz.object_table[x.info.request_set_userdata_index]]['_Parts'].value; p = E[pi]
    assert pi not in seen, 'shared parts object'; seen.add(pi)
    cur = bytes(p['_PartsDataGuid'].raw_bytes)
    w = weak[cur] if cur in weak else (cur if cur in weak.values() else None)
    assert w, (x.info.key_name, cur.hex())
    p['_PartsDataGuid'].raw_bytes = w
    p['_PartsDataGuid'].guid_str = str(uuid.UUID(bytes_le=w))
    p['_Category'].value = 1
    done.append(f'{x.info.field0} {x.info.key_name} -> weak {w.hex()}')
out = r.write(38); open(path, 'wb').write(out)
W.load(path, REG)
print('\n'.join(done), f'\nsize {len(raw)} -> {len(out)}')
