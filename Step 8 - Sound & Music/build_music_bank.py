"""Add Magnamalo's Rise battle theme to Wilds' resident music bank (bgm_resident_ev.sbnk).

Transforms Rise (bank v140) music objects to the layout used by kassent's working Zinogre port
(bank v145): segments/tracks keep their bodies with IDs remapped, tracks switch from streamed to
in-bank media, the playlist drops Rise's game-parameter curves and is parented to Wilds' battle
music switch. A new state value is added to that switch by cloning Zinogre's decision branch.

Usage: build_music_bank.py BASE_SBNK RISE_BNK RISE_PCK_OR_WEM OUT_SBNK [--playlist ID --wem ID --tag NAME]

With no options it adds Magnamalo's em_089 battle playlist (the original 0.12.41 IDs). --playlist / --wem pick
another Rise playlist and its streamed track; --tag prefixes every new object's name, so its IDs don't collide
with an earlier run (0.12.94: --playlist 422893167 --wem 395926582 --tag lava/ adds the Lava Caverns battle theme).
RISE_PCK_OR_WEM is the streaming .pck holding the track, or the track's own .wem.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, struct, json
sys.path.insert(0, f'{SCRIPT_DIR}')
import wwise, wwtree

SWITCH = 224923306            # Wilds battle music switch kassent extends
ZIN_STATE = 1723210828        # kassent's Zinogre unique state
ZIN_PLAYLIST = 2357991262
RISE_PLAYLIST = 376302768     # Rise em_089 battle playlist (bgm_em_priority = em_089)
RISE_WEM = 982684053

def fnv(s):
    h = 2166136261
    for c in s.lower().encode():
        h = ((h * 16777619) & 0xFFFFFFFF) ^ c
    return h

def obj_bytes(t, oid, body):
    return struct.pack('<BII', t, len(body) + 4, oid) + body

def children_of(b, by, o, kinds):
    seen = []
    for p in range(o['body'] + 4, o['end'] - 3):
        v = struct.unpack_from('<I', b, p)[0]
        if v in by and v != o['id'] and by[v]['type'] in kinds and v not in seen:
            seen.append(v)
    return seen

def replace_u32(buf, old, new, start=0, end=None, expect=None):
    end = len(buf) if end is None else end
    k, n, i = struct.pack('<I', old), 0, start
    while True:
        i = buf.find(k, i, end)
        if i < 0:
            break
        struct.pack_into('<I', buf, i, new); n += 1; i += 4
    if expect is not None:
        assert n == expect, f'{old}: replaced {n}, expected {expect}'
    return n

def rtpc_offset(body):
    """Walk a Rise (bank v140) music node's base params from the start of its body; returns (offset of the u16
    RTPC count, offset just past the RTPC block = the u32 children count). Layout: uFlags, bIsOverrideParentFX,
    uNumFx [+ bypass + 7 bytes per fx], bIsOverrideParentMetadata, uNumMetadata [+ 6 bytes each],
    bOverrideAttachmentParams, OverrideBusId, DirectParentID, byBitVector, props (u8 n, n ids, n x 4), ranged props
    (u8 n, n ids, n x 8), positioning, aux, reflections bus, advanced settings (6), state props, state groups, RTPC."""
    p = 1
    nfx = body[p + 1]; p += 2
    if nfx: p += 1 + 7 * nfx
    nmeta = body[p + 1]; p += 2
    if nmeta: p += 6 * nmeta
    p += 1 + 4 + 4 + 1
    n = body[p]; p += 1 + n + 4 * n
    n = body[p]; p += 1 + n + 8 * n
    pos = body[p]; p += 1
    assert pos == 0, f'positioning bits {pos:#x} not handled'
    aux = body[p]; p += 1
    if aux & 0x08: p += 16
    p += 4                                    # reflections aux bus
    p += 6                                    # advanced settings
    n = body[p]; p += 1 + 3 * n               # state props
    n = body[p]; p += 1
    for _ in range(n):
        ns = body[p + 5]; p += 6 + 8 * ns
    assert n == 0, 'Rise state groups on a music node: not handled'
    rp = p
    n = struct.unpack_from('<H', body, p)[0]; p += 2
    for _ in range(n):
        p += 4 + 1 + 1 + 1 + 4 + 1            # rtpc id, type, accum, param id, curve id, scaling
        size = struct.unpack_from('<H', body, p)[0]; p += 2 + 12 * size
    return rp, p


def main(base_path, rise_bnk, rise_pck, out_path, playlist=None, wem_id=None, tag=''):
    RISE_PLAYLIST = playlist or globals()['RISE_PLAYLIST']
    RISE_WEM = wem_id or globals()['RISE_WEM']
    B = open(base_path, 'rb').read()
    R = open(rise_bnk, 'rb').read()
    H = wwise.hirc(B); BY = {o['id']: o for o in H}
    RH = wwise.hirc(R); RBY = {o['id']: o for o in RH}
    taken = set(BY) | {m['id'] for m in wwise.didx(B)}
    def new_id(name):
        i = fnv('MagnamaloPort/' + tag + name)
        assert i not in taken; taken.add(i); return i

    # --- media
    P = open(rise_pck, 'rb').read()
    if P[:4] == b'RIFF':
        wem = P
    else:
        _, streams = wwise.akpk(P)
        s = next(x for x in streams if x['id'] == RISE_WEM)
        wem = P[s['off']:s['off'] + s['size']]
    assert wem[:4] == b'RIFF'
    MEDIA = new_id('media/em089_battle')

    # --- Rise objects
    rpl = RBY[RISE_PLAYLIST]
    segs = children_of(R, RBY, rpl, {10})
    tracks = {sg: children_of(R, RBY, RBY[sg], {11}) for sg in segs}
    idmap = {RISE_PLAYLIST: new_id('playlist')}
    for i, sg in enumerate(segs):
        idmap[sg] = new_id(f'segment{i}')
        for j, tr in enumerate(tracks[sg]):
            idmap[tr] = new_id(f'segment{i}/track{j}')
    rise_parent = struct.unpack_from('<I', R, rpl['body'] + 10)[0]

    new_objs = []
    for sg in segs:
        for tr in tracks[sg]:
            body = bytearray(R[RBY[tr]['body']:RBY[tr]['end']])
            assert body[9] == 1 and struct.unpack_from('<I', body, 10)[0] == RISE_WEM, 'unexpected track source block'
            body[9] = 0                                       # streamed -> media in bank
            struct.pack_into('<I', body, 10, MEDIA)
            struct.pack_into('<I', body, 14, len(wem))
            replace_u32(body, RISE_WEM, MEDIA, 15)            # clip source ids
            replace_u32(body, sg, idmap[sg], expect=1)        # parent segment
            new_objs.append(obj_bytes(11, idmap[tr], bytes(body)))
        body = bytearray(R[RBY[sg]['body']:RBY[sg]['end']])
        replace_u32(body, RISE_PLAYLIST, idmap[RISE_PLAYLIST], expect=1)
        for tr in tracks[sg]:
            replace_u32(body, tr, idmap[tr], expect=1)
        new_objs.append(obj_bytes(10, idmap[sg], bytes(body)))

    body = bytearray(R[rpl['body']:rpl['end']])
    assert struct.unpack_from('<I', body, 10)[0] == rise_parent
    struct.pack_into('<I', body, 6, 0)                        # no override output bus
    struct.pack_into('<I', body, 10, SWITCH)                  # parent: Wilds battle switch
    # drop Rise's RTPC block (its game parameters don't exist in Wilds). 0.12.96: found by walking the node's base
    # params (rtpc_offset); 0.12.94 cut at a fixed offset 41, which only fit by luck... it didn't: em_089's block
    # starts at 36 and the Lava playlist's at 31, so the Lava playlist kept half an RTPC entry, Wwise rejected the
    # whole resident bank and the title / hub / result music went silent.
    rp, cpos = rtpc_offset(body)
    assert struct.unpack_from('<I', body, cpos)[0] == len(segs) and struct.unpack_from('<I', body, cpos + 4)[0] == segs[0], \
        'base-params walk did not land on the children list'
    body = body[:rp] + b'\x00\x00' + body[cpos:]
    for sg in segs:
        replace_u32(body, sg, idmap[sg])
    # fresh playlist-item ids (u32 right after each item's segment id in the playlist tree)
    items = 0
    for sg in segs:
        k = struct.pack('<I', idmap[sg]); i = body.find(k, 43 + 4 * (len(segs) + 1))
        while i >= 0:
            struct.pack_into('<I', body, i + 4, new_id(f'playitem{items}')); items += 1
            i = body.find(k, i + 8)
    new_objs.append(obj_bytes(13, idmap[RISE_PLAYLIST], bytes(body)))

    # --- switch: decision tree + children list
    sw = BY[SWITCH]
    t = wwtree.parse(B, sw)
    STATE = new_id('state/em0152_00_1_unique')
    import copy
    level = None
    def find_parent(node):
        for c in node.children:
            if c.key == ZIN_STATE:
                return node, c
            r = find_parent(c)
            if r: return r
    parent, zin = find_parent(t['root'])
    clone = copy.deepcopy(zin); clone.key = STATE
    def relink(n):
        if n.audio == ZIN_PLAYLIST: n.audio = idmap[RISE_PLAYLIST]
        for c in n.children: relink(c)
    relink(clone)
    parent.children.append(clone)
    tree = wwtree.serialize(t['root'], t['n'])
    swb = bytearray(B[sw['body']:t['tree_off']]) + struct.pack('<I', len(tree)) + bytes([t['mode']]) + tree + B[t['tree_end']:sw['end']]
    # children list at body+33: u32 count + sorted ids
    co = 33
    n = struct.unpack_from('<I', swb, co)[0]
    kids = list(struct.unpack_from(f'<{n}I', swb, co + 4))
    assert ZIN_PLAYLIST in kids
    kids = sorted(kids + [idmap[RISE_PLAYLIST]])
    swb = swb[:co] + struct.pack(f'<I{len(kids)}I', len(kids), *kids) + swb[co + 4 + 4 * n:]
    sw_obj = obj_bytes(12, SWITCH, bytes(swb))

    # --- rebuild HIRC
    out_objs = []
    for o in H:
        if o['id'] == SWITCH:
            out_objs += new_objs + [sw_obj]
        else:
            out_objs.append(B[o['off']:o['end']])
    hirc = struct.pack('<I', len(out_objs)) + b''.join(out_objs)

    # --- media chunks
    media = [(m['id'], B[m['abs']:m['abs'] + m['size']]) for m in wwise.didx(B)] + [(MEDIA, wem)]
    media.sort()
    didx, data = bytearray(), bytearray()
    for mid, w in media:
        data += b'\x00' * (-len(data) % 16)
        didx += struct.pack('<III', mid, len(data), len(w)); data += w
    c = wwise.chunks(B)
    def chunk(tag, payload): return tag + struct.pack('<I', len(payload)) + payload
    bkhd = B[c['BKHD'][0] - 8:c['BKHD'][0] + c['BKHD'][1]]
    out = bkhd + chunk(b'DIDX', bytes(didx)) + chunk(b'DATA', bytes(data)) + chunk(b'HIRC', hirc)
    for tag in c:
        assert tag in ('BKHD', 'DIDX', 'DATA', 'HIRC'), f'unhandled chunk {tag}'
    open(out_path, 'wb').write(out)

    # --- verify by re-parsing
    V = out; VH = wwise.hirc(V); VBY = {o['id']: o for o in VH}
    vt = wwtree.parse(V, VBY[SWITCH])
    leaves = {a for _, a in wwtree.paths(vt['root'], vt['n'])}
    assert idmap[RISE_PLAYLIST] in leaves and ZIN_PLAYLIST in leaves
    assert len(VH) == len(H) + len(new_objs)
    vm = {m['id']: V[m['abs']:m['abs'] + m['size']] for m in wwise.didx(V)}
    assert vm[MEDIA] == wem
    new_ids = {idmap[RISE_PLAYLIST]} | {idmap[sg] for sg in segs}
    for nid in new_ids:                      # each new container's base params must walk to its children list
        ob = V[VBY[nid]['body']:VBY[nid]['end']]
        rp, cp = rtpc_offset(ob)
        n = struct.unpack_from('<I', ob, cp)[0]
        kids = struct.unpack_from(f'<{n}I', ob, cp + 4)
        assert all(k in VBY for k in kids) and n >= 1, f'{nid}: children list not where the walk says'
        assert struct.unpack_from('<H', ob, rp)[0] == 0
    info = {'state_id': STATE, 'media_id': MEDIA, 'playlist_id': idmap[RISE_PLAYLIST],
            'segments': len(segs), 'objects_added': len(new_objs), 'bytes': len(out),
            'tree_nodes': len(tree) // 12}
    print(json.dumps(info, indent=1))
    return info

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    for a in ('base', 'rise_bnk', 'rise_pck', 'out'): ap.add_argument(a)
    ap.add_argument('--playlist', type=int); ap.add_argument('--wem', type=int); ap.add_argument('--tag', default='')
    a = ap.parse_args()
    main(a.base, a.rise_bnk, a.rise_pck, a.out, a.playlist, a.wem, a.tag)
