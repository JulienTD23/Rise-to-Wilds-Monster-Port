"""Ajarakan's shell effect tables -> out/ajarakan_effects.json (for build_shells.py's EffectParams).

  python gen_ajarakan_effects.py [SHELL_DIR] [OUT_JSON]        (Python 3.15 + REasy)

Magnamalo's hellfire shells borrow Ajarakan's (em0159) fire effects: each EffectParam copies one Ajarakan shell's
12 effect-type IDs (app.EnemyDef... EFFECT_TYPE_ID: _CategoryID_Fixed, _ElementID_Fixed) and its effect tag
(ace.cStrHash _Hash), and points at our purple copy of Ajarakan's shell OEM. This reads every
em0159_00_*effectparam.user.3 into {"em0159_00_<shell>": {"ids": [[cat, el] x12], "tag": [hash, ...]}}.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, glob, os, json
sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U

REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
src = sys.argv[1] if len(sys.argv) > 1 else f'{PORT_ROOT}/input/wilds/natives/stm/gamedesign/enemy/em0159/00/shell'
dst = sys.argv[2] if len(sys.argv) > 2 else f'{PORT_ROOT}/out/ajarakan_effects.json'
out = {}
for p in sorted(glob.glob(f'{src}/em0159_00_*effectparam.user.3')):
    z = U.load(p, REG); P = z.parsed_elements
    n = range(1, len(z.instance_infos))
    ids = [[P[i]['_CategoryID_Fixed'].value, P[i]['_ElementID_Fixed'].value] for i in n if U.tname(z, i).endswith('EFFECT_TYPE_ID')]
    tags = [P[i]['_Hash'].value for i in n if U.tname(z, i) == 'ace.cStrHash']
    out[os.path.basename(p).replace('effectparam.user.3', '')] = {'ids': ids, 'tag': tags}
json.dump(out, open(dst, 'w'), indent=1)
print(len(out), 'Ajarakan effect params ->', dst)
