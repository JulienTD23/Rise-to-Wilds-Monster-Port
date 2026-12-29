"""Rise motion-sequence filter lists -> out/rise_motseq_filters.json (for build_shells.py's M.filters).

  python rise_motseq_filters.py [OUT_JSON]        (Python 3.15 + REasy)

A Rise motion's sequence tracks carry filter bit masks (SequenceTrack.filters / invalid): bit i means "the i-th filter
of this motion". The names behind the bits are in the motion's append data: an AppendClass (name hash 1284447511)
with two arrays, the bit indices (909850620) and the filter name hashes (1811859647). An action picks a variant with
its _motSeqFilterHashKey, i.e. one of those hashes. Output: {"(bank << 12) | motion id": {"bit index": name hash}}
for every em089_00 motion that has the list. A motion can carry several such classes (89BBMMM base-game and
1369BBMMM Sunbreak variants, sometimes for its neighbour motion too); the LAST one wins, as in the shipped table
(the Sunbreak list is the one the master-rank AI's _motSeqFilterHashKey values refer to).
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, glob, os, re, json
sys.path.insert(0, f'{SCRIPT_DIR}')
from reasy_env import read_file

RISE = f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/00/mot'
FILTER_CLASS, IDX, HASH = 1284447511, 909850620, 1811859647
out = {}
for p in sorted(glob.glob(f'{RISE}/em089_00_*.motlist.528')):
    # Single-digit banks only, as in the shipped table. Banks 22 and 35 do carry lists, but no moveset program names
    # one of their filter hashes, so leaving them out changes nothing in game (checked against moveset_data.lua).
    m = re.match(r'em089_00_0(\d)\.motlist', os.path.basename(p))
    if not m: continue                         # the tree list has no sequence filters
    bank = int(m.group(1))
    for e in read_file(open(p, 'rb').read()).entries:
        mot = e.item
        if type(mot).__name__ != 'Motion' or not mot.append: continue
        for c in mot.append.classes:
            if c.name_hash != FILTER_CLASS: continue
            arr = {a.name_hash: a.value for a in c.arrays}
            if IDX in arr and HASH in arr:
                out[str((bank << 12) | e.motion_id)] = {str(i): h for i, h in zip(arr[IDX], arr[HASH])}
dst = sys.argv[1] if len(sys.argv) > 1 else f'{PORT_ROOT}/out/rise_motseq_filters.json'
json.dump(out, open(dst, 'w'))
print(len(out), 'motions with filter lists ->', dst)
