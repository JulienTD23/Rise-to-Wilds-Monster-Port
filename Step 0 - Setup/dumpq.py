"""Query types from the 2 GB il2cpp dump without loading it: python dumpq.py Type [Type...] [--m pattern]"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json, mmap, re
p = f'{PORT_ROOT}/input/sdk/json/il2cpp_dump.json'
f = open(p, 'rb'); mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
args = [a for a in sys.argv[1:] if not a.startswith('--')]
pat = next((a[4:] for a in sys.argv[1:] if a.startswith('--m=')), None)
dec = json.JSONDecoder()
def get(t):
    key = ('"%s": {' % t).encode()
    i = mm.find(key)
    if i < 0:
        key = ('"%s":{' % t).encode(); i = mm.find(key)
    if i < 0: return None
    j = i + len(key) - 1
    # grow chunk until decodable
    n = 1 << 16
    while True:
        s = mm[j:j + n].decode('utf-8', 'ignore')
        try: return dec.raw_decode(s)[0]
        except json.JSONDecodeError:
            if n > 1 << 26: raise
            n <<= 1
for t in args:
    e = get(t)
    if e is None: print('missing', t); continue
    print('==', t, 'parent:', e.get('parent'), 'size:', e.get('size'))
    flds = e.get('fields') or {}
    print('  fields:', ', '.join(f"{k}:{(v or {}).get('type')}@{(v or {}).get('offset_from_base', (v or {}).get('offset'))}" for k, v in flds.items()))
    ms = list((e.get('methods') or {}).keys())
    if pat: ms = [m for m in ms if re.search(pat, m, re.I)]
    print('  methods:', ms[:120])
