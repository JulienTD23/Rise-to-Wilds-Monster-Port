"""Extract Monster Hunter Rise music files (Wwise banks and packages) straight from the game's .pak files.

Needs Python 3.8+ and one package:   pip install zstandard
Usage (Windows):
    python rise_extract_bgm.py --game "C:\\Program Files (x86)\\Steam\\steamapps\\common\\MonsterHunterRise"
Options:
    --out FOLDER      where to write (default: Rise_BGM next to this script)
    --list FILE       the community file list (default: mhrisePC.list next to this script; downloaded if missing)
    --only qt,com     only these music groups (bgm_<group>_...); default: all of them
    --pattern REGEX   extract every listed path matching this instead (case-insensitive)
    --zip             also pack the output folder into a .zip for upload

What it takes by default: every natives/STM/(streaming/)Sound/Wwise/bgm_* bank (.bnk) and package (.pck), and the
small event / container lists under natives/STM/Sound/Asset/Bgm/ (they say which event plays which music).
The game's paks are only read, never changed. Later patch paks override earlier ones, as in the game.
Rise's pak tables are encrypted; the decryption is ported from Ekey's REE.PAK.Tool (github.com/Ekey/REE.PAK.Tool).
"""
import argparse, io, os, re, struct, sys, time, urllib.request, zipfile, zlib

LIST_URL = "https://raw.githubusercontent.com/mhvuze/MonsterHunterRiseModding/refs/heads/main/files/mhrisePC.list"
DEFAULT_PATTERN = r"^natives/stm/(streaming/)?sound/wwise/bgm_[^/]+\.(bnk|pck)\.|^natives/stm/sound/asset/bgm/"


def murmur3_32(data, seed=0xFFFFFFFF):
    """MurmurHash3 x86 32-bit, as RE Engine hashes pak paths (UTF-16LE, seed 0xFFFFFFFF)."""
    c1, c2, h, n = 0xCC9E2D51, 0x1B873593, seed, len(data)
    for i in range(0, n - n % 4, 4):
        k = struct.unpack_from("<I", data, i)[0]
        k = (k * c1) & 0xFFFFFFFF; k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF; k = (k * c2) & 0xFFFFFFFF
        h ^= k; h = ((h << 13) | (h >> 19)) & 0xFFFFFFFF; h = (h * 5 + 0xE6546B64) & 0xFFFFFFFF
    tail, k = data[n - n % 4:], 0
    if len(tail) >= 3: k ^= tail[2] << 16
    if len(tail) >= 2: k ^= tail[1] << 8
    if len(tail) >= 1:
        k ^= tail[0]; k = (k * c1) & 0xFFFFFFFF; k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF; k = (k * c2) & 0xFFFFFFFF
        h ^= k
    h ^= n
    h ^= h >> 16; h = (h * 0x85EBCA6B) & 0xFFFFFFFF; h ^= h >> 13; h = (h * 0xC2B2AE35) & 0xFFFFFFFF; h ^= h >> 16
    return h


def path_key(path):
    p = path.replace("\\", "/")
    return (murmur3_32(p.lower().encode("utf-16-le")), murmur3_32(p.upper().encode("utf-16-le")))


# The pak ciphers, ported from Ekey's REE.PAK.Tool (REE.Unpacker/FileSystem/Encryption, public): an encrypted entry
# table (header feature 8) is followed by a 128-byte key, RSA-decrypted with this public key; the table is XORed with
# (i + key[i % 32] * key[i % 29]). Encrypted resources (attribute bits 16-23 = 1..4) use the second key pair.
TABLE_MOD = int.from_bytes(bytes([
    0x7D, 0x0B, 0xF8, 0xC1, 0x7C, 0x23, 0xFD, 0x3B, 0xD4, 0x75, 0x16, 0xD2, 0x33, 0x21, 0xD8, 0x10,
    0x71, 0xF9, 0x7C, 0xD1, 0x34, 0x93, 0xBA, 0x77, 0x26, 0xFC, 0xAB, 0x2C, 0xEE, 0xDA, 0xD9, 0x1C,
    0x89, 0xE7, 0x29, 0x7B, 0xDD, 0x8A, 0xAE, 0x50, 0x39, 0xB6, 0x01, 0x6D, 0x21, 0x89, 0x5D, 0xA5,
    0xA1, 0x3E, 0xA2, 0xC0, 0x8C, 0x93, 0x13, 0x36, 0x65, 0xEB, 0xE8, 0xDF, 0x06, 0x17, 0x67, 0x96,
    0x06, 0x2B, 0xAC, 0x23, 0xED, 0x8C, 0xB7, 0x8B, 0x90, 0xAD, 0xEA, 0x71, 0xC4, 0x40, 0x44, 0x9D,
    0x1C, 0x7B, 0xBA, 0xC4, 0xB6, 0x2D, 0xD6, 0xD2, 0x4B, 0x62, 0xD6, 0x26, 0xFC, 0x74, 0x20, 0x07,
    0xEC, 0xE3, 0x59, 0x9A, 0xE6, 0xAF, 0xB9, 0xA8, 0x35, 0x8B, 0xE0, 0xE8, 0xD3, 0xCD, 0x45, 0x65,
    0xB0, 0x91, 0xC4, 0x95, 0x1B, 0xF3, 0x23, 0x1E, 0xC6, 0x71, 0xCF, 0x3E, 0x35, 0x2D, 0x6B, 0xE3]), "little")
TABLE_EXP = 0x00010001
RES_MOD = int.from_bytes(bytes([
    0x13, 0xD7, 0x9C, 0x89, 0x88, 0x91, 0x48, 0x10, 0xD7, 0xAA, 0x78, 0xAE, 0xF8, 0x59, 0xDF, 0x7D,
    0x3C, 0x43, 0xA0, 0xD0, 0xBB, 0x36, 0x77, 0xB5, 0xF0, 0x5C, 0x02, 0xAF, 0x65, 0xD8, 0x77, 0x03]), "little")
RES_EXP = int.from_bytes(bytes([
    0xC0, 0xC2, 0x77, 0x1F, 0x5B, 0x34, 0x6A, 0x01, 0xC7, 0xD4, 0xD7, 0x85, 0x2E, 0x42, 0x2B, 0x3B,
    0x16, 0x3A, 0x17, 0x13, 0x16, 0xEA, 0x83, 0x30, 0x30, 0xDF, 0x3F, 0xF4, 0x25, 0x93, 0x20, 0x01]), "little")


def _bytes_le(n):
    """C# BigInteger.ToByteArray for a non-negative value: little-endian, minimal (at least one byte)."""
    return n.to_bytes(max(1, (n.bit_length() + 8) // 8), "little")


def decrypt_table(table, enc_key):
    key = _bytes_le(pow(int.from_bytes(enc_key, "little"), TABLE_EXP, TABLE_MOD))
    if len(key) < 32:
        key = key + bytes(32 - len(key))
    pad = bytes((i + key[i % 32] * key[i % 29]) & 0xFF for i in range(32 * 29))   # repeats every 928 bytes
    try:
        import numpy as np
        reps = -(-len(table) // len(pad))
        stream = np.frombuffer(pad * reps, dtype=np.uint8)[:len(table)]
        idx = (np.arange(len(table)) // len(pad) * len(pad)) & 0xFF     # the "i +" term past one period
        out = np.frombuffer(table, dtype=np.uint8) ^ ((stream.astype(np.int64) + idx) & 0xFF).astype(np.uint8)
        return out.tobytes()
    except ImportError:
        return bytes(b ^ ((i + key[i % 32] * key[i % 29]) & 0xFF) for i, b in enumerate(table))


def decrypt_resource(buf):
    size = struct.unpack_from("<q", buf, 0)[0]
    out = bytearray(size + 1)
    for i in range((len(buf) - 8) // 128):
        k = int.from_bytes(buf[8 + i * 128: 8 + i * 128 + 64], "little", signed=True)
        d = int.from_bytes(buf[8 + i * 128 + 64: 8 + i * 128 + 128], "little", signed=True)
        m = pow(abs(k), RES_EXP, RES_MOD)
        if k < 0 and RES_EXP % 2: m = -m
        q = abs(d) // abs(m)
        if (d < 0) != (m < 0): q = -q             # C# BigInteger.Divide truncates toward zero
        blk = _bytes_le(q) if q >= 0 else q.to_bytes((q.bit_length() + 8) // 8, "little", signed=True)
        out[i * 8: i * 8 + len(blk)] = blk
    return bytes(out[:size])


class Pak:
    """RE Engine pak (KPKA), version 4 (48-byte entries) or 2 (24-byte); Rise's tables are encrypted (feature 8)."""

    def __init__(self, path):
        self.path, self.f = path, open(path, "rb")
        magic, major, minor, feature, count, _ = struct.unpack("<4sBBHII", self.f.read(16))
        if magic != b"KPKA":
            raise ValueError(f"{path}: not a pak (magic {magic!r})")
        if feature not in (0, 8, 12, 24):
            raise ValueError(f"{path}: pak feature {feature:#x} not handled (version {major}.{minor})")
        self.version, self.feature = (major, minor), feature
        self.entries = {}
        if major == 4:
            table = self.f.read(count * 48)
            if feature:
                if feature == 24: self.f.seek(4, 1)
                elif feature == 12: self.f.seek(9, 1)
                table = decrypt_table(table, self.f.read(128))
            for i in range(count):
                lo, up, off, csize, size, attr, _crc = struct.unpack_from("<IIQQQQQ", table, i * 48)
                self.entries[(lo, up)] = (off, csize, size, attr)
        elif major == 2:
            table = self.f.read(count * 24)
            for i in range(count):
                off, size, lo, up = struct.unpack_from("<QQII", table, i * 24)
                self.entries[(lo, up)] = (off, size, size, 0)
        else:
            raise ValueError(f"{path}: pak version {major}.{minor} not handled")

    def read(self, key):
        off, csize, size, attr = self.entries[key]
        self.f.seek(off)
        raw = self.f.read(csize)
        comp, enc = attr & 0xF, (attr >> 16) & 0xFF
        if comp in (1, 2) and 1 <= enc <= 5:
            raw = decrypt_resource(raw)
        if comp == 0:
            return raw
        if comp == 1:
            return zlib.decompress(raw, -15)
        if comp == 2:
            import zstandard
            return zstandard.ZstdDecompressor().decompress(raw, max_output_size=size)
        raise ValueError(f"compression type {comp}")


def find_paks(game):
    """re_chunk_000.pak, then its patch paks in order, then any other .pak (DLC) in the folder."""
    names = os.listdir(game)
    base = [n for n in names if n.lower() == "re_chunk_000.pak"]
    patches = sorted((n for n in names if re.match(r"re_chunk_000\.pak\.patch_(\d+)\.pak$", n, re.I)),
                     key=lambda n: int(re.search(r"patch_(\d+)", n, re.I).group(1)))
    others = sorted(n for n in names if n.lower().endswith(".pak") and n not in base and n not in patches)
    return [os.path.join(game, n) for n in base + others + patches]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", required=True)
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--out", default=os.path.join(here, "Rise_BGM"))
    ap.add_argument("--list", default=os.path.join(here, "mhrisePC.list"))
    ap.add_argument("--only", default="")
    ap.add_argument("--pattern", default="")
    ap.add_argument("--zip", action="store_true")
    a = ap.parse_args()

    if not os.path.exists(a.list):
        print("downloading the file list ...")
        urllib.request.urlretrieve(LIST_URL, a.list)
    with open(a.list, encoding="utf-8", errors="replace") as f:
        listed = [l.strip() for l in f if l.strip().lower().startswith("natives")]

    rx = re.compile(a.pattern or DEFAULT_PATTERN, re.I)
    wanted = [p for p in listed if rx.search(p.replace("\\", "/"))]
    if a.only and not a.pattern:
        groups = [g.strip().lower() for g in a.only.split(",") if g.strip()]
        folder = {"qt": "quest", "lb": "lobby"}          # asset folder names that differ from the bank prefix
        def keep(p):
            q = p.replace("\\", "/").lower()
            if "/sound/asset/bgm/" in q:
                return any(f"/bgm/{folder.get(g, g)}/" in q or f"/bgm_{g}" in q for g in groups)
            return any(f"/bgm_{g}_" in q for g in groups)
        wanted = [p for p in wanted if keep(p)]
    print(f"{len(wanted)} listed files match")

    paks = find_paks(a.game)
    if not paks:
        sys.exit(f"no .pak files in {a.game}")
    opened = []
    for p in paks:
        try:
            pk = Pak(p)
            opened.append(pk)
            print(f"  {os.path.basename(p)}: version {pk.version[0]}.{pk.version[1]}, feature {pk.feature}, "
                  f"{len(pk.entries)} entries")
        except Exception as e:
            print(f"  {os.path.basename(p)}: skipped ({e})")

    found = missing = 0
    total = 0
    t0 = time.time()
    for p in wanted:
        key = path_key(p)
        src = None
        for pk in opened:               # later paks win
            if key in pk.entries:
                src = pk
        if not src:
            missing += 1
            continue
        try:
            data = src.read(key)
        except Exception as e:
            print(f"  ! {p}: {e}")
            continue
        dst = os.path.join(a.out, *p.replace("\\", "/").split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        found += 1
        total += len(data)
        print(f"  {len(data) / 1e6:8.2f} MB  {p}  ({os.path.basename(src.path)})")
    print(f"done in {time.time() - t0:.0f} s: {found} files, {total / 1e6:.1f} MB; {missing} listed but not in "
          "these paks (normal: the list also has files from other versions)")

    if a.zip and found:
        zpath = a.out.rstrip("\\/") + ".zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:     # the audio is compressed already
            for root, _, files in os.walk(a.out):
                for n in files:
                    full = os.path.join(root, n)
                    z.write(full, os.path.relpath(full, os.path.dirname(a.out)))
        print(f"zipped: {zpath} ({os.path.getsize(zpath) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
