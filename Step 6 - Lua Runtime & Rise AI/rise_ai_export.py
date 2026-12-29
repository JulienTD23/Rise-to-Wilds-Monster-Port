"""Export Magnamalo's Rise AI user files (ai_fsm_user_data + act_tbl_user_data) to nested JSON."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json, struct, os, glob, collections
sys.path.insert(0, f'{SCRIPT_DIR}'); import rszparse
T = rszparse.load(f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
byname = {t['name']: t for t in T.values()}
def tree(path):
    b = open(path, 'rb').read(); i = b.find(b'RSZ\x00')
    out, pos, L = rszparse.parse(b, T)
    _, ver, oc, ic, uc, _r, io, do, uo = struct.unpack_from('<4sIiiiiQQQ', b, i)
    roots = [struct.unpack_from('<i', b, i + 0x30 + k * 4)[0] for k in range(oc)]
    ud = {}
    for k in range(uc):
        iid, th, po = struct.unpack_from('<iIQ', b, i + uo + k * 16)
        e = b.index(b'\x00\x00', i + po)
        while (e - (i + po)) % 2: e = b.index(b'\x00\x00', e + 1)
        ud[iid] = b[i + po:e].decode('utf-16le')
    def node(idx, seen):
        if not (0 < idx < len(out)) or out[idx] is None or idx in seen: return None
        name, vals = out[idx]; t = byname.get(name)
        if idx in ud: return {'$t': name, '$ref': ud[idx]}
        objf = {f['name'] for f in (t['fields'] if t else []) if f['type'] in ('Object', 'UserData')}
        d = {'$t': name}
        for k, v in vals.items():
            if k in objf:
                d[k] = [node(x, seen | {idx}) for x in v] if isinstance(v, list) else node(v, seen | {idx})
            elif isinstance(v, bytes):
                d[k] = int.from_bytes(v, 'little') if len(v) <= 8 else v.hex()
            elif isinstance(v, list):
                d[k] = [int.from_bytes(x, 'little') if isinstance(x, bytes) and len(x) <= 8 else (x.hex() if isinstance(x, bytes) else x) for x in v]
            else: d[k] = v
        return d
    return [node(r, set()) for r in roots]
base = f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089'
res, bad = {}, []
for p in sorted([q for q in glob.glob(base + '/00/ai_fsm_user_data/**/*', recursive=True) + glob.glob(base + '/common/act_tbl_user_data/**/*', recursive=True) if os.path.isfile(q)]):
    key = os.path.relpath(p, base)
    try: res[key] = tree(p)
    except Exception as e: bad.append((key, str(e)[:80]))
json.dump(res, open(f'{PORT_ROOT}/out/rise_em089_ai.json', 'w'))
print(len(res), 'files ok,', len(bad), 'failed'); print(bad[:10])
c = collections.Counter()
def walk(o):
    if isinstance(o, dict):
        c[o.get('$t')] += 1
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
walk(res)
for k, v in c.most_common(70): print(v, k)
