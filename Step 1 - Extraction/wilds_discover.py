#!/usr/bin/env python3
"""
wilds_discover.py - find and extract monster (emXXXX) files from RE Engine paks that have NO file list
(for example the MH Wilds beta / demo builds), using the retail file list as a template.

Needs wilds_extract.py next to it (same folder), Python 3.9+, `pip install zstandard`.
Strongly recommended for speed: `pip install mmh3` (falls back to a slower pure-Python hash without it).

How it finds names, since a pak only stores a hash of each path:
  1. Every path in the retail list (MHWs_STM_Release.list) is hashed and looked up in the beta paks.
  2. Every retail path that contains a monster id (em0152, Em0152_00, .../em0152/00/...) becomes a template
     ("natives/stm/gamedesign/enemy/{EM}/{S0}/..."). The most common templates are tried for every id
     em0000-em9999 to find which monsters exist in the beta, including ids the retail game never had.
  3. For those monsters, every template is tried with sub ids 00-19 and with each file-format version the
     retail list knows for that extension.
  4. The extracted files are scanned for the resource paths they reference (meshes, textures, effects,
     motions, prefabs, user files...). Each one is tried with natives/stm/ and natives/stm/streaming/ and the
     known versions, and whatever is in a pak is extracted and scanned in turn (--rounds deep).
  Files that no template or reference names can't be recovered (only their hashes are known); --dump-unknown
  writes those of the paks you choose to _unknown/ under their hash, with an extension guessed from the
  file's magic.

Usage
  1) See which monsters are in the beta (no extraction):
     python wilds_discover.py --game "D:\\SteamLibrary\\steamapps\\common\\MH Wilds Beta" ^
                              --list MHWs_STM_Release.list --scan-only

  2) Extract every monster found (or pick some with --em, repeatable):
     python wilds_discover.py --game "D:\\...\\MH Wilds Beta" --list MHWs_STM_Release.list ^
                              --out Beta_EMs --rounds 4 --zip
     python wilds_discover.py --game "..." --list MHWs_STM_Release.list --out Beta_Teostra --em em0040 --zip

  Options
    --em emXXXX     only these monsters (repeatable; default: every monster found in the beta)
    --new-only      only monsters whose id is not in the retail list
    --rounds N      rounds of reference following (default 3)
    --subs N        try sub ids 00..N-1 (default 20)
    --scan-only     only report which monsters are present and how many files were named
    --dump-unknown  also write every unnamed entry of the beta paks to _unknown/ (can be large)
    --zip           also pack the output folder into <out>.zip

  Always writes <out>/_discovered.list (every beta path that was named, for use with wilds_extract.py or
  ree-pak-cli) and <out>/_discover_report.txt.
"""
import argparse
import collections
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import wilds_extract as wx
except ImportError:
    sys.exit('wilds_discover.py needs wilds_extract.py in the same folder.')

try:
    import mmh3

    def h32(s):
        return mmh3.hash(s.encode('utf-16-le'), 0xFFFFFFFF, signed=False)
    FAST = True
except ImportError:
    def h32(s):
        return wx._murmur3_32(s.encode('utf-16-le'), 0xFFFFFFFF)
    FAST = False


def full_hash(p):
    return (h32(p.upper()) << 32) | h32(p.lower())


EM_RX = re.compile(r'em\d{4}', re.I)
SUB_RX = re.compile(r'(\{EM\})([_/])(\d{2})(?=[_/.])')
VER_RX = re.compile(r'^(.*?)(\.[A-Za-z0-9_]+)\.(\d+)$')


class Index:
    """All entry hashes of the beta paks: lower-32 set for a fast first test, full hash -> newest pak."""

    def __init__(self, paks):
        self.owner = {}
        for pak in paks:                       # oldest first, so newer paks overwrite
            for hh in pak.entries:
                self.owner[hh] = pak
        self.low = {hh & 0xFFFFFFFF for hh in self.owner}

    def test(self, path):
        lo = h32(path.lower())
        if lo not in self.low:
            return None
        hh = (h32(path.upper()) << 32) | lo
        return hh if hh in self.owner else None


def load_list(path):
    return [l.strip().replace('\\', '/') for l in open(path, encoding='utf-8-sig') if l.strip()]


def build_templates(names):
    """Retail paths with exactly one monster id -> lower-case templates; also the versions seen per extension."""
    tmpl_ems = collections.defaultdict(set)
    versions = collections.defaultdict(set)
    for p in names:
        m = VER_RX.match(p)
        if m:
            versions[m.group(2).lower()].add(m.group(3))
        ems = {x.lower() for x in EM_RX.findall(p)}
        if len(ems) != 1:
            continue
        em = ems.pop()
        t = EM_RX.sub('{EM}', p.lower())
        # each distinct sub value becomes its own variable: .../{EM}/{S0}/{EM}_{S1}/{EM}_{S1}.motlist
        slots = {}

        def sub_var(mm):
            k = slots.setdefault(mm.group(3), len(slots))
            return mm.group(1) + mm.group(2) + '{S%d}' % k
        t = SUB_RX.sub(sub_var, t)
        tmpl_ems[t].add(em)
    return tmpl_ems, versions


def version_variants(path, versions):
    m = VER_RX.match(path)
    if not m:
        return [path]
    out = [path]
    for v in versions.get(m.group(2).lower(), ()):
        q = m.group(1) + m.group(2) + '.' + v
        if q != path:
            out.append(q)
    return out


def fill(t, em, subs):
    t = t.replace('{EM}', em)
    for i, v in enumerate(subs):
        t = t.replace('{S%d}' % i, v)
    return t


def n_slots(t):
    n = 0
    while '{S%d}' % n in t:
        n += 1
    return n


def sub_fills(t, subs):
    """Values to try for a template's sub slots: every pair for up to two slots, else all slots equal."""
    import itertools
    k = n_slots(t)
    if k == 0:
        return [()]
    if k <= 2:
        return list(itertools.product(subs, repeat=k))
    return [(v,) * k for v in subs]


def discover_ems(idx, tmpl_ems, probes=80):
    """Try the most widespread templates (sub 00) for every id em0000-em9999."""
    common = sorted(tmpl_ems, key=lambda t: -len(tmpl_ems[t]))[:probes]
    hits = collections.Counter()
    t0 = time.time()
    for n in range(10000):
        em = f'em{n:04d}'
        for t in common:
            if idx.test(fill(t, em, ('00',) * n_slots(t))):
                hits[em] += 1
        if n % 1000 == 999:
            print(f'   ids up to {em}: {len(hits)} monsters so far ({time.time() - t0:.0f}s)')
    return hits


REF_RX = re.compile(r'(?:[A-Za-z0-9_\-]+/){2,}[A-Za-z0-9_\-.]+')


def refs_in(data):
    found = set()
    for text in (data.decode('utf-16-le', 'ignore'), data[1:].decode('utf-16-le', 'ignore'), data.decode('latin-1')):
        for m in REF_RX.finditer(text):
            r = m.group(0).strip('/').lower()
            found.add(r)
            # a stray character glued to the front ("rart/model/...") or a longer prefix: also try the path from
            # each of its first few folders on
            parts = r.split('/')
            for k in range(1, min(4, len(parts) - 2)):
                found.add('/'.join(parts[k:]))
            if parts[0][1:] in ('art', 'gamedesign', 'sound', 'motion', 'gui', 'environment', 'stm', 'natives'):
                found.add('/'.join([parts[0][1:]] + parts[1:]))
    return found


def ref_candidates(ref, versions):
    """A referenced path (usually without natives/stm/ and without the version) -> full path guesses."""
    ref = ref.lower()
    if ref.startswith('natives/'):
        bases = [ref]
    else:
        ref = re.sub(r'^(stm/)?', '', ref)
        bases = ['natives/stm/' + ref, 'natives/stm/streaming/' + ref]
    out = []
    for b in bases:
        if VER_RX.match(b) and b.rsplit('.', 1)[1].isdigit():
            out.extend(version_variants(b, versions))
            continue
        ext = '.' + b.rsplit('.', 1)[1] if '.' in b.rsplit('/', 1)[-1] else ''
        for v in versions.get(ext, ()):
            out.append(f'{b}.{v}')
    return out


MAGIC_EXT = {b'MESH': 'mesh', b'MDF\0': 'mdf2', b'TEX\0': 'tex', b'USR\0': 'user', b'PFB\0': 'pfb',
             b'RCOL': 'rcol', b'mlst': 'motlist', b'mbnk': 'motbank', b'mfs2': 'motfsm2', b'BHVT': 'bhvt',
             b'efxr': 'efx', b'CHN2': 'chain2', b'BKHD': 'bnk', b'AKPK': 'pck', b'SCN\0': 'scn',
             b'RIFF': 'wem', b'GUI\0': 'gui', b'mot\0': 'mot', b'CLIP': 'clip', b'uvar': 'uvar',
             b'DDS ': 'dds', b'RSZ\0': 'rsz'}


def guess_ext(data):
    head = data[:16]
    for mg, ext in MAGIC_EXT.items():
        if mg in head:
            return ext
    return 'bin'


def main():
    ap = argparse.ArgumentParser(description='Name and extract monster files from paks with no file list.')
    ap.add_argument('--game', required=True, help='folder with the beta/demo .pak files')
    ap.add_argument('--list', required=True, help='retail list to use as a template (MHWs_STM_Release.list)')
    ap.add_argument('--out', default='Beta_EMs')
    ap.add_argument('--em', action='append', default=[], help='only these monster ids (repeatable)')
    ap.add_argument('--new-only', action='store_true', help='only ids the retail list does not have')
    ap.add_argument('--rounds', type=int, default=3)
    ap.add_argument('--subs', type=int, default=20)
    ap.add_argument('--scan-only', action='store_true')
    ap.add_argument('--dump-unknown', action='store_true')
    ap.add_argument('--zip', action='store_true')
    a = ap.parse_args()

    if not FAST:
        print('note: mmh3 not installed, hashing in pure Python (slow). `pip install mmh3` speeds this up a lot.')
    t_all = time.time()
    retail = load_list(a.list)
    print(f'retail list: {len(retail)} paths')
    paks = []
    for p in wx.find_paks(a.game):
        try:
            paks.append(wx.Pak(p))
            pk = paks[-1]
            print(f'   {os.path.basename(p)}  v{pk.major}.{pk.minor} feature=0x{pk.feature:04x} entries={pk.count}')
        except Exception as e:
            print(f'!! {os.path.basename(p)}: {e}')
    if not paks:
        sys.exit('No readable .pak files under ' + a.game)
    idx = Index(paks)
    print(f'{len(idx.owner)} entries in the beta paks')

    named = {}                                     # full hash -> path

    def take(path):
        hh = idx.test(path)
        if hh is not None and hh not in named:
            named[hh] = path
            return True
        return False

    # 1. retail paths
    t = time.time()
    for p in retail:
        take(p)
    print(f'1) retail paths present in the beta: {len(named)} ({time.time() - t:.0f}s)')

    # 2. which monsters
    tmpl_ems, versions = build_templates(retail)
    retail_ems = set().union(*tmpl_ems.values()) if tmpl_ems else set()
    print(f'2) {len(tmpl_ems)} monster path templates from {len(retail_ems)} retail ids; probing em0000-em9999 ...')
    hits = discover_ems(idx, tmpl_ems)
    present = sorted(hits)
    print('   monsters in the beta (probe hits; * = not in the retail list):')
    for em in present:
        print(f'     {em}{" *" if em not in retail_ems else ""}  ({hits[em]} probe files)')

    targets = [e.lower() for e in a.em] or present
    if a.new_only:
        targets = [e for e in targets if e not in retail_ems]
    print(f'   working on: {", ".join(targets) or "(none)"}')

    # 3. every template for the targets
    t = time.time()
    subs = [f'{i:02d}' for i in range(a.subs)]
    before = len(named)
    for em in targets:
        n0 = len(named)
        for tp in tmpl_ems:
            for sv in sub_fills(tp, subs):
                for cand in version_variants(fill(tp, em, sv), versions):
                    take(cand)
        print(f'   {em}: {len(named) - n0} files named from templates')
    print(f'3) templates named {len(named) - before} files ({time.time() - t:.0f}s)')

    def wanted_path(p):
        pl = p.lower()
        ems = {x.lower() for x in EM_RX.findall(pl)}
        return bool(ems & set(targets))

    if a.scan_only:
        n = sum(1 for p in named.values() if wanted_path(p))
        print(f'\nscan only: {n} monster files named for {len(targets)} monsters; nothing extracted.')
        return

    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    found, errors = {}, []
    extracted = set()

    def extract_set(paths):
        by_hash = {}
        for p in paths:
            hh = full_hash(p)
            if hh in idx.owner and p not in found:
                by_hash[hh] = p
        if by_hash:
            wx.extract(paks, by_hash, out, found, errors)
        return [p for p in by_hash.values() if p in found]

    first = [p for p in named.values() if wanted_path(p)]
    print(f'\n4) extracting {len(first)} monster files')
    new = extract_set(first)
    for rnd in range(a.rounds):
        refs = set()
        for p in new:
            if p in extracted:
                continue
            extracted.add(p)
            try:
                data = open(os.path.join(out, *p.split('/')), 'rb').read()
            except OSError:
                continue
            refs |= refs_in(data)
        cands = []
        for r in refs:
            for c in ref_candidates(r, versions):
                if take(c):
                    cands.append(c)
        print(f'-- reference round {rnd + 1}: {len(refs)} references, {len(cands)} new files named')
        if not cands:
            break
        new = extract_set(cands)

    if a.dump_unknown:
        udir = os.path.join(out, '_unknown')
        os.makedirs(udir, exist_ok=True)
        unk = [hh for hh in idx.owner if hh not in named]
        print(f'\n5) writing {len(unk)} unnamed entries to _unknown/')
        for i, hh in enumerate(unk):
            try:
                data = idx.owner[hh].read(hh)
            except Exception as e:
                errors.append((idx.owner[hh].path, f'#{hh:016x}', repr(e)))
                continue
            with open(os.path.join(udir, f'{hh:016x}.{guess_ext(data)}'), 'wb') as f:
                f.write(data)
            if i % 2000 == 1999:
                print(f'   {i + 1} / {len(unk)}')

    with open(os.path.join(out, '_discovered.list'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(sorted(named.values())) + '\n')
    errors = [e for e in errors if not e[1] or e[1] not in found]
    with open(os.path.join(out, '_discover_report.txt'), 'w', encoding='utf-8') as r:
        r.write(f'monsters present: {", ".join(present)}\nnew ids (not in retail): '
                f'{", ".join(e for e in present if e not in retail_ems)}\ntargets: {", ".join(targets)}\n')
        r.write(f'beta entries: {len(idx.owner)}  named: {len(named)}  extracted: {len(found)}\n\n[extracted]\n')
        for n, (src, sz) in sorted(found.items()):
            r.write(f'{sz:>10}  {src}  {n}\n')
        r.write('\n[errors]\n' + '\n'.join(f'{os.path.basename(p)} | {n} | {e}' for p, n, e in errors) + '\n')
    print(f'\nNamed {len(named)} of {len(idx.owner)} beta entries; extracted {len(found)} files to {out}')
    print(f'Errors: {len(errors)}.  Wrote _discovered.list and _discover_report.txt  ({time.time() - t_all:.0f}s)')
    if a.zip:
        import shutil
        print('Zipped to ' + shutil.make_archive(out, 'zip', out))


if __name__ == '__main__':
    main()
