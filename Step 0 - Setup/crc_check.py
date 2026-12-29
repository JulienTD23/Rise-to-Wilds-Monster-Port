"""Check every RSZ type in shipped .user/.pfb/.rcol files against the current game's CRCs (il2cpp dump)."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, json, struct
C = json.load(open(f'{PORT_ROOT}/out/dump_crcs.json'))
T = json.load(open(f'{PORT_ROOT}/ref/rszmhwilds_v38.json'))
NAME = {int(k, 16) if not k.isdigit() else int(k): v['name'] for k, v in T.items() if isinstance(v, dict) and 'name' in v}
def rsz_blocks(b):
    i = 0
    while True:
        i = b.find(b'RSZ\x00', i)
        if i < 0: return
        yield i; i += 4
def check(path):
    b = open(path, 'rb').read(); bad = []
    for o in rsz_blocks(b):
        try:
            ver, objc, instc = struct.unpack_from('<III', b, o + 4)
            inst_off = struct.unpack_from('<Q', b, o + 0x18)[0] if ver >= 4 else struct.unpack_from('<Q', b, o + 0x14)[0]
        except struct.error: continue
        if instc > 100000 or o + inst_off + instc * 8 > len(b): continue
        for k in range(1, instc):
            tid, crc = struct.unpack_from('<II', b, o + inst_off + 8 * k)
            n = NAME.get(tid)
            if n and C.get(n) not in (None, '0') and int(C[n], 16) != crc:
                bad.append((n, hex(crc), C[n]))
    return sorted(set(bad))
if __name__ == '__main__':
    for root in sys.argv[1:]:
        for r, _, fs in os.walk(root):
            for f in fs:
                if any(x in f for x in ('.user.', '.pfb.', '.rcol.')):
                    bad = check(os.path.join(r, f))
                    if bad: print(os.path.relpath(os.path.join(r, f), root), bad[:4], f'({len(bad)} types)')
