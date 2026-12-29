"""Collect Rise sound trigger keys from Magnamalo's motions and resolve them through the WEL event lists.
Writes out/rise_sound_triggers.json: {motlist: {motion_id: [[frame, trigger, track, culling_type], ...]}}
and out/rise_wel.json: {trigger: {"event": id, "joint": hash, "bank": name}}."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, glob, json, struct
sys.path.insert(0, f'{SCRIPT_DIR}')
from reasy_env import read_file

RISE = f'{PORT_ROOT}/input/rise/natives/STM'
TRACKS = ('snow.wwise.SoundTriggerTracks', 'snow.wwise.SoundCullingTriggerTracks', 'snow.wwise.SoundBakeTriggerTracks')

def walk(node, out):
    if node.name in TRACKS:
        keys, ctype = [], None
        for p in node.properties:
            if p.name == '_TriggerId': keys = [(k.frame, k.value) for k in p.keys]
            if p.name == '_Type' and p.keys: ctype = p.keys[0].value
        for f, v in keys:
            out.append([f, v, node.name.split('.')[-1], ctype])
    for c in node.children: walk(c, out)

def motions():
    res = {}
    for p in sorted(glob.glob(f'{RISE}/enemy/em089/00/mot/em089_00_*.motlist.528')):
        key = os.path.basename(p).split('.')[0].replace('em089_00_', '')
        ml = read_file(open(p, 'rb').read()); per = {}
        for e in ml.entries:
            m = e.item
            if type(m).__name__ != 'Motion': continue
            out = []
            for s in m.sequences:
                if s.category != 1 or s.clip is None: continue
                for r in s.clip.roots: walk(r, out)
            if out: per[e.motion_id] = sorted(out, key=lambda x: x[0])
        res[key] = per
    return res

def wel():
    res = {}
    for p in sorted(glob.glob(f'{RISE}/Sound/Asset/Em/Em089/EventList/em089_00_*.wel.11')):
        b = open(p, 'rb').read()
        bank = b[:0x200].decode('utf-16-le', 'ignore').split('\x00')[0].split('/')[-1].replace('.bnk', '')
        n = struct.unpack_from('<I', b, 0x200)[0]
        for k in range(n):
            t, ev, joint = struct.unpack_from('<III', b, 0x204 + k * 0x3e)
            res[t] = {'event': ev, 'joint': joint, 'bank': bank}
    return res

if __name__ == '__main__':
    M = motions(); W = wel()
    json.dump(M, open(f'{PORT_ROOT}/out/rise_sound_triggers.json', 'w'))
    json.dump({str(k): v for k, v in W.items()}, open(f'{PORT_ROOT}/out/rise_wel.json', 'w'))
    used = {k[1] for per in M.values() for keys in per.values() for k in keys}
    print('motions with sound', sum(len(v) for v in M.values()), 'keys', sum(len(k) for v in M.values() for k in v.values()),
          'distinct triggers', len(used), 'resolved', len(used & set(W)), 'wel entries', len(W))
    import collections
    print('by bank', collections.Counter(W[t]['bank'] for t in used if t in W))
    print('unresolved sample', list(used - set(W))[:10])
