#!/usr/bin/env python3
"""
wilds_extract.py - extract only the files named in a .list from RE Engine .pak archives.

Built for Monster Hunter Wilds, following the pak format as implemented in
eigeen/ree-pak-rs (header, encrypted entry table, chunk table, per-resource encryption,
deflate/zstd compression).

Requirements:  Python 3.9+  and  `pip install zstandard`

Usage (exact paths):
    python wilds_extract.py --game "C:\\Program Files (x86)\\Steam\\steamapps\\common\\MonsterHunterWilds" \
                            --list MHWs_Magnamalo.list --out Output

Usage (pick from the full game list by pattern, and pull in everything those files reference):
    python wilds_extract.py --game "...\\MonsterHunterWilds" --list MHWs_STM_Release.list --out Ajarakan_VFX \
                            --pattern "art/vfx/.*em0159" --pattern "gamedesign/enemy/em0159/00/shell/" \
                            --follow 3 --zip

    --pattern REGEX   only take list entries matching REGEX (case-insensitive; repeatable)
    --follow N        after extracting, scan the files for resource paths they reference (textures, effects,
                      prefabs...) and extract those too, N rounds deep (only paths under --follow-root)
    --zip             also pack the output folder into <out>.zip, ready to send
    Add --info to only print each pak's header (no extraction), for troubleshooting.

Paks are searched newest first (patch_NNN ... patch_001, sub, base); each file is taken from the newest pak
that holds it. An older pak is only read when no newer one has the file (or the newer copy fails to read).
Anything under a "pak_mods" folder is skipped so installed mods never overwrite vanilla files.
"""
import argparse
import io
import os
import re
import struct
import sys
import time
import zlib

try:
    import zstandard
except ImportError:
    sys.exit("Missing dependency: run  pip install zstandard  and try again.")

# ---------------------------------------------------------------- hashing (murmur3 x86_32)

def _murmur3_32(data: bytes, seed: int) -> int:
    c1, c2 = 0xCC9E2D51, 0x1B873593
    h = seed & 0xFFFFFFFF
    n = len(data)
    nblocks = n // 4
    for i in range(nblocks):
        k = struct.unpack_from('<I', data, i * 4)[0]
        k = (k * c1) & 0xFFFFFFFF
        k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF
        k = (k * c2) & 0xFFFFFFFF
        h ^= k
        h = ((h << 13) | (h >> 19)) & 0xFFFFFFFF
        h = (h * 5 + 0xE6546B64) & 0xFFFFFFFF
    tail = data[nblocks * 4:]
    k = 0
    if len(tail) >= 3:
        k ^= tail[2] << 16
    if len(tail) >= 2:
        k ^= tail[1] << 8
    if len(tail) >= 1:
        k ^= tail[0]
        k = (k * c1) & 0xFFFFFFFF
        k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF
        k = (k * c2) & 0xFFFFFFFF
        h ^= k
    h ^= n
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return h


def path_hash(path: str) -> int:
    lower = _murmur3_32(path.lower().encode('utf-16-le'), 0xFFFFFFFF)
    upper = _murmur3_32(path.upper().encode('utf-16-le'), 0xFFFFFFFF)
    return (upper << 32) | lower

# ---------------------------------------------------------------- ciphers (from ree-pak-rs)

_PAK_MOD = int.from_bytes(bytes([
    0x7D, 0x0B, 0xF8, 0xC1, 0x7C, 0x23, 0xFD, 0x3B, 0xD4, 0x75, 0x16, 0xD2, 0x33, 0x21, 0xD8, 0x10, 0x71, 0xF9, 0x7C,
    0xD1, 0x34, 0x93, 0xBA, 0x77, 0x26, 0xFC, 0xAB, 0x2C, 0xEE, 0xDA, 0xD9, 0x1C, 0x89, 0xE7, 0x29, 0x7B, 0xDD, 0x8A,
    0xAE, 0x50, 0x39, 0xB6, 0x01, 0x6D, 0x21, 0x89, 0x5D, 0xA5, 0xA1, 0x3E, 0xA2, 0xC0, 0x8C, 0x93, 0x13, 0x36, 0x65,
    0xEB, 0xE8, 0xDF, 0x06, 0x17, 0x67, 0x96, 0x06, 0x2B, 0xAC, 0x23, 0xED, 0x8C, 0xB7, 0x8B, 0x90, 0xAD, 0xEA, 0x71,
    0xC4, 0x40, 0x44, 0x9D, 0x1C, 0x7B, 0xBA, 0xC4, 0xB6, 0x2D, 0xD6, 0xD2, 0x4B, 0x62, 0xD6, 0x26, 0xFC, 0x74, 0x20,
    0x07, 0xEC, 0xE3, 0x59, 0x9A, 0xE6, 0xAF, 0xB9, 0xA8, 0x35, 0x8B, 0xE0, 0xE8, 0xD3, 0xCD, 0x45, 0x65, 0xB0, 0x91,
    0xC4, 0x95, 0x1B, 0xF3, 0x23, 0x1E, 0xC6, 0x71, 0xCF, 0x3E, 0x35, 0x2D, 0x6B, 0xE3, 0x00]), 'little')
_PAK_EXP = int.from_bytes(bytes([0x01, 0x00, 0x01, 0x00]), 'little')

_RES_MOD = int.from_bytes(bytes([
    0x13, 0xD7, 0x9C, 0x89, 0x88, 0x91, 0x48, 0x10, 0xD7, 0xAA, 0x78, 0xAE, 0xF8, 0x59, 0xDF, 0x7D, 0x3C, 0x43, 0xA0,
    0xD0, 0xBB, 0x36, 0x77, 0xB5, 0xF0, 0x5C, 0x02, 0xAF, 0x65, 0xD8, 0x77, 0x03, 0x00]), 'little')
_RES_EXP = int.from_bytes(bytes([
    0xC0, 0xC2, 0x77, 0x1F, 0x5B, 0x34, 0x6A, 0x01, 0xC7, 0xD4, 0xD7, 0x85, 0x2E, 0x42, 0x2B, 0x3B, 0x16, 0x3A, 0x17,
    0x13, 0x16, 0xEA, 0x83, 0x30, 0x30, 0xDF, 0x3F, 0xF4, 0x25, 0x93, 0x20, 0x01, 0x00]), 'little')


def decrypt_entry_table(data: bytes, enc_key: bytes) -> bytes:
    key_int = pow(int.from_bytes(enc_key, 'little'), _PAK_EXP, _PAK_MOD)
    key = key_int.to_bytes((key_int.bit_length() + 7) // 8 or 1, 'little')
    key = key + b'\x00' * max(0, 32 - len(key))
    # The XOR mask (i + key[i%32]*key[i%29]) & 0xFF repeats every lcm(32*29, 256) = 7424 bytes,
    # so build one period and XOR the whole table at once (fast even for very large tables).
    period = bytes(((i + key[i % 32] * key[i % 29]) & 0xFF) for i in range(7424))
    reps = len(data) // len(period) + 1
    mask = (period * reps)[:len(data)]
    n = len(data)
    return (int.from_bytes(data, 'little') ^ int.from_bytes(mask, 'little')).to_bytes(n, 'little')


def decrypt_resource(data: bytes) -> bytes:
    out = bytearray()
    pos = 8  # u64 decrypted size, then 128-byte blocks
    while pos + 128 <= len(data):
        key = int.from_bytes(data[pos:pos + 64], 'little')
        val = int.from_bytes(data[pos + 64:pos + 128], 'little')
        res = val // pow(key, _RES_EXP, _RES_MOD)
        out += (res & 0xFFFFFFFFFFFFFFFF).to_bytes(8, 'little') if res else b''
        pos += 128
    while out and out[-1] == 0:
        out.pop()
    return bytes(out)

# ---------------------------------------------------------------- pak reading

F_EXTRA_DATA, F_ENTRY_ENC, F_EXTRA_U32, F_CHUNK_TABLE = 1 << 2, 1 << 3, 1 << 4, 1 << 5
ATTR_CHUNK_INDEX = 1 << 24


class Pak:
    def __init__(self, path):
        self.path = path
        self.f = open(path, 'rb')
        self.size = os.path.getsize(path)
        magic, self.major, self.minor, self.feature, self.count, _fp = struct.unpack('<4sBBHII', self.f.read(16))
        if magic != b'KPKA':
            raise ValueError('not a pak (bad magic)')
        if self.major not in (2, 4):
            raise ValueError(f'unsupported pak version {self.major}.{self.minor}')
        esize = 24 if self.major == 2 else 48
        table = self.f.read(esize * self.count)
        if self.feature & F_EXTRA_U32:
            self.f.read(4)
        if self.feature & F_EXTRA_DATA:
            self.f.read(9)
        if self.feature & F_ENTRY_ENC:
            table = decrypt_entry_table(table, self.f.read(128))
        self.block_size, self.chunks = 0, []
        if self.feature & F_CHUNK_TABLE:
            self.block_size, n = struct.unpack('<II', self.f.read(8))
            raw = self.f.read(8 * n)
            high, prev = 0, None
            for i in range(n):
                lo, meta = struct.unpack_from('<II', raw, i * 8)
                if prev is not None and lo < prev:
                    high += 1 << 32
                self.chunks.append((high | lo, meta))
                prev = lo
        self.entries = {}
        for i in range(self.count):
            if self.major == 2:
                off, usz, hl, hu = struct.unpack_from('<QQII', table, i * 24)
                csz, attr = usz, 0
            else:
                hl, hu, off, csz, usz, attr, _chk = struct.unpack_from('<IIQQQqQ', table, i * 48)
            self.entries[(hu << 32) | hl] = (off, csz, usz, attr & 0xFFFFFFFFFFFFFFFF)

    def _read_chunked(self, start, total):
        out = bytearray()
        idx = start
        while len(out) < total:
            cstart, meta = self.chunks[idx]
            clen = meta >> 10
            self.f.seek(cstart)
            comp = self.f.read(clen)
            if clen == self.block_size:
                block = comp
            else:
                block = zstandard.ZstdDecompressor().decompress(comp, max_output_size=self.block_size)
            out += block
            idx += 1
        return bytes(out[:total])

    def read(self, h):
        off, csz, usz, attr = self.entries[h]
        comp = attr & 0xF
        enc = (attr >> 16) & 0xFF
        if attr & ATTR_CHUNK_INDEX:
            data = self._read_chunked(off, usz if usz else csz)
        else:
            self.f.seek(off)
            data = self.f.read(csz)
        if enc:
            data = decrypt_resource(data)
        if comp == 1:
            return zlib.decompress(data, -15)
        if comp == 2:
            reader = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data), read_across_frames=True)
            return reader.read()
        if comp == 0:
            return data
        raise ValueError(f'unknown compression type {comp}')

# ---------------------------------------------------------------- driver

def find_paks(game_dir):
    paks = []
    for root, _dirs, files in os.walk(game_dir):
        if 'pak_mods' in root.lower().replace('\\', '/').split('/'):
            continue
        for fn in files:
            if fn.lower().endswith('.pak'):
                paks.append(os.path.join(root, fn))

    def key(p):
        m = re.search(r'patch_(\d+)', os.path.basename(p), re.I)
        return (int(m.group(1)) if m else 0, p.lower())
    return sorted(paks, key=key)


# ---------------------------------------------------------------- reference following

_REF_RX = re.compile(r'(?:[A-Za-z0-9_\-]+/){2,}[A-Za-z0-9_\-.]+')


def _strip_version(p):
    return re.sub(r'\.\d+$', '', p)


def build_index(all_names):
    """'art/vfx/x/y.tex' (lower, no natives/stm/, no version) -> every list path for it (incl. streaming copies)."""
    idx = {}
    for n in all_names:
        low = n.lower()
        m = re.match(r'^natives/[^/]+/(streaming/)?(.*)$', low)
        if not m:
            continue
        idx.setdefault(_strip_version(m.group(2)), []).append(n)
    return idx


def referenced_paths(data):
    """Resource paths embedded in a file, as UTF-16LE (RSZ, pfb, efx) or plain ASCII strings."""
    found = set()
    try:
        text16 = data.decode('utf-16-le', 'ignore')
    except Exception:
        text16 = ''
    for text in (text16, data.decode('latin-1')):
        for m in _REF_RX.finditer(text):
            found.add(m.group(0).strip('/').lower())
    return found


def extract(paks, wanted, out, found, errors, info=False):
    for pak in reversed(paks):                       # newest first
        p = pak.path
        t = time.time()
        hits = [h for h in wanted if h in pak.entries and wanted[h] not in found]
        if not hits and not info:
            continue
        print(f'== {os.path.basename(p)}  v{pak.major}.{pak.minor} feature=0x{pak.feature:04x} '
              f'entries={pak.count} chunks={len(pak.chunks)}  matches={len(hits)}')
        if info:
            continue
        for h in hits:
            name = wanted[h]
            try:
                data = pak.read(h)
            except Exception as e:
                errors.append((p, name, repr(e)))
                print(f'   !! {name}: {e!r}')
                continue
            dst = os.path.join(out, *name.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(data)
            found[name] = (os.path.basename(p), len(data))
        print(f'   done in {time.time() - t:.1f}s')


def main():
    ap = argparse.ArgumentParser(description='Extract listed files from RE Engine paks.')
    ap.add_argument('--game', required=True, help='game folder containing the .pak files')
    ap.add_argument('--list', required=True, help='.list file with the paths to extract')
    ap.add_argument('--out', default='Output', help='output folder (default: Output)')
    ap.add_argument('--pattern', action='append', default=[], help='regex; only take list paths that match (repeatable)')
    ap.add_argument('--follow', type=int, default=0, help='rounds of following referenced resource paths')
    ap.add_argument('--follow-root', default=r'^natives/stm/(streaming/)?(art/vfx|gamedesign/enemy|art/model/vfx)',
                    help='regex a referenced path must match to be followed')
    ap.add_argument('--zip', action='store_true', help='also write <out>.zip')
    ap.add_argument('--info', action='store_true', help='only print pak headers, do not extract')
    a = ap.parse_args()

    all_names = [l.strip().replace('\\', '/') for l in open(a.list, encoding='utf-8-sig') if l.strip()]
    if a.pattern:
        rx = [re.compile(x, re.I) for x in a.pattern]
        names = [n for n in all_names if any(r.search(n) for r in rx)]
        print(f'{len(names)} of {len(all_names)} list paths match the patterns')
    else:
        names = all_names
    wanted = {path_hash(n): n for n in names}
    print(f'{len(wanted)} paths to extract')
    paks = find_paks(a.game)
    if not paks:
        sys.exit('No .pak files found under ' + a.game)

    found, errors = {}, []
    a.out = os.path.abspath(a.out)
    # open every pak once (headers only); entries are read on demand
    opened = []
    for p in paks:
        try:
            opened.append(Pak(p))
        except Exception as e:
            print(f'!! {os.path.basename(p)}: could not read header/table: {e}')
            errors.append((p, '', str(e)))
    extract(opened, wanted, a.out, found, errors, a.info)
    if a.info:
        return

    if a.follow:
        idx = build_index(all_names)
        root_rx = re.compile(a.follow_root, re.I)
        scanned = set()
        for rnd in range(a.follow):
            new = {}
            for name in list(found):
                if name in scanned:
                    continue
                scanned.add(name)
                try:
                    data = open(os.path.join(a.out, *name.split('/')), 'rb').read()
                except OSError:
                    continue
                for ref in referenced_paths(data):
                    for full in idx.get(_strip_version(ref), []):
                        if full not in found and root_rx.search(full.lower()):
                            new[path_hash(full)] = full
            print(f'\n-- follow round {rnd + 1}: {len(new)} referenced files to fetch')
            if not new:
                break
            names += [n for n in new.values() if n not in names]
            extract(opened, new, a.out, found, errors)
    # a read error only matters if no other pak supplied that file
    errors = [e for e in errors if not e[1] or e[1] not in found]
    empty = [n for n, (_, sz) in found.items() if sz == 0]
    missing = [n for n in names if n not in found]
    print(f'\nExtracted {len(found)} / {len(names)} files to {os.path.abspath(a.out)}')
    print(f'Empty files: {len(empty)}   Not found in any pak: {len(missing)}   Errors: {len(errors)}')
    with open(os.path.join(a.out, '_extract_report.txt'), 'w', encoding='utf-8') as r:
        r.write(f'extracted {len(found)} / {len(names)}\n\n[source pak per file]\n')
        for n, (src, sz) in sorted(found.items()):
            r.write(f'{sz:>10}  {src}  {n}\n')
        r.write('\n[not found]\n' + '\n'.join(missing) + '\n')
        r.write('\n[errors]\n' + '\n'.join(f'{os.path.basename(p)} | {n} | {e}' for p, n, e in errors) + '\n')
    print('Report written to _extract_report.txt (include it when you send the zip).')
    if a.zip:
        import shutil
        z = shutil.make_archive(a.out, 'zip', a.out)
        print('Zipped to ' + z)


if __name__ == '__main__':
    main()
