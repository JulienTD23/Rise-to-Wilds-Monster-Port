"""Rise (motlist 528 / mot 495) -> Wilds (motlist 992 / mot 932) bone-animation converter, built on REasy."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, copy; sys.path.insert(0,f'{SCRIPT_DIR}'); import reasy_env
import numpy as np
from reasy_env import read_file, write_file
from file_handlers.motion.rules import encoding
from file_handlers.motion.keys import decode_keys

RISE, WILDS = 'mot458', 'mot932'

def fix_track(t):
    if t is None or t.shares is not None: return
    if t.kind == 'quaternion' and t.encoding == 96:   # same packing, byte order flipped in Wilds
        raw = np.frombuffer(t.data, np.uint8).reshape(-1, 6)[:, ::-1]
        t.data = raw.tobytes()
    encoding(WILDS, t.kind, t.encoding)  # raises if Wilds lacks the code

def convert(ml, keep_sequences=False):
    ml.version = 992
    for e in ml.entries:
        m = e.item
        if type(m).__name__ != 'Motion': continue
        m.version = 932
        for c in m.channels:
            for t in (c.translation, c.rotation, c.scale): fix_track(t)
        for p in m.properties: fix_track(p.track)
        if not keep_sequences:
            m.sequences = []
        e.overrides = []
    return ml

def verify(src_bytes, out_bytes):
    a = read_file(src_bytes); b = read_file(out_bytes); worst = 0.0; n = 0
    for ea, eb in zip(a.entries, b.entries):
        ma, mb = ea.item, eb.item
        assert ma.name == mb.name and len(ma.channels) == len(mb.channels)
        for ca, cb in zip(ma.channels, mb.channels):
            for f in ('translation','rotation','scale'):
                ta, tb = getattr(ca,f), getattr(cb,f)
                if ta is None: assert tb is None; continue
                va = decode_keys(ta, encoding(RISE, ta.kind, ta.encoding))
                vb = decode_keys(tb, encoding(WILDS, tb.kind, tb.encoding))
                assert ta.frames == tb.frames
                d = float(np.max(np.abs(va - vb))) if va.size else 0.0
                if ta.kind == 'quaternion':  # q and -q are the same rotation
                    d = min(d, float(np.max(np.abs(va + vb))))
                worst = max(worst, d); n += 1
    return n, worst

if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    raw = open(src,'rb').read()
    out = write_file(convert(read_file(raw)))
    open(dst,'wb').write(out)
    n, worst = verify(raw, out)
    print(f'{src.split("/")[-1]} -> {dst.split("/")[-1]}: {len(raw)} -> {len(out)} bytes, {n} tracks, max key diff {worst:.2e}')
