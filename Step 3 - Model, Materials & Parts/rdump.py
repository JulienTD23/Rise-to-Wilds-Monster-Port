"""Pretty-print a parsed RSZ file (Rise or Wilds) as an object tree."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json
sys.path.insert(0, f'{SCRIPT_DIR}')
import rszparse
def dump(path, tmpl, maxdepth=6, maxlist=60):
    T = rszparse.load(tmpl)
    out, pos, L = rszparse.parse(open(path, 'rb').read(), T)
    lines = []
    def fmt(v):
        if isinstance(v, bytes): return v.hex() if len(v) > 8 else repr(v)
        return repr(v)
    def show(idx, depth, seen):
        if idx in seen or depth > maxdepth or not (0 < idx < len(out)) or out[idx] is None: return
        seen = seen | {idx}
        name, vals = out[idx]
        lines.append('  ' * depth + f'#{idx} {name}')
        t = next((t for t in T.values() if t['name'] == name), None)
        objf = {f['name'] for f in (t['fields'] if t else []) if f['type'] in ('Object', 'UserData')}
        for k, v in vals.items():
            if k in objf:
                vs = v if isinstance(v, list) else [v]
                lines.append('  ' * (depth + 1) + f'{k}: ->{vs[:maxlist]}')
                for x in vs[:maxlist]: show(x, depth + 2, seen)
            elif isinstance(v, list):
                lines.append('  ' * (depth + 1) + f'{k}: [{", ".join(fmt(x) for x in v[:maxlist])}]{"..." if len(v) > maxlist else ""}')
            else:
                lines.append('  ' * (depth + 1) + f'{k}: {fmt(v)}')
    # roots: object table entries
    import struct
    b = open(path, 'rb').read(); i = b.find(b'RSZ\x00')
    _, ver, oc, ic, uc, _r, io, do, uo = struct.unpack_from('<4sIiiiiQQQ', b, i)
    roots = [struct.unpack_from('<i', b, i + 0x30 + k * 4)[0] for k in range(oc)]
    for r in roots: show(r, 0, set())
    return '\n'.join(lines)
if __name__ == '__main__':
    print(dump(sys.argv[1], sys.argv[2]))
