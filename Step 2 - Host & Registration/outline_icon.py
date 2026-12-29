"""0.12.35 (user): Wilds boss icons carry a dark outline around the artwork; add one to icon_source.png.
The artwork is scaled to SCALE about the centre (room for the line), then a black rim of WIDTH px (at 600 px)
is laid under it: the alpha grown by a disc, anti-aliased by distance. Usage: outline_icon.py SRC OUT [WIDTH] [SCALE]"""
import sys, numpy as np
from PIL import Image
from scipy import ndimage
src, out = sys.argv[1], sys.argv[2]
width = float(sys.argv[3]) if len(sys.argv) > 3 else 14.0
scale = float(sys.argv[4]) if len(sys.argv) > 4 else 0.95
im = Image.open(src).convert('RGBA'); W, H = im.size
small = im.resize((round(W * scale), round(H * scale)), Image.LANCZOS)
art = Image.new('RGBA', (W, H), (0, 0, 0, 0)); art.paste(small, ((W - small.width) // 2, (H - small.height) // 2))
a = np.asarray(art)[..., 3].astype(np.float32) / 255
d = ndimage.distance_transform_edt(a < 0.5)            # px from the artwork's edge
rim = np.clip(width + 0.5 - d, 0, 1)                    # 1 inside the line, soft last pixel
base = np.zeros((H, W, 4), np.float32); base[..., 3] = rim
A = np.asarray(art).astype(np.float32) / 255
o_a = A[..., 3:4] + base[..., 3:4] * (1 - A[..., 3:4])
o_rgb = (A[..., :3] * A[..., 3:4] + base[..., :3] * base[..., 3:4] * (1 - A[..., 3:4])) / np.maximum(o_a, 1e-6)
Image.fromarray((np.concatenate([o_rgb, o_a], -1) * 255 + .5).astype(np.uint8), 'RGBA').save(out)
ys, xs = np.nonzero(o_a[..., 0] > 0.03); print('outlined', out, 'extent', xs.min(), xs.max(), ys.min(), ys.max(), 'of', W)
