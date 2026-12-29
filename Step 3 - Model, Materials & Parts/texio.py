"""Decode / re-encode MH Wilds .tex.241106027 textures (BC1/BC3/BC4/BC5/BC7/RGBA8).

Read: GDeflate mips are decoded with gdeflate.py.  Write: mips are stored
uncompressed (no 0xFB04 magic), which the engine accepts per-mip (REE-Lib
TexFile notes "not all levels are actually compressed").
"""
import struct, sys, os
sys.path.insert(0, os.path.dirname(__file__))
import gdeflate, texpeek, texture2ddecoder
from PIL import Image

DEC = {71: 'bc1', 72: 'bc1', 77: 'bc3', 78: 'bc3', 80: 'bc4', 83: 'bc5', 98: 'bc7', 99: 'bc7'}


def mip_bytes(m):
    return gdeflate.decompress(m['data']) if m['gdeflate'] else m['data'][:m['size']]


def decode(path, mip=0):
    t = texpeek.read(path)
    m = t['mips'][mip]
    raw = mip_bytes(m)
    f = t['fmt']; w, h = m['w'], m['h']
    if f in (28, 29):
        im = Image.frombytes('RGBA', (w, h), raw[:w * h * 4])
    else:
        fn = getattr(texture2ddecoder, 'decode_' + DEC[f])
        im = Image.frombytes('RGBA', (w, h), fn(raw, w, h), 'raw', 'BGRA')
    return im, t


def chroma(im):
    px = list(im.convert('RGB').resize((48, 48)).getdata())
    return sum(max(c) - min(c) for c in px) / len(px)
