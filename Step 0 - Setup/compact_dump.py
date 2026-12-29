"""Stream a REFramework il2cpp_dump.json into a compact JSONL index (one type per line)."""
import sys, json, re, ijson

src, dst = sys.argv[1], sys.argv[2]
n = 0
class _Fix:
    # quote integers too large for the C parser (dump is pretty-printed: one value per line)
    rx = re.compile(rb'(:\s*)(-?\d{19,})(\s*,?\s*)$')
    def __init__(self, fh): self.fh = fh; self.buf = b''
    def read(self, n=-1):
        while n < 0 or len(self.buf) < n:
            line = self.fh.readline()
            if not line: break
            self.buf += self.rx.sub(rb'\1"\2"\3', line.rstrip(b'\r\n')) + b'\n'
        if n < 0: out, self.buf = self.buf, b''
        else: out, self.buf = self.buf[:n], self.buf[n:]
        return out

with open(src, 'rb') as raw, open(dst, 'w') as out:
    f = _Fix(raw)
    for name, t in ijson.kvitems(f, '', use_float=True):
        rec = {'n': name, 'p': t.get('parent'), 'sz': t.get('size'), 'crc': t.get('crc'), 'fl': t.get('flags')}
        fields = []
        for fn, fv in (t.get('fields') or {}).items():
            e = {'n': fn, 't': fv.get('type'), 'o': fv.get('offset_from_base')}
            if 'flags' in fv: e['fl'] = fv['flags']
            if 'default' in fv: e['d'] = fv['default']
            fields.append(e)
        if fields: rec['f'] = fields
        methods = []
        for mn, mv in (t.get('methods') or {}).items():
            base = re.sub(r'\d+$', '', mn)
            e = {'n': base, 'r': (mv.get('returns') or {}).get('type')}
            ps = mv.get('params')
            if ps: e['a'] = [(p.get('name'), p.get('type')) for p in ps]
            fl = mv.get('flags', '')
            if 'Static' in fl: e['s'] = 1
            if 'Virtual' in fl: e['v'] = 1
            methods.append(e)
        if methods: rec['m'] = methods
        props = t.get('reflection_properties')
        if props: rec['rp'] = list(props.keys()) if isinstance(props, dict) else props
        out.write(json.dumps(rec, default=str) + '\n')
        n += 1
print('types', n)
