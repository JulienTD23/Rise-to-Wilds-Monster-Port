"""Read Rise (Wwise bank v140) sound structure: events -> actions -> containers -> sounds, with parents,
volume props and media, enough to rebuild each playable sound as a simple Wilds object."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import struct, sys
sys.path.insert(0, f'{SCRIPT_DIR}')
import wwise

SOUND, ACTION, EVENT, RANSEQ, SWITCH, MIXER, LAYER = 2, 3, 4, 5, 6, 7, 9
PLAY = 0x0403

def node_base(b, p):
    """Parse v140 NodeBaseParams up to and including the prop bundles. Returns (parent, bus, props, end)."""
    p += 1; nfx = b[p]; p += 1
    if nfx: p += 1 + 7 * nfx
    p += 1; nmd = b[p]; p += 1 + 6 * nmd
    p += 1                                   # bOverrideAttachmentParams
    bus, parent = struct.unpack_from('<II', b, p); p += 8
    p += 1                                   # byBitVector
    n = b[p]; ids = b[p + 1:p + 1 + n]; p += 1 + n
    props = {pid: b[p + 4 * i:p + 4 * i + 4] for i, pid in enumerate(ids)}; p += 4 * n
    n = b[p]; p += 1 + n + 8 * n             # ranged props
    return parent, bus, props, p

class Bank:
    def __init__(self, bnk, media_bnk):
        self.b = open(bnk, 'rb').read()
        m = open(media_bnk, 'rb').read()
        self.media = {x['id']: m[x['abs']:x['abs'] + x['size']] for x in wwise.didx(m)}
        self.objs = {o['id']: o for o in wwise.hirc(self.b)}
        self.info = {}
        for oid, o in self.objs.items():
            body = self.b[o['body']:o['end']]
            if o['type'] in (SOUND, RANSEQ, SWITCH, MIXER, LAYER):
                start = 14 if o['type'] == SOUND else 0
                try:
                    parent, bus, props, end = node_base(body, start)
                except Exception:
                    parent, bus, props, end = None, None, {}, None
                self.info[oid] = dict(type=o['type'], parent=parent, props=props, body=body, end=end)
        self.children = {}
        for oid, i in self.info.items():
            if i['parent'] in self.info:
                self.children.setdefault(i['parent'], []).append(oid)

    def body(self, oid):
        o = self.objs[oid]; return self.b[o['body']:o['end']]

    def volume(self, oid):
        """Sum of Volume props (prop 0, dB) from the object up its parent chain."""
        v, seen = 0.0, set()
        while oid in self.info and oid not in seen:
            seen.add(oid)
            raw = self.info[oid]['props'].get(0)
            if raw: v += struct.unpack('<f', raw)[0]
            oid = self.info[oid]['parent']
        return v

    def sound_source(self, oid):
        pid, stype, sid, size = struct.unpack_from('<IBII', self.body(oid), 0)
        return pid, stype, sid, size

    def switch_default_items(self, oid):
        kids = set(self.children.get(oid, []))
        body = self.info[oid]['body']
        if not kids: return []
        n = len(kids)
        for p in range(0, len(body) - 4 * (n + 1)):
            if struct.unpack_from('<I', body, p)[0] == n and set(struct.unpack_from(f'<{n}I', body, p + 4)) == kids:
                default = struct.unpack_from('<I', body, p - 5)[0]
                q = p + 4 + 4 * n
                ng = struct.unpack_from('<I', body, q)[0]; q += 4
                for _ in range(ng):
                    sw, ni = struct.unpack_from('<II', body, q); q += 8
                    items = list(struct.unpack_from(f'<{ni}I', body, q)); q += 4 * ni
                    if sw == default: return items
                return sorted(kids)
        return sorted(kids)

    def expand(self, oid, depth=0):
        """Layers of alternatives: [[sound, ...], ...]; each layer plays one random alternative."""
        if depth > 12 or oid not in self.info: return []
        t = self.info[oid]['type']
        if t == SOUND:
            pid = self.sound_source(oid)[0]
            return [[oid]] if pid == 0x40001 else []
        if t == LAYER:
            out = []
            for c in sorted(self.children.get(oid, [])): out += self.expand(c, depth + 1)
            return out
        kids = self.switch_default_items(oid) if t == SWITCH else sorted(self.children.get(oid, []))
        alts = []
        for c in kids:
            for layer in self.expand(c, depth + 1)[:1]:     # a random/switch child counts by its first layer
                alts += layer
        return [alts] if alts else []

    def event_layers(self, eid):
        if eid not in self.objs or self.objs[eid]['type'] != EVENT: return None
        body = self.body(eid); acts = []
        for p in range(0, len(body) - 3):
            v = struct.unpack_from('<I', body, p)[0]
            if v in self.objs and self.objs[v]['type'] == ACTION and v not in acts: acts.append(v)
        layers = []
        for a in acts:
            ab = self.body(a)
            atype, target = struct.unpack_from('<HI', ab, 0)
            if atype == PLAY: layers += self.expand(target)
        return layers
