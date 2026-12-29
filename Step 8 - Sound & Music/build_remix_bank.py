"""Add the 'Barbarous Beast - Dance Remix' as a second Magnamalo battle theme to bgm_resident_ev.sbnk.

Input bank already has Magnamalo's Rise theme (build_music_bank.py). Adds:
  media  : intro (PCM, 0 .. L0) and loop (PCM, L0 .. L1, with a baked 20 ms crossfade into L0 at its end)
  objects: 2 tracks, 2 segments, 1 playlist [intro x1 -> loop forever], cloned from Magnamalo's own objects
  switch : a new state value (REMIX_STATE) under the battle switch, cloned from Magnamalo's branch
The runtime picks which state SoundMusicEmDefine reports for Magnamalo.

PCM, not Vorbis: Wwise Vorbis needs Audiokinetic's encoder. Uncompressed costs ~24 MB.

Usage: build_remix_bank.py IN_SBNK WAV OUT_SBNK
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, struct, json, copy, wave
import numpy as np
sys.path.insert(0, f'{SCRIPT_DIR}')
import wwise, wwtree
from build_music_bank import fnv, obj_bytes, replace_u32

SWITCH = 224923306
MAG_STATE = 4117163
L0, PERIOD = 1732004, 4335613          # loop start (39.274 s) and repeat period (98.313 s) at 44.1 kHz
XFADE = 882                            # 20 ms
GAIN = 0.8                             # 0.12.42: user, 20 % quieter to sit with the Rise theme
PCM_PLUGIN = 0x00010001
VORBIS_PLUGIN = 0x00040001

def pcm_wem(frames, rate):
    data = frames.astype('<i2').tobytes()
    fmt = struct.pack('<HHIIHHHHI', 0xFFFE, 2, rate, rate * 4, 4, 16, 6, 0, 0x00003102)
    body = b'WAVE' + b'fmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(data)) + data
    return b'RIFF' + struct.pack('<I', len(body)) + body

def main(in_path, wav_path, out_path):
    w = wave.open(wav_path); rate = w.getframerate(); assert w.getnchannels() == 2 and w.getsampwidth() == 2
    x = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').reshape(-1, 2).astype(np.float64)
    L1 = L0 + PERIOD
    intro = x[:L0].copy()
    loop = x[L0:L1].copy()
    a = np.linspace(0, 1, XFADE, endpoint=False)[:, None]
    loop[-XFADE:] = x[L1 - XFADE:L1] * (1 - a) + x[L0 - XFADE:L0] * a
    intro, loop = intro * GAIN, loop * GAIN
    intro, loop = np.clip(np.round(intro), -32768, 32767), np.clip(np.round(loop), -32768, 32767)
    wems = {'intro': pcm_wem(intro, rate), 'loop': pcm_wem(loop, rate)}
    dur = {'intro': len(intro) * 1000.0 / rate, 'loop': len(loop) * 1000.0 / rate}

    B = open(in_path, 'rb').read()
    H = wwise.hirc(B); BY = {o['id']: o for o in H}
    taken = set(BY) | {m['id'] for m in wwise.didx(B)}
    def new_id(name):
        i = fnv('MagnamaloPort/remix/' + name)
        assert i not in taken, name; taken.add(i); return i

    MAG_PL = fnv('MagnamaloPort/playlist')
    tpl_seg, tpl_tr = BY[fnv('MagnamaloPort/segment0')], BY[fnv('MagnamaloPort/segment0/track0')]
    T_SEG, T_TR = fnv('MagnamaloPort/segment0'), fnv('MagnamaloPort/segment0/track0')
    PL = new_id('playlist')
    ids = {k: {'media': new_id(f'media/{k}'), 'seg': new_id(f'segment/{k}'), 'track': new_id(f'track/{k}')} for k in wems}

    new_objs = []
    for k in ('intro', 'loop'):
        I = ids[k]
        # track: one PCM source, one clip covering the whole source
        tb = bytearray(B[tpl_tr['body']:tpl_tr['end']])
        old_src = struct.unpack_from('<I', tb, 10)[0]
        assert struct.unpack_from('<I', tb, 5)[0] == VORBIS_PLUGIN and tb[9] == 0
        struct.pack_into('<I', tb, 5, PCM_PLUGIN)
        struct.pack_into('<I', tb, 14, len(wems[k]))
        assert struct.unpack_from('<I', tb, 19)[0] == 1, 'expected one clip'
        # AkTrackSrcInfo at 23: trackID, sourceID, eventID, playAt, beginTrim, endTrim, srcDuration
        assert struct.unpack_from('<I', tb, 27)[0] == old_src
        struct.pack_into('<dddd', tb, 35, 0.0, 0.0, 0.0, dur[k])
        replace_u32(tb, old_src, I['media'], expect=2)
        replace_u32(tb, T_SEG, I['seg'], expect=1)
        new_objs.append(obj_bytes(11, I['track'], bytes(tb)))
        # segment: child = our track, duration and entry/exit markers at 0 / end
        sb = bytearray(B[tpl_seg['body']:tpl_seg['end']])
        replace_u32(sb, MAG_PL, PL, expect=1)
        c = sb.find(struct.pack('<II', 1, T_TR)); assert c > 0
        struct.pack_into('<I', sb, c + 4, I['track'])
        m = c + 8 + 23 + 4                                   # meter info (23) + stinger count
        assert struct.unpack_from('<I', sb, m - 4)[0] == 0
        assert struct.unpack_from('<I', sb, m + 8)[0] == 2 and len(sb) == m + 12 + 2 * 13, 'segment tail layout'
        e0, e1 = struct.unpack_from('<I', sb, m + 12)[0], struct.unpack_from('<I', sb, m + 25)[0]
        tail = struct.pack('<dI', dur[k], 2) + struct.pack('<IdB', e0, 0.0, 0) + struct.pack('<IdB', e1, dur[k], 0)
        sb = sb[:m] + tail
        new_objs.append(obj_bytes(10, I['seg'], bytes(sb)))

    # playlist: Magnamalo's, with our 2 segments and a [intro x1, loop forever] tree
    po = BY[MAG_PL]; pb = bytearray(B[po['body']:po['end']])
    mag_segs = [fnv(f'MagnamaloPort/segment{i}') for i in range(4)]
    c = pb.find(struct.pack('<I', mag_segs[0])) - 4
    assert struct.unpack_from('<I', pb, c)[0] == 4
    kids = struct.pack('<III', 2, ids['intro']['seg'], ids['loop']['seg'])
    rest = pb[c + 20:]
    it = rest.rfind(struct.pack('<I', 5) + struct.pack('<I', 0))
    assert it > 0 and len(rest) - it - 4 == 5 * 30, 'playlist item layout'
    def item(seg, iid, nchild, rstype, loop):
        return struct.pack('<IIIIhhhIHBB', seg, iid, nchild, rstype & 0xFFFFFFFF, loop, 0, 0, 50000, 0, 1 if nchild else 0, 0)
    items = struct.pack('<I', 3) + item(0, new_id('item/root'), 2, 0, 1) \
        + item(ids['intro']['seg'], new_id('item/intro'), 0, -1, 1) + item(ids['loop']['seg'], new_id('item/loop'), 0, -1, 0)
    pb = pb[:c] + kids + rest[:it] + items
    new_objs.append(obj_bytes(13, PL, bytes(pb)))

    # switch: clone Magnamalo's state branch
    sw = BY[SWITCH]; t = wwtree.parse(B, sw)
    REMIX_STATE = new_id('state/em0152_00_1_unique_remix')
    def find_parent(node):
        for ch in node.children:
            if ch.key == MAG_STATE: return node, ch
            r = find_parent(ch)
            if r: return r
    parent, mag = find_parent(t['root'])
    clone = copy.deepcopy(mag); clone.key = REMIX_STATE
    relinked = []
    def relink(n):
        if n.audio == MAG_PL: n.audio = PL; relinked.append(1)
        for ch in n.children: relink(ch)
    relink(clone); assert relinked
    parent.children.append(clone)
    tree = wwtree.serialize(t['root'], t['n'])
    swb = bytearray(B[sw['body']:t['tree_off']]) + struct.pack('<I', len(tree)) + bytes([t['mode']]) + tree + B[t['tree_end']:sw['end']]
    co = 33; n = struct.unpack_from('<I', swb, co)[0]
    kl = list(struct.unpack_from(f'<{n}I', swb, co + 4)); assert MAG_PL in kl
    kl = sorted(kl + [PL])
    swb = swb[:co] + struct.pack(f'<I{len(kl)}I', len(kl), *kl) + swb[co + 4 + 4 * n:]

    out_objs = []
    for o in H:
        if o['id'] == SWITCH: out_objs += new_objs + [obj_bytes(12, SWITCH, bytes(swb))]
        else: out_objs.append(B[o['off']:o['end']])
    hirc = struct.pack('<I', len(out_objs)) + b''.join(out_objs)
    media = [(m['id'], B[m['abs']:m['abs'] + m['size']]) for m in wwise.didx(B)] + [(ids[k]['media'], wems[k]) for k in wems]
    media.sort()
    didx, data = bytearray(), bytearray()
    for mid, wb in media:
        data += b'\x00' * (-len(data) % 16)
        didx += struct.pack('<III', mid, len(data), len(wb)); data += wb
    ch = wwise.chunks(B)
    def chunk(tag, payload): return tag + struct.pack('<I', len(payload)) + payload
    for tag in ch: assert tag in ('BKHD', 'DIDX', 'DATA', 'HIRC'), tag
    out = B[ch['BKHD'][0] - 8:ch['BKHD'][0] + ch['BKHD'][1]] + chunk(b'DIDX', bytes(didx)) + chunk(b'DATA', bytes(data)) + chunk(b'HIRC', hirc)
    open(out_path, 'wb').write(out)

    V = wwise.hirc(out); VBY = {o['id']: o for o in V}
    vt = wwtree.parse(out, VBY[SWITCH])
    leaves = {a for _, a in wwtree.paths(vt['root'], vt['n'])}
    assert PL in leaves and MAG_PL in leaves and len(V) == len(H) + len(new_objs)
    vm = {m['id']: out[m['abs']:m['abs'] + m['size']] for m in wwise.didx(out)}
    assert all(vm[ids[k]['media']] == wems[k] for k in wems)
    info = {'remix_state': REMIX_STATE, 'playlist': PL, 'intro_ms': dur['intro'], 'loop_ms': dur['loop'],
            'bytes': len(out), 'bytes_before': len(B)}
    print(json.dumps(info, indent=1))

if __name__ == '__main__':
    main(*sys.argv[1:4])
