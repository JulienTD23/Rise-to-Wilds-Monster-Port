"""Add one external sound effect to Magnamalo's SE bank and trigger list (0.12.104).

  python3 add_sfx.py SRC_AUDIO BANK_IN BANK_OUT TRIGLIST_IN TRIGLIST_OUT --name NAME [--volume DB]
                     [--template-sound HEXID] [--template-trigger ID]

* decodes SRC_AUDIO with ffmpeg to 48 kHz stereo 16-bit, trims leading/trailing silence (-60 dBFS),
  5 ms fade in / 30 ms fade out, and wraps it as a Wwise PCM .wem (fmt 0xFFFE, channel config 0x3102)
* bank: appends the media (DIDX/DATA), and a Sound + Play action + Event cloned from the template sound
  (its parent, attenuation and bus routing); the clone's source is set to PCM / the new media, volume to --volume
* trigger list (soundlib.SoundTriggerInfoListData): appends a SoundTriggerInfo cloned from --template-trigger with
  the new trigger and event IDs
IDs are FNV-1 32-bit hashes of NAME-based strings (checked for collisions). Prints the trigger ID.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import argparse, os, struct, subprocess, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wwise, rszparse

RSZ_JSON = f'{PORT_ROOT}/ref/rszmhwilds.json'


def fnv1(s):
    h = 2166136261
    for c in s.lower().encode():
        h = (h * 16777619) & 0xFFFFFFFF
        h ^= c
    return h


def make_wem(src, rate=48000):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', src, '-ac', '2', '-ar', str(rate), '-f', 's16le', '-'],
                         check=True, capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2).astype(np.float64)
    thr = 32768 * 10 ** (-60 / 20)
    loud = np.where(np.abs(a).max(axis=1) > thr)[0]
    a = a[loud[0]:loud[-1] + 1]
    fi, fo = int(rate * 0.005), int(rate * 0.03)
    a[:fi] *= np.linspace(0, 1, fi)[:, None]
    a[-fo:] *= np.linspace(1, 0, fo)[:, None]
    pcm = np.clip(np.round(a), -32768, 32767).astype('<i2').tobytes()
    ch, bits = 2, 16
    fmt = struct.pack('<HHIIHHHHI', 0xFFFE, ch, rate, rate * ch * bits // 8, ch * bits // 8, bits, 6, 0, 0x3102)
    body = b'WAVE' + b'fmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(pcm)) + pcm
    return b'RIFF' + struct.pack('<I', len(body)) + body, len(a) / rate


def add_to_bank(b, wem, name, volume, template_sound):
    c = wwise.chunks(b)
    h = wwise.hirc(b)
    ids = {x['id'] for x in h} | {d['id'] for d in wwise.didx(b)}
    media_id, sound_id = fnv1(name + '_media'), fnv1(name + '_sound')
    action_id, event_id = fnv1(name + '_play'), fnv1('play_' + name)
    for i in (media_id, sound_id, action_id, event_id):
        assert i not in ids, f'ID collision {i}'
    by = {x['id']: x for x in h}
    tpl = by[template_sound]
    assert tpl['type'] == 2
    sb = bytearray(b[tpl['body']:tpl['end']])
    # AkBankSourceData: plugin u32, stream type u8, source id u32, in-memory size u32, source bits u8
    assert struct.unpack_from('<I', sb, 0)[0] == 0x00040001, 'template is not a Vorbis sound'
    struct.pack_into('<IBII', sb, 0, 0x00010001, 0, media_id, len(wem))
    sb[13] = 0
    # NodeBaseParams: override FX u8, numFx u8, override meta u8, numMeta u8, override attach u8, bus u32,
    # parent u32, bit vector u8, then the props (count u8, ids, values)
    assert sb[15] == 0 and sb[17] == 0, 'template has FX / metadata entries; offsets would differ'
    n = sb[28]
    pids = list(sb[29:29 + n])
    assert 0 in pids, 'template has no volume prop'
    struct.pack_into('<f', sb, 29 + n + 4 * pids.index(0), volume)
    # Play action and event cloned from the template's
    act = next(x for x in h if x['type'] == 3 and struct.unpack_from('<I', b, x['body'] + 2)[0] == template_sound)
    ab = bytearray(b[act['body']:act['end']]); struct.pack_into('<I', ab, 2, sound_id)
    ev = next(x for x in h if x['type'] == 4 and action_id is not None and
              act['id'] in struct.unpack_from('<%dI' % b[x['body']], b, x['body'] + 1))
    eb = bytes([1]) + struct.pack('<I', action_id)

    def obj(t, oid, body):
        return bytes([t]) + struct.pack('<II', len(body) + 4, oid) + bytes(body)
    # DIDX / DATA
    do, dsz = c['DATA']
    data = bytearray(b[do:do + dsz])
    off = (len(data) + 15) & ~15
    data += b'\0' * (off - len(data)) + wem
    xo, xsz = c['DIDX']
    didx = b[xo:xo + xsz] + struct.pack('<III', media_id, off, len(wem))
    ho, hsz = c['HIRC']
    cnt = struct.unpack_from('<I', b, ho)[0]
    hirc = struct.pack('<I', cnt + 3) + b[ho + 4:ho + hsz] + obj(2, sound_id, sb) + obj(3, action_id, ab) + obj(4, event_id, eb)
    out = bytearray()
    order = []
    o = 0
    while o + 8 <= len(b):
        tag = b[o:o + 4].decode('latin1'); sz = struct.unpack_from('<I', b, o + 4)[0]; order.append((tag, o + 8, sz)); o += 8 + sz
    for tag, p, sz in order:
        payload = {'DIDX': didx, 'DATA': bytes(data), 'HIRC': hirc}.get(tag, b[p:p + sz])
        out += tag.encode('latin1') + struct.pack('<I', len(payload)) + payload
    return bytes(out), dict(media=media_id, sound=sound_id, action=action_id, event=event_id, template_event=ev['id'])


class Writer:
    def __init__(self, T, start):
        self.T, self.out, self.base = T, bytearray(), start
        self.byname = {v['name']: v for v in T.values()}

    def align(self, a):
        if a > 1:
            pos = self.base + len(self.out)
            self.out += b'\0' * ((-pos) % a)

    def value(self, fd, v):
        code, sz, al = fd['type'], fd['size'], fd['align']
        if code in ('String', 'Resource'):
            self.align(4)
            s = (v or '') + '\0'               # RE strings carry their terminator, empty ones too (count 1)
            self.out += struct.pack('<I', len(s)) + s.encode('utf-16-le')
            return
        if code == 'Struct':
            self.fields(self.byname[fd['original_type']]['fields'], v); return
        self.align(al)
        if code in ('Object', 'UserData', 'U32'): self.out += struct.pack('<I', v)
        elif code == 'S32': self.out += struct.pack('<i', v)
        elif code == 'F32': self.out += struct.pack('<f', v)
        elif code == 'Bool': self.out += bytes([1 if v else 0]) + b'\0' * (sz - 1)
        else:
            assert isinstance(v, (bytes, bytearray)) and len(v) == sz, (fd['name'], v)
            self.out += v

    def fields(self, fields, vals):
        for fd in fields:
            if fd['array']:
                self.align(4)
                self.out += struct.pack('<I', len(vals[fd['name']]))
                for x in vals[fd['name']]: self.value(fd, x)
            else:
                self.value(fd, vals[fd['name']])


def instance_spans(buf, T):
    """Data start/end (absolute) of every instance."""
    i = buf.find(b'RSZ\x00')
    _, ver, oc, ic, uc, _r, io, do, uo = struct.unpack_from('<4sIiiiiQQQ', buf, i)
    r = rszparse.Reader(buf, T); r.pos = i + do
    spans = [None]
    for k in range(1, ic):
        th = struct.unpack_from('<I', buf, i + io + k * 8)[0]
        t = T[th]
        if t['fields']:
            # alignment of the first field decides where the instance starts
            f0 = t['fields'][0]
            r.align(4 if f0['array'] or f0['type'] in ('String', 'Resource') else f0['align'])
        s0 = r.pos
        vals = r.fields(t['fields'])
        spans.append((s0, r.pos, t, vals, th))
    return spans


def add_trigger(buf, trigger_id, event_id, template_trigger):
    T = rszparse.load(RSZ_JSON)
    i = buf.find(b'RSZ\x00')
    magic, ver, oc, ic, uc, _r, io, do, uo = struct.unpack_from('<4sIiiiiQQQ', buf, i)
    assert uc == 0 and oc == 1
    spans = instance_spans(buf, T)
    root = struct.unpack_from('<i', buf, i + 48)[0]
    assert root == ic - 1 and spans[root][2]['name'] == 'soundlib.SoundTriggerInfoListData'
    infos = [struct.unpack_from('<II', buf, i + io + k * 8) for k in range(ic)]
    tids = {s[3]['_TriggerId'] for s in spans[1:root]}
    assert trigger_id not in tids, 'trigger ID collision'
    tpl = next(s for s in spans[1:root] if s[3]['_TriggerId'] == template_trigger)
    vals = dict(tpl[3]); vals['_TriggerId'] = trigger_id; vals['_EventId'] = event_id
    new_k = root                       # the new info goes where the list was; the list moves up one
    new_ic = ic + 1
    io2 = io
    infos2 = infos[:new_k] + [infos[tpl and spans.index(tpl)]] + [infos[root]]
    end_inst = 48 + 4 * oc
    assert io == end_inst, 'instance infos do not follow the object table'
    hdr_end = io2 + new_ic * 8
    do2 = hdr_end + ((-(i + hdr_end)) % 16)
    # data up to the end of the last trigger info is kept byte for byte only if the data start does not move
    old_data_prefix = buf[i + do: spans[root - 1][1]]
    assert do2 == do, f'data start moved ({do} -> {do2}); re-serialising everything is not implemented'
    w = Writer(T, i + do2 + len(old_data_prefix))
    w.fields(tpl[2]['fields'], vals)
    lst = dict(spans[root][3]); lst['_TriggerInfoList'] = list(lst['_TriggerInfoList']) + [new_k]
    # the list instance starts aligned like before
    f0 = spans[root][2]['fields'][0]
    w.align(4 if f0['array'] or f0['type'] in ('String', 'Resource') else f0['align'])
    w.fields(spans[root][2]['fields'], lst)
    rsz = bytearray(struct.pack('<4sIiiiiQQQ', magic, ver, oc, new_ic, uc, _r, io2, do2, do2))
    rsz += struct.pack('<i', new_k + 1)
    rsz += b''.join(struct.pack('<II', *x) for x in infos2)
    rsz += b'\0' * (do2 - len(rsz))
    rsz += old_data_prefix + w.out
    out = bytes(buf[:i]) + bytes(rsz)
    # verify
    inst, end, n = rszparse.parse(out, T)
    assert end == n, (end, n)
    assert inst[new_k + 1][1]['_TriggerInfoList'][-1] == new_k
    assert inst[new_k][1]['_TriggerId'] == trigger_id and inst[new_k][1]['_EventId'] == event_id
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('bank_in'); ap.add_argument('bank_out')
    ap.add_argument('trig_in'); ap.add_argument('trig_out')
    ap.add_argument('--name', required=True)
    ap.add_argument('--volume', type=float, default=-11.0)
    ap.add_argument('--template-sound', default='0x210c2e66')       # the 4,2 roar: its attenuation / routing
    ap.add_argument('--template-trigger', type=int, default=213821847)
    a = ap.parse_args()
    wem, dur = make_wem(a.src)
    bank, ids = add_to_bank(open(a.bank_in, 'rb').read(), wem, a.name, a.volume, int(a.template_sound, 0))
    trig_id = fnv1(a.name + '_trigger')
    trig = add_trigger(open(a.trig_in, 'rb').read(), trig_id, ids['event'], a.template_trigger)
    open(a.bank_out, 'wb').write(bank)
    open(a.trig_out, 'wb').write(trig)
    print(f'wem {len(wem)} bytes, {dur:.2f} s; ids {ids}; trigger {trig_id}')


if __name__ == '__main__':
    main()
