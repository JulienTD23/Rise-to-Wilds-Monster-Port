"""Rise boss icon -> Wilds tex_emicon (512x512, same format/flags as kassent's working icon)."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, numpy as np
sys.path.insert(0, f'{SCRIPT_DIR}'); import reasy_env
from PIL import Image
import types, importlib.util
# Load file_handlers.tex without its Qt viewer (__init__ pulls in PySide6).
_spec = importlib.util.find_spec('file_handlers.tex')
_pkg = types.ModuleType('file_handlers.tex'); _pkg.__path__ = list(_spec.submodule_search_locations)
sys.modules['file_handlers.tex'] = _pkg
from file_handlers.tex.tex_file import TexFile
from file_handlers.tex.images import decoded_image
from file_handlers.tex.authoring import replace_image
import file_handlers.tex.authoring as _auth
# No libGDeflate on Linux: store every mip uncompressed (the format marks a chunk raw when its stored size
# equals the mip size, which is what REasy itself writes whenever compression doesn't help).
_auth.compress_gdeflate = lambda chunk: chunk
src, tpl, out = sys.argv[1:4]
if src.lower().endswith('.png'):
    img = np.asarray(Image.open(src).convert('RGBA')).astype(np.float32) / 255
else:
    r = TexFile(); r.read(open(src, 'rb').read(), 28)
    img = decoded_image(r)                               # float RGBA 0..1
print('source', img.shape, 'alpha range', img[..., 3].min(), img[..., 3].max())
t = TexFile(); t.read(open(tpl, 'rb').read(), 241106027)
W, H = t.header.width, t.header.height
# Resize with premultiplied alpha so transparent pixels' colour doesn't bleed into the edges.
pm = img.copy(); pm[..., :3] *= pm[..., 3:4]
chans = [np.asarray(Image.fromarray(pm[..., c], 'F').resize((W, H), Image.LANCZOS)) for c in range(4)]
big = np.clip(np.stack(chans, -1), 0, 1)
a = big[..., 3:4]
big[..., :3] = np.where(a > 1e-4, big[..., :3] / np.maximum(a, 1e-4), 0)
big = np.clip(big, 0, 1).astype(np.float32)
main, _ = replace_image(big, t, version=241106027)
open(out, 'wb').write(main.data); print('notes', main.notes)
chk = TexFile(); chk.read(main.data, 241106027); h = chk.header
print('out', h.width, h.height, hex(h.format), 'mips', h.mip_count, len(main.data))
Image.fromarray((decoded_image(chk) * 255 + .5).astype(np.uint8), 'RGBA').save('/tmp/icon_check.png')
