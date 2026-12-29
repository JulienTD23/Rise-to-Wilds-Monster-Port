"""Compact print of Rise EnemyThinkData files from out/rise_em089_ai.json."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import json, sys
D = json.load(open(f'{PORT_ROOT}/out/rise_em089_ai.json'))
SKIP = {'$t', 'v0_Enabled', 'v1_ID', 'v1_GUID', 'v0_ID', '_TreeNodeID'}
def short(o):
    if isinstance(o, dict):
        t = o.get('$t', '').split('.')[-1]
        if t == 'EnemyHashParam': return f"#{o['_hash']}"
        if '$ref' in o: return '@' + o['$ref'].split('/')[-1]
        kv = ', '.join(f"{k}={short(v)}" for k, v in o.items() if k not in SKIP and v not in (None, [], 0, False, '') )
        return f"{t}({kv})"
    if isinstance(o, list): return '[' + ', '.join(short(x) for x in o) + ']'
    return repr(o)
def show(key):
    for root in D[key]:
        if not root: continue
        for st in root.get('_StateList', []):
            print(f"  S{st['_ID']}: " + '; '.join(short(a) for a in st['_ActionList']))
            for c in st['_ConditionList']:
                flags = ('E' if c.get('_IsActionEnd') else '') + ('U' if c.get('_IsUnderLayerEnd') else '')
                print(f"      -> S{c['_NextStateID']} {flags} if {short(c['_Condition'])}")
            if st.get('_ReferenceThinkData'): print('      ref', short(st['_ReferenceThinkData']))
for k in sys.argv[1:]:
    ks = [x for x in D if k in x]
    for kk in ks: print('==', kk); show(kk)
