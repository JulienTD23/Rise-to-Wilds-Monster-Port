"""Rise motion trees (bank 50, em089_00_tree.motlist) -> their leaf motions, for build_moveset.py.

  python rise_tree_leaves.py OUT_JSON TREE_MOTLIST

Rise's motion FSM often plays a tree (bank 50) instead of a motion: a blend of motions picked by parameters
(walk start by idle variant and turn angle, for example). The runtime plays one leaf, so each tree is listed with its
leaves in node order: {"<tree motion id>": ["<tree name>", [[bank, motion], ...]], ...}.
Run with Python 3.15 and REasy on the path (reasy_env).
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json, re
sys.path.insert(0, f'{SCRIPT_DIR}'); import reasy_env  # noqa: F401
from reasy_env import read_file
from file_handlers.motion.model import MotionTree

out_path, src = sys.argv[1], sys.argv[2]
ml = read_file(open(src, 'rb').read())
out = {}
for e in ml.entries:
    t = e.item
    if not isinstance(t, MotionTree):
        continue
    leaves = []
    for tm in t.motions:
        for b, m in tm.choices:
            if [b, m] not in leaves:
                leaves.append([b, m])
    name = re.sub(r"^em\d{3,4}_00_", "", t.name)       # "em089_00_WalkStart_L_IdleA" -> "WalkStart_L_IdleA" (_05_ names stay)
    out[str(int(e.motion_id))] = [name, leaves]
json.dump(out, open(out_path, 'w'), indent=0)
print(len(out), 'trees;', sum(len(v[1]) for v in out.values()), 'leaves; e.g.', list(out.items())[:2])
