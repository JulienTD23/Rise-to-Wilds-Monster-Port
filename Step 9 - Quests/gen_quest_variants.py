"""Quests 10190-10192 (Cliffs, Basin, Dragon Capital) as variants of 10189 (gen_registration.py).

  python gen_quest_variants.py [QUEST_DIR] [VARIANTS_JSON]
  python gen_quest_variants.py --extract QUEST_DIR VARIANTS_JSON     (record existing variants as overrides)

Each variant is 10189 with every "10189" renumbered (mission ID, message GUIDs and names, ext.json quest GUID) and
a list of field overrides: stage and field IDs, the area (AreaNo 255 + SetAreaNo, i.e. spawn in a numbered area of
an open stage), the arena's sub-boss layout and route (no other large monsters), world time and weather, and the
title and description text in every language. The overrides live in quest_variants.json, one
[path, value] list per quest, path = list of keys / indices from the quest's root.
Made in 0.12.82 (10190) and the following builds; they inherit 10189's slay setting (0.12.105).
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, json, copy

HERE = os.path.dirname(os.path.abspath(__file__))
QDIR = f'{PORT_ROOT}/out/MagnamaloPort/reframework/plugins/PermanentEventQuest/MagnamaloPort'
VARIANTS = os.path.join(HERE, 'quest_variants.json')
BASE = 10189


def renum(obj, q):
    return json.loads(json.dumps(obj, ensure_ascii=False).replace(str(BASE), str(q)))


def walk(o, p=()):
    if isinstance(o, dict):
        for k, v in o.items(): yield from walk(v, p + (k,))
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from walk(v, p + (i,))
    else:
        yield p, o


def setp(o, path, v):
    for k in path[:-1]: o = o[k]
    o[path[-1]] = v


def load(d, q, kind):
    return json.load(open(os.path.join(d, f'{q}.{kind}.json'), encoding='utf-8'))


def extract(d, dst):
    base = load(d, BASE, 'raw'); out = {}
    for q in (10190, 10191, 10192):
        b = dict(walk(renum(base, q))); a = load(d, q, 'raw')
        assert set(dict(walk(a))) == set(b), f'{q}: structure differs from {BASE}'
        out[str(q)] = [[list(k), v] for k, v in walk(a) if b[k] != v]
    json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print({q: len(v) for q, v in out.items()}, 'overrides ->', dst)


def build(d, src):
    base_raw, base_ext = load(d, BASE, 'raw'), load(d, BASE, 'ext')
    for q, ov in json.load(open(src, encoding='utf-8')).items():
        raw, ext = renum(base_raw, int(q)), renum(base_ext, int(q))
        for path, v in ov: setp(raw, path, v)
        for kind, obj in (('raw', raw), ('ext', ext)):
            json.dump(obj, open(os.path.join(d, f'{q}.{kind}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        print(q, len(ov), 'overrides')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--extract']:
        extract(*sys.argv[2:4])
    else:
        build(sys.argv[1] if len(sys.argv) > 1 else QDIR, sys.argv[2] if len(sys.argv) > 2 else VARIANTS)
