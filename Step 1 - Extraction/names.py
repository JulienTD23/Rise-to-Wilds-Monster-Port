"""Recover pak entry names by hashing candidate paths harvested from the pak's own files."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, re, json, collections
sys.path.insert(0, f'{SCRIPT_DIR}')
import pak, mmh3

def h(s):
    return mmh3.hash(s.encode('utf-16-le'), 0xFFFFFFFF, signed=False)

def path_hash(p):
    return (h(p.upper()) << 32) | h(p.lower())

pakpath, extra_dirs = sys.argv[1], sys.argv[2:]
f, hdr, es = pak.read_pak(pakpath)
want = {e['hash']: e for e in es}

# harvest UTF-16 and ASCII strings that look like resource paths
rx16 = re.compile(rb'((?:[\x20-\x7e]\x00){6,})')
rx8 = re.compile(rb'([\x20-\x7e]{6,})')
cands = set()
blobs = {}
for e in es:
    d = pak.data(f, e)
    blobs[e['hash']] = d
    for m in rx16.findall(d):
        s = m.decode('utf-16-le')
        if '/' in s or '.' in s:
            cands.add(s)
    for m in rx8.findall(d):
        s = m.decode('ascii')
        if '/' in s:
            cands.add(s)
for d in extra_dirs:
    for line in open(d, encoding='utf-8', errors='ignore'):
        cands.add(line.strip())

paths = set()
for s in cands:
    s = s.strip().replace('\\', '/')
    s = re.sub(r'^@', '', s)
    if s.lower().startswith('natives/'):
        s = s.split('/', 2)[2] if s.count('/') >= 2 else s
    paths.add(s)

# version suffix by extension, discovered by brute force on each extension
found = {}
exts = collections.Counter()
for p in paths:
    m = re.search(r'\.([A-Za-z0-9_]+)$', p)
    if m: exts[m.group(1).lower()] += 1

def try_path(p, versions):
    for v in versions:
        full = f'natives/STM/{p}.{v}' if v is not None else f'natives/STM/{p}'
        hv = path_hash(full)
        if hv in want and hv not in found:
            found[hv] = full
            return v
    return None

known = collections.defaultdict(list)
brute = list(range(0, 1200)) + [241111606, 241106027, 2109108288, 5571972, 250604100, 250707800, 251111100]
for p in sorted(paths):
    m = re.search(r'\.([A-Za-z0-9_]+)$', p)
    ext = m.group(1).lower() if m else ''
    v = try_path(p, known[ext] + [x for x in brute if x not in known[ext]] + [None])
    if v is not None and v not in known[ext]:
        known[ext].insert(0, v)

json.dump({'found': {str(k): v for k, v in found.items()}, 'versions': known}, open(f'{PORT_ROOT}/pak_names.json', 'w'), indent=1)
print('candidates', len(paths), 'resolved', len(found), 'of', len(es))
print({k: v[:3] for k, v in known.items() if v})
