"""Parse every instance of every RSZ block in a file with the current templates (structs inline, as the game
reads them) and report blocks that fail or don't end exactly where the data ends."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, struct
sys.path.insert(0, os.path.dirname(__file__))
import rszparse as R
T = R.load(f'{PORT_ROOT}/ref/rszmhwilds_v38.json')

def check(path):
    buf = open(path, 'rb').read()
    out = []
    o = buf.find(b'RSZ\x00')
    while o >= 0:
        _, ver, oc, ic, uc, _r, io, do, uo = struct.unpack_from('<4sIiiiiQQQ', buf, o)
        nxt = buf.find(b'RSZ\x00', o + 4)
        ud = {struct.unpack_from('<i', buf, o + uo + k * 16)[0] for k in range(uc)}
        r = R.Reader(buf, T); r.pos = o + do; r.base = o + do
        bad = None
        for k in range(1, ic):
            th, crc = struct.unpack_from('<II', buf, o + io + k * 8)
            if k in ud: continue
            t = T.get(th)
            if t is None: bad = f'unknown type {th:#x} at instance {k}'; break
            start = r.pos
            try: r.fields(t['fields'])
            except Exception as e: bad = f'instance {k} {t["name"]} at data+{start - (o + do):#x}: {e}'; break
        end = nxt if nxt > 0 else len(buf)
        if bad is None and r.pos != end and not (nxt < 0 and 0 <= end - r.pos < 16 and not buf[r.pos:end].strip(b'\0')):
            bad = f'parsed to data+{r.pos - (o + do):#x}, data ends at +{end - (o + do):#x} ({end - r.pos:+d} bytes)'
        out.append((o, ic, bad))
        o = nxt
    return out

if __name__ == '__main__':
    for root in sys.argv[1:]:
        files = [root] if os.path.isfile(root) else [os.path.join(r, f) for r, _, fs in os.walk(root) for f in fs]
        for p in sorted(files):
            if not any(x in p for x in ('.user.', '.rcol.', '.pfb.')): continue
            for o, ic, bad in check(p):
                print(('BAD  ' if bad else 'ok   ') + os.path.relpath(p, root if os.path.isdir(root) else os.path.dirname(root)), f'(rsz@{o}, {ic} inst)', bad or '')
