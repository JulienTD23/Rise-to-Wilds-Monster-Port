"""Minimal RSZ parser: walks every instance's fields with a template and checks byte consumption."""
import struct, json


def load(path):
    raw = json.load(open(path))
    return {int(k, 16): v for k, v in raw.items() if k}


class Reader:
    def __init__(self, buf, T):
        self.b, self.T, self.pos = buf, T, 0
        self.byname = {v['name']: v for v in T.values()}

    def align(self, a):
        if a > 1:
            self.pos = (self.pos + a - 1) & ~(a - 1)

    def value(self, fd):
        code, sz, al = fd['type'], fd['size'], fd['align']
        if code in ('String', 'Resource'):
            self.align(4)
            n = struct.unpack_from('<I', self.b, self.pos)[0]; self.pos += 4
            s = self.b[self.pos:self.pos + n * 2].decode('utf-16-le', 'replace'); self.pos += n * 2
            return s.rstrip('\x00')
        if code == 'RuntimeType':
            self.align(4)
            n = struct.unpack_from('<I', self.b, self.pos)[0]; self.pos += 4
            s = self.b[self.pos:self.pos + n].decode('ascii', 'replace'); self.pos += n
            return s.rstrip('\x00')
        if code == 'Struct':
            tn = fd['original_type']
            if tn.startswith('System.Collections.Generic.List`1<'): tn = tn[len('System.Collections.Generic.List`1<'):-1]
            if tn.endswith('[]'): tn = tn[:-2]
            st = self.byname.get(tn)
            if st is None:
                raise KeyError(f"struct {fd['original_type']} missing")
            return self.fields(st['fields'])
        self.align(al)
        v = self.b[self.pos:self.pos + sz]; self.pos += sz
        if code in ('Object', 'UserData', 'U32'): return struct.unpack('<I', v)[0]
        if code == 'S32': return struct.unpack('<i', v)[0]
        if code == 'F32': return struct.unpack('<f', v)[0]
        if code == 'Bool': return v[0] != 0
        return v

    def fields(self, fields):
        vals = {}
        for fd in fields:
            if fd['array']:
                self.align(4)
                n = struct.unpack_from('<I', self.b, self.pos)[0]; self.pos += 4
                if n > 200000:
                    raise ValueError(f"bad array count {n} at {fd['name']}")
                vals[fd['name']] = [self.value(fd) for _ in range(n)]
            else:
                vals[fd['name']] = self.value(fd)
        return vals


def parse(buf, T):
    """Returns (instances, end_pos, buffer_len). instances[i] = (type_name, values) or None."""
    i = buf.find(b'RSZ\x00')
    _, ver, oc, ic, uc, _r, io, do, uo = struct.unpack_from('<4sIiiiiQQQ', buf, i)
    ud_ids = set()
    for k in range(uc):
        iid = struct.unpack_from('<i', buf, i + uo + k * 16)[0]
        ud_ids.add(iid)
    r = Reader(buf, T)
    r.pos = i + do
    out = []
    for k in range(ic):
        th, crc = struct.unpack_from('<II', buf, i + io + k * 8)
        t = T.get(th)
        if k == 0:
            out.append(None); continue
        if t is None:
            raise KeyError(f'type {th:08x} missing')
        if k in ud_ids:
            out.append((t['name'], {'<external userdata>': True})); continue
        out.append((t['name'], r.fields(t['fields'])))
    return out, r.pos, len(buf)
