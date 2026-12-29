import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, collections; sys.path.insert(0,f'{SCRIPT_DIR}'); import reasy_env
from reasy_env import read_file, write_file
src, dst, old, new = sys.argv[1:5]
ml = read_file(open(src,'rb').read())
ml.version = 992; ml.name = ml.name.replace(old, new)
classes = collections.Counter()
for e in ml.entries:
    t = e.item
    t.version = 21
    t.name = t.name.replace(old, new)
    for n in t.nodes: classes[n.class_name] += 1
    e.tag_hash = 0; e.source_key = 0xFFFFFFFF
out = write_file(ml); open(dst,'wb').write(out)
back = read_file(out)
print(f'{len(back.entries)} trees, {len(out)} bytes; node classes: {dict(classes.most_common())}')
