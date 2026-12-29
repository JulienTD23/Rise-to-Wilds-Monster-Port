"""Extract a mod's .pak (KPKA, unencrypted entry table) with real file names.

  python pak_extract_named.py MOD.pak OUT_DIR [--list GAME.list] [--only SUBSTRING ...]

A pak stores entries by the murmur3 hashes of their path (lower-case and upper-case, UTF-16LE), not by name.
Names come from two places:
  * game file lists (REE.PAK.Tool's MHWs_STM_Release.list and REasy's resources/data/lists/MHWS_STM.list, which
    has the newer version suffixes such as .rcol.38), for entries that replace vanilla files;
  * the pak itself: every UTF-16 path string found inside its files (a prefab names its rcol, a ShellList names its
    MainParam / EffectParam, ...), tried with natives/STM/ in front and every version suffix the game list uses for
    that extension. Mod-only files are named this way, as long as some file in the pak refers to them.
Unnamed entries are written as _unnamed/<hash>.<magic>. --only keeps named entries whose path contains a substring.
Useful for reading another mod's files to learn from (only for your own study: don't redistribute them).
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import argparse, os, re, struct, zlib, collections
import mmh3, zstandard


def h(s):
    return mmh3.hash(s.encode('utf-16-le'), 0xffffffff, signed=False)


def read(path):
    f = open(path, 'rb')
    magic, major, minor, feature, count, fp = struct.unpack('<4sBBHII', f.read(16))
    assert magic == b'KPKA', magic
    if feature & 0x8:
        raise SystemExit('entry table is encrypted (feature %#x)' % feature)
    es = []
    for _ in range(count):
        hl, hu, off, csz, usz, attr, chk = struct.unpack('<IIQQQQQ', f.read(48))
        es.append(dict(hl=hl, hu=hu, off=off, csz=csz, usz=usz, attr=attr))
    return f, es


def data(f, e):
    f.seek(e['off']); raw = f.read(e['csz'])
    c = e['attr'] & 0xF
    if c == 1: return zlib.decompress(raw, -15)
    if c == 2: return zstandard.ZstdDecompressor().decompress(raw, max_output_size=e['usz'])
    return raw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pak'); ap.add_argument('out')
    ap.add_argument('--list', nargs='*', default=[f'{PORT_ROOT}/ref/ekey/REE.PAK.Tool/Projects/MHWs_STM_Release.list',
                                                  f'{PORT_ROOT}/tools/REasy/resources/data/lists/MHWS_STM.list'])
    ap.add_argument('--only', nargs='*', default=[])
    a = ap.parse_args()
    f, es = read(a.pak)
    blobs = [data(f, e) for e in es]
    want = {(e['hl'], e['hu']): i for i, e in enumerate(es)}
    names = {}
    versions = collections.defaultdict(set)          # '.user' -> {'3'}, '.rcol' -> {'38'}, ...

    def try_name(p):
        k = (h(p.lower()), h(p.upper()))
        if k in want and want[k] not in names: names[want[k]] = p

    for lst in a.list:
        if not os.path.exists(lst): continue
        for line in open(lst, encoding='utf-8', errors='ignore'):
            p = line.strip()
            if not p: continue
            m = re.search(r'(\.[A-Za-z0-9_]+)\.(\d+)((?:\.[A-Za-z0-9]+)*)$', p)
            if m: versions[m.group(1).lower()].add(m.group(2) + m.group(3))
            try_name(p)
    rx = re.compile(rb'(?:[\x20-\x7e]\x00){6,}')
    for b in blobs:
        for m in rx.finditer(b):
            s = m.group().decode('utf-16-le').lstrip('@').replace('\\', '/')
            if '/' not in s or '.' not in s.rsplit('/', 1)[-1]: continue
            base = s if s.lower().startswith('natives/') else 'natives/STM/' + s
            ext = '.' + base.rsplit('.', 1)[-1].lower()
            for v in versions.get(ext, ()) or ('',):
                try_name(base + ('.' + v if v else ''))
                try_name(base + ('.' + v + '.X64' if v and '.' not in v else ''))
    # per-monster tables named only by the monster's ID (the reward table GameDesign/Common/Enemy/EM1057_00_0.user)
    for em, sub in sorted({m.groups() for p in names.values() for m in [re.search(r'/Em(\d{4})/(\d\d)/', p)] if m}):
        for v in versions.get('.user', ()) or ('3',):
            for k in '01':
                try_name(f'natives/STM/GameDesign/Common/Enemy/EM{em}_{sub}_{k}.user.{v}')
    n = 0
    for i, b in enumerate(blobs):
        p = names.get(i)
        if p is None:
            if a.only: continue
            magic = re.sub(r'[^A-Za-z0-9]', '', b[:4].decode('latin1')) or 'bin'
            p = f'_unnamed/{es[i]["hl"]:08x}{es[i]["hu"]:08x}.{magic}'
        elif a.only and not any(s.lower() in p.lower() for s in a.only):
            continue
        dst = os.path.join(a.out, p)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(b); n += 1
    print(f'{len(es)} entries, {len(names)} named, {n} written to {a.out}')


if __name__ == '__main__':
    main()
