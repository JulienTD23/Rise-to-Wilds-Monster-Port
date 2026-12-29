"""Read a mesh's skeleton (names, world matrices) even when its streaming buffers are absent."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0, f'{SCRIPT_DIR}'); import reasy_env
import numpy as np
import file_handlers.mesh.mesh_file as MF
_orig = MF.MeshData.read
def _tolerant(self, h, *a, **k):
    try: return _orig(self, h, *a, **k)
    except ValueError as e:
        if 'Missing mesh buffers' not in str(e): raise
MF.MeshData.read = _tolerant
def skeleton(path):
    m = MF.MeshFile(); m.read(open(path, 'rb').read(), file_version=int(path.rsplit('.', 1)[-1]), load_mode='light')
    names = [m.names[i] for i in m.bone_indices]
    pos = [np.array(w, dtype=np.float64).reshape(4, 4) for w in m.world_matrices]
    return names, pos, m
if __name__ == '__main__':
    n, p, m = skeleton(sys.argv[1]); print(len(n), n[:5]); print(p[0]); print(p[5])
