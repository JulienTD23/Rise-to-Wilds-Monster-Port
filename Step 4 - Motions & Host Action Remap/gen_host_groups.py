"""The host's own motion groups, named, for gen_redirect_lua.py.

  python gen_host_groups.py HOST_MEB OUT_JSON      (Python 3.15 + REasy; needs motgrp_consts.json)

Reads the host's motion extend bank (em0152_00_meb.user) and lists every group with its name (from
motgrp_consts.json, gen_motgrp_consts.py) and the host motions on its left / right side:
[{"bank": 0, "name": "DashLoop", "L": [[0, 35]], "R": []}, ...]. A group with no name in the enum is listed as
None. gen_redirect_lua.py maps each host motion to what its group now plays on the ported monster.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json
sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U
from build_motion_ext import group_names, REG

src, dst = sys.argv[1], sys.argv[2]
names = group_names()
z = U.load(src, REG)
P = z.parsed_elements
out = []
for ref in P[z.object_table[0]]['_GroupTable'].values:
    gb = P[ref.value]['GroupBankId'].value
    for sref in P[ref.value]['GroupSet'].values:
        s = P[sref.value]
        g = P[s['Group'].value]
        side = lambda lst: [[v.value >> 12, v.value & 0xfff] for v in lst.values]
        out.append({'bank': gb, 'name': names.get((gb, s['GroupId'].value)), 'L': side(g['LList']), 'R': side(g['RList'])})
json.dump(out, open(dst, 'w'), indent=0)
print(len(out), 'groups,', sum(1 for g in out if g['name']), 'named')
