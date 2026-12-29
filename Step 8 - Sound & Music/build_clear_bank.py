"""Add Rise's 'Quest Complete' as a quest-clear theme to bgm_resident_ev.sbnk (0.12.83).

Wilds' result music: switch 681592840 (result / ... ) -> the clear branches end in switches 84210930 (9 states) and
746284189 (2 states) on state group 2478370159, which the game sets from the quest's clear-BGM type
(app.snd_user_data.SoundMusicQuestActionListData._QuestClearTypeStateList: _QuestClearType -> SoundStateInfo).
Each state there leads to a 2-segment playlist: intro once, then a loop forever.

This adds:
  media  : intro (PCM, 0 .. L0) and loop (PCM, L0 .. L0+P, with a baked 20 ms crossfade into L0 at its end)
  objects: 2 tracks + 2 segments (Magnamalo's embedded track/segment as templates, like build_remix_bank.py) and
           1 playlist (cloned from vanilla clear playlist 105750905, so it keeps the result music's routing)
  states : CLEAR_STATE under group 2478370159 in both clear switches -> the new playlist
The runtime points the clear-type entry of the Magnamalo quests at CLEAR_STATE while a Magnamalo is in the quest.

Usage: build_clear_bank.py IN_SBNK WAV(44.1 kHz stereo s16) OUT_SBNK
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, struct, json, wave
import numpy as np
sys.path.insert(0, f'{SCRIPT_DIR}')
import wwise, wwtree
from build_music_bank import fnv, obj_bytes, replace_u32, children_of

CLEAR_GROUP = 2478370159
# each clear switch gets its own playlist (+ segments, tracks): a Wwise node has exactly one parent, and 0.12.83's
# single playlist under both switches made the whole resident bank fail to load (no title / hub music). The two sets
# share the same two media.
SW_TPL = {84210930: 105750905, 746284189: 321173316}     # switch -> vanilla clear playlist used as the template
SWITCHES = tuple(SW_TPL)
L0_S, PERIOD = 2.0, 3503745             # loop start (2.0 s) and repeat period (79.450 s) at 44.1 kHz
XFADE = 882                             # 20 ms
PCM_PLUGIN, VORBIS_PLUGIN = 0x00010001, 0x00040001

def pcm_wem(frames, rate):
    data = frames.astype('<i2').tobytes()
    fmt = struct.pack('<HHIIHHHHI', 0xFFFE, 2, rate, rate * 4, 4, 16, 6, 0, 0x00003102)
    body = b'WAVE' + b'fmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(data)) + data
    return b'RIFF' + struct.pack('<I', len(body)) + body

def find_children(body, kids):
    """Offset of the u32 count + sorted child ids list of a music container."""
    k = sorted(kids)
    pat = struct.pack(f'<I{len(k)}I', len(k), *k)
    i = body.find(pat)
    assert i >= 0 and body.find(pat, i + 1) < 0, 'children list not found uniquely'
    return i, len(k)

def main(in_path, wav_path, out_path):
    w = wave.open(wav_path); rate = w.getframerate()
    assert rate == 44100 and w.getnchannels() == 2 and w.getsampwidth() == 2
    x = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').reshape(-1, 2).astype(np.float64)
    L0 = int(L0_S * rate); L1 = L0 + PERIOD
    intro = x[:L0].copy()
    loop = x[L0:L1].copy()
    a = np.linspace(0, 1, XFADE, endpoint=False)[:, None]
    loop[-XFADE:] = x[L1 - XFADE:L1] * (1 - a) + x[L0 - XFADE:L0] * a
    intro, loop = np.clip(np.round(intro), -32768, 32767), np.clip(np.round(loop), -32768, 32767)
    wems = {'intro': pcm_wem(intro, rate), 'loop': pcm_wem(loop, rate)}
    dur = {'intro': len(intro) * 1000.0 / rate, 'loop': len(loop) * 1000.0 / rate}

    B = open(in_path, 'rb').read()
    H = wwise.hirc(B); BY = {o['id']: o for o in H}
    taken = set(BY) | {m['id'] for m in wwise.didx(B)}
    def new_id(name):
        i = fnv('MagnamaloPort/clear/' + name)
        assert i not in taken, name; taken.add(i); return i

    MAG_PL = fnv('MagnamaloPort/playlist')
    T_SEG, T_TR = fnv('MagnamaloPort/segment0'), fnv('MagnamaloPort/segment0/track0')
    tpl_seg, tpl_tr = BY[T_SEG], BY[T_TR]
    CLEAR_STATE = new_id('state/quest_complete_rise')
    media_ids = {k: new_id(f'media/{k}') for k in wems}
    new_objs, pls, after = [], {}, {}
    for sid, tpl in SW_TPL.items():
      PL = new_id(f'{sid}/playlist'); pls[sid] = PL
      ids = {k: {'media': media_ids[k], 'seg': new_id(f'{sid}/segment/{k}'), 'track': new_id(f'{sid}/track/{k}')} for k in wems}
      objs = []
      for k in ('intro', 'loop'):
          I = ids[k]
          tb = bytearray(B[tpl_tr['body']:tpl_tr['end']])
          old_src = struct.unpack_from('<I', tb, 10)[0]
          assert struct.unpack_from('<I', tb, 5)[0] == VORBIS_PLUGIN and tb[9] == 0
          struct.pack_into('<I', tb, 5, PCM_PLUGIN)
          struct.pack_into('<I', tb, 14, len(wems[k]))
          assert struct.unpack_from('<I', tb, 19)[0] == 1, 'expected one clip'
          assert struct.unpack_from('<I', tb, 27)[0] == old_src
          struct.pack_into('<dddd', tb, 35, 0.0, 0.0, 0.0, dur[k])
          replace_u32(tb, old_src, I['media'], expect=2)
          replace_u32(tb, T_SEG, I['seg'], expect=1)
          objs.append(obj_bytes(11, I['track'], bytes(tb)))
          sb = bytearray(B[tpl_seg['body']:tpl_seg['end']])
          replace_u32(sb, MAG_PL, PL, expect=1)
          c = sb.find(struct.pack('<II', 1, T_TR)); assert c > 0
          struct.pack_into('<I', sb, c + 4, I['track'])
          m = c + 8 + 23 + 4
          assert struct.unpack_from('<I', sb, m - 4)[0] == 0
          assert struct.unpack_from('<I', sb, m + 8)[0] == 2 and len(sb) == m + 12 + 2 * 13, 'segment tail layout'
          e0, e1 = struct.unpack_from('<I', sb, m + 12)[0], struct.unpack_from('<I', sb, m + 25)[0]
          tail = struct.pack('<dI', dur[k], 2) + struct.pack('<IdB', e0, 0.0, 0) + struct.pack('<IdB', e1, dur[k], 0)
          sb = sb[:m] + tail
          objs.append(obj_bytes(10, I['seg'], bytes(sb)))

      # playlist: the vanilla clear playlist with our 2 segments and the same [intro x1, loop forever] item tree
      po = BY[tpl]; pb = bytearray(B[po['body']:po['end']])
      ITEMS = 4 + 3 * 30
      assert struct.unpack_from('<I', pb, len(pb) - ITEMS)[0] == 3, 'playlist item layout'
      head = pb[:len(pb) - ITEMS]
      tpl_kids = [struct.unpack_from('<I', pb, len(pb) - ITEMS + 4 + j * 30)[0] for j in (1, 2)]   # items 1, 2: segments
      ci, n = find_children(head, tpl_kids); assert n == 2
      kids = sorted((ids['intro']['seg'], ids['loop']['seg']))
      head[ci:ci + 12] = struct.pack('<III', 2, *kids)
      for tid in tpl_kids:
          assert head.find(struct.pack('<I', tid)) < 0, 'template segment id still referenced'
      def item(seg, iid, nchild, rstype, loop, avoid, useweight):
          return struct.pack('<IIIIhhhIHBB', seg, iid, nchild, rstype & 0xFFFFFFFF, loop, 0, 0, 50000, avoid, useweight, 0)
      items = struct.pack('<I', 3) + item(0, new_id(f'{sid}/item/root'), 2, 0, 1, 1, 1) \
          + item(ids['intro']['seg'], new_id(f'{sid}/item/intro'), 0, -1, 1, 0, 0) \
          + item(ids['loop']['seg'], new_id(f'{sid}/item/loop'), 0, -1, 0, 0, 0)
      objs.append(obj_bytes(13, PL, bytes(head) + items))
      after[tpl] = objs; new_objs += objs

    # the two clear switches: a CLEAR_STATE path -> our playlist, and the playlist in their children
    new_sw = {}
    for sid in SWITCHES:
        sw = BY[sid]; t = wwtree.parse(B, sw)
        assert t['n'] == 1 and t['groups'] == (CLEAR_GROUP,), (sid, t['groups'])
        assert all(c.key != CLEAR_STATE for c in t['root'].children)
        leaves = {a for _, a in wwtree.paths(t['root'], t['n'])}
        PL = pls[sid]
        t['root'].children.append(wwtree.Node(CLEAR_STATE, PL))
        tree = wwtree.serialize(t['root'], t['n'])
        tree_end = t['tree_off'] + 5 + t['count'] * 12
        swb = bytearray(B[sw['body']:t['tree_off']]) + struct.pack('<I', len(tree)) + bytes([t['mode']]) + tree + B[tree_end:sw['end']]
        ci, n = find_children(swb[:t['tree_off'] - sw['body']], leaves)
        kl = sorted(list(struct.unpack_from(f'<{n}I', swb, ci + 4)) + [PL])
        swb = swb[:ci] + struct.pack(f'<I{len(kl)}I', len(kl), *kl) + swb[ci + 4 + 4 * n:]
        new_sw[sid] = obj_bytes(12, sid, bytes(swb))

    out_objs = []
    for o in H:
        if o['id'] in after: out_objs += [B[o['off']:o['end']]] + after[o['id']]
        elif o['id'] in new_sw: out_objs.append(new_sw[o['id']])
        else: out_objs.append(B[o['off']:o['end']])
    hirc = struct.pack('<I', len(out_objs)) + b''.join(out_objs)
    media = [(m['id'], B[m['abs']:m['abs'] + m['size']]) for m in wwise.didx(B)] + [(media_ids[k], wems[k]) for k in wems]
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

    # verify: every old object unchanged except the two switches; new paths resolve; media intact
    V = wwise.hirc(out); VBY = {o['id']: o for o in V}
    assert len(V) == len(H) + len(new_objs)
    for o in H:
        if o['id'] not in new_sw:
            assert out[VBY[o['id']]['off']:VBY[o['id']]['end']] == B[o['off']:o['end']], o['id']
    for sid in SWITCHES:
        vt = wwtree.parse(out, VBY[sid]); old = wwtree.parse(B, BY[sid])
        got = dict(wwtree.paths(vt['root'], vt['n'])); want = dict(wwtree.paths(old['root'], old['n']))
        want[(0, CLEAR_STATE)] = pls[sid]
        assert got == want, sid
    vm = {m['id']: out[m['abs']:m['abs'] + m['size']] for m in wwise.didx(out)}
    assert all(vm[media_ids[k]] == wems[k] for k in wems)
    # one parent per node: no switch leaf under two switches; every music node in at most one container's children
    owners = {}
    for o in V:
        if o['type'] in (10, 12, 13):
            kinds = {10: (11,), 12: (10, 12, 13), 13: (10,)}[o['type']]
            if o['type'] == 12:
                try: kids = {a for _, a in wwtree.paths(wwtree.parse(out, o)['root'], wwtree.parse(out, o)['n'])}
                except ValueError: continue
            else:
                kids = set(children_of(out, VBY, o, kinds))
            for k in kids: owners.setdefault(k, set()).add(o['id'])
    shared = {k: v for k, v in owners.items() if len(v) > 1}
    old_shared = {}
    for o in H:
        if o['type'] in (10, 12, 13):
            kinds = {10: (11,), 12: (10, 12, 13), 13: (10,)}[o['type']]
            if o['type'] == 12:
                try: kids = {a for _, a in wwtree.paths(wwtree.parse(B, o)['root'], wwtree.parse(B, o)['n'])}
                except ValueError: continue
            else:
                kids = set(children_of(B, BY, o, kinds))
            for k in kids: old_shared.setdefault(k, set()).add(o['id'])
    old_shared = {k for k, v in old_shared.items() if len(v) > 1}
    assert set(shared) <= old_shared, {k: shared[k] for k in set(shared) - old_shared}
    assert all(vm[m['id']] == B[m['abs']:m['abs'] + m['size']] for m in wwise.didx(B))
    print(json.dumps({'clear_group': CLEAR_GROUP, 'clear_state': CLEAR_STATE, 'playlists': pls, 'intro_ms': dur['intro'],
                      'loop_ms': dur['loop'], 'bytes': len(out), 'bytes_before': len(B)}, indent=1))

if __name__ == '__main__':
    main(*sys.argv[1:4])
