"""Merge other monster mods' additions to bgm_resident_ev.sbnk into ours.

Every mod that adds a battle theme ships a whole copy of bgm_resident_ev.sbnk, so only one survives (loose files
beat paks; among paks, the last loaded). This takes OUR bank (vanilla + Zinogre + Magnamalo + remix) and, for
each extra bank, adds:
  - every HIRC object it has that ours doesn't (its theme's playlist / segments / tracks / states)
  - every embedded media it has that ours doesn't
  - every decision path of the battle music switch (224923306) that ours doesn't have, and its new children
Objects present in both must be byte-identical (checked), except the switch itself.

Usage: merge_bgm_banks.py OURS_SBNK OUT_SBNK EXTRA_SBNK [EXTRA_SBNK ...]
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, struct, json
sys.path.insert(0, f'{SCRIPT_DIR}')
import wwise, wwtree

SWITCH = 224923306
CHILD_OFF = 33          # u32 count + u32 child ids, in the switch body (as in build_remix_bank.py)

def objs(B):
    return {o['id']: o for o in wwise.hirc(B)}

def children(B, o):
    n = struct.unpack_from('<I', B, o['body'] + CHILD_OFF)[0]
    return list(struct.unpack_from(f'<{n}I', B, o['body'] + CHILD_OFF + 4))

def insert_path(root, path, audio, weight, prob):
    node = root
    for depth, key in enumerate(path[1:], 1):
        nxt = next((c for c in node.children if c.key == key), None)
        if nxt is None:
            last = depth == len(path) - 1
            nxt = wwtree.Node(key, audio if last else None, weight, prob)
            node.children.append(nxt)
        node = nxt
    return node

def main(ours_path, out_path, *extras):
    B = open(ours_path, 'rb').read()
    H = wwise.hirc(B); BY = {o['id']: o for o in H}
    sw = BY[SWITCH]; t = wwtree.parse(B, sw)
    have_paths = {p: a for p, a in wwtree.paths(t['root'], t['n'])}
    kids = set(children(B, sw))
    new_objs, new_media, report = [], {}, {}
    media_have = {m['id'] for m in wwise.didx(B)}
    for ep in extras:
        E = open(ep, 'rb').read(); EH = wwise.hirc(E); EBY = {o['id']: o for o in EH}
        et = wwtree.parse(E, EBY[SWITCH])
        assert et['groups'] == t['groups'] and et['n'] == t['n'], 'switch arguments differ'
        # shared objects must match (besides the switch)
        for i in set(EBY) & set(BY):
            if i == SWITCH: continue
            a, b = BY[i], EBY[i]
            assert B[a['body']:a['end']] == E[b['body']:b['end']], f'object {i} differs in {ep}'
        added = [o for o in EH if o['id'] not in BY and o['id'] not in {x[0] for x in new_objs}]
        new_objs += [(o['id'], E[o['off']:o['end']]) for o in added]
        # leaf weights/probs: pull them from the extra tree
        leaf_meta = {}
        def walk(node, prefix=()):
            p = prefix + (node.key,)
            if node.audio is not None: leaf_meta[p] = (node.weight, node.prob)
            for c in node.children: walk(c, p)
        walk(et['root'])
        npaths = 0
        for p, a in wwtree.paths(et['root'], et['n']):
            if p in have_paths:
                assert have_paths[p] == a, f'path {p} plays {a} in {ep} but {have_paths[p]} in ours'
                continue
            w, pr = leaf_meta[p]
            insert_path(t['root'], p, a, w, pr); have_paths[p] = a; npaths += 1
        ekids = set(children(E, EBY[SWITCH]))
        nk = ekids - kids; kids |= ekids
        for m in wwise.didx(E):
            if m['id'] not in media_have and m['id'] not in new_media:
                new_media[m['id']] = E[m['abs']:m['abs'] + m['size']]
        report[ep] = {'objects': len(added), 'paths': npaths, 'switch_children': len(nk)}
    tree = wwtree.serialize(t['root'], t['n'])
    swb = bytearray(B[sw['body']:t['tree_off']]) + struct.pack('<I', len(tree)) + bytes([t['mode']]) + tree + B[t['tree_end']:sw['end']]
    n0 = struct.unpack_from('<I', swb, CHILD_OFF)[0]
    kl = sorted(kids)
    swb = swb[:CHILD_OFF] + struct.pack(f'<I{len(kl)}I', len(kl), *kl) + swb[CHILD_OFF + 4 + 4 * n0:]
    out_objs = []
    for o in H:
        if o['id'] == SWITCH:
            out_objs += [b for _, b in new_objs]
            out_objs.append(struct.pack('<BII', 12, len(swb) + 4, SWITCH) + bytes(swb))
        else:
            out_objs.append(B[o['off']:o['end']])
    hirc = struct.pack('<I', len(out_objs)) + b''.join(out_objs)
    media = [(m['id'], B[m['abs']:m['abs'] + m['size']]) for m in wwise.didx(B)] + list(new_media.items())
    media.sort()
    didx, data = bytearray(), bytearray()
    for mid, wb in media:
        data += b'\x00' * (-len(data) % 16)
        didx += struct.pack('<III', mid, len(data), len(wb)); data += wb
    ch = wwise.chunks(B)
    for tag in ch: assert tag in ('BKHD', 'DIDX', 'DATA', 'HIRC'), tag
    def chunk(tag, payload): return tag + struct.pack('<I', len(payload)) + payload
    out = B[ch['BKHD'][0] - 8:ch['BKHD'][0] + ch['BKHD'][1]] + chunk(b'DIDX', bytes(didx)) + chunk(b'DATA', bytes(data)) + chunk(b'HIRC', hirc)
    open(out_path, 'wb').write(out)
    # verify: every path of every input is present with the same target; every input object is present unchanged
    V = wwise.hirc(out); VBY = {o['id']: o for o in V}
    vpaths = {p: a for p, a in wwtree.paths(wwtree.parse(out, VBY[SWITCH])['root'], t['n'])}
    for src in (ours_path,) + extras:
        S = open(src, 'rb').read(); SBY = objs(S)
        for p, a in wwtree.paths(wwtree.parse(S, SBY[SWITCH])['root'], t['n']):
            assert vpaths.get(p) == a, (src, p)
        for i, o in SBY.items():
            if i == SWITCH: continue
            assert out[VBY[i]['body']:VBY[i]['end']] == S[o['body']:o['end']], (src, i)
        vm = {m['id']: out[m['abs']:m['abs'] + m['size']] for m in wwise.didx(out)}
        for m in wwise.didx(S):
            assert vm[m['id']] == S[m['abs']:m['abs'] + m['size']], (src, m['id'])
    print(json.dumps({'report': report, 'objects': len(V), 'paths': len(vpaths), 'bytes': len(out)}, indent=1))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], *sys.argv[3:])
