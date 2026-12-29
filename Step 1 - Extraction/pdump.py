"""Dump a Wilds pfb/user/scn via REasy: every instance with its fields (objects shown as #index).
Usage: pdump.py FILE [template.json] [--maxlen N]"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U
from file_handlers.rsz.rsz_data_types import ObjectData, ArrayData, UserDataData
reg = next((a for a in sys.argv[2:] if a.endswith('.json')), f'{PORT_ROOT}/ref/rszmhwilds_v38.json')
z = U.load(sys.argv[1], reg)
def v2s(v):
    if isinstance(v, ArrayData): return '[' + ', '.join(v2s(x) for x in v.values) + ']'
    if isinstance(v, ObjectData): return f'#{v.value}'
    if isinstance(v, UserDataData): return f'ud:{getattr(v, "value", "")}{getattr(v, "string", "")}'
    x = getattr(v, 'value', v)
    if hasattr(v, 'guid_str'): return v.guid_str
    if isinstance(x, (bytes, bytearray)): return x.hex()
    return repr(x)
print('gameobjects', len(getattr(z, 'gameobjects', []) or []), 'resources', [r for r in getattr(z, '_resource_str_map', {}).values()][:50] if hasattr(z, '_resource_str_map') else '')
for i in range(1, len(z.instance_infos)):
    try: name = U.tname(z, i)
    except Exception: name = '?'
    f = z.parsed_elements.get(i, {})
    print(f'#{i} {name}')
    for k, v in f.items():
        s = v2s(v)
        print(f'    {k} = {s[:200]}')
