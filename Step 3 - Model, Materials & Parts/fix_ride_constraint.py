"""0.12.76: move the two mount seats in Em1089_00_Param_Constraint.user.3 (value-only patch, in place).

  python fix_ride_constraint.py PARAM_CONSTRAINT_USER

The rider's seat is not in MeshConstraintData: it is in Param_Constraint, category 0 (skeleton constraints with
app.EnemyConstraintExtendData_Ride). After build_host_remap.py the two ride constraints sit on Neck_01 (offset
0, 0.5, 0) and Cog (0, 0.7, 0), the nearest joints to Doshaguma's, which put the hunter inside Magnamalo's neck and
back. The user's in-game test settled on Head_00 (0, 0.95, -0.2) and Spine_01 (0, 1.45, -0.4).
REasy can't read this file (the parse runs off the end), so it is patched by value: each seat's offset vector and
its joint-name hash (murmur3 of the UTF-16 name) must each occur exactly once in the expected place (the offset
first, the joint hash within 160 bytes after it), or nothing is written.
"""
import sys, struct, mmh3

SEATS = [  # (old joint, old offset) -> (new joint, new offset)
    (('Neck_01', (0.0, 0.5, 0.0)), ('Head_00', (0.0, 0.95, -0.2))),
    (('Cog', (0.0, 0.7, 0.0)), ('Spine_01', (0.0, 1.45, -0.4))),
]


def jh(name):
    return struct.pack('<I', mmh3.hash(name.encode('utf-16-le'), 0xffffffff, signed=False))


def main(path):
    b = bytearray(open(path, 'rb').read())
    n0 = len(b)
    for (oj, ov), (nj, nv) in SEATS:
        h = jh(oj)
        hits = [i for i in range(len(b) - 3) if b[i:i + 4] == h]
        assert len(hits) == 1, f'{oj}: joint hash found {len(hits)} times (already patched?)'
        j = hits[0]
        vec = struct.pack('<3f', *ov)
        cand = [i for i in range(max(0, j - 160), j) if b[i:i + 12] == vec]
        assert len(cand) == 1, f'{oj}: offset {ov} found {len(cand)} times before its joint hash'
        b[cand[0]:cand[0] + 12] = struct.pack('<3f', *nv)
        b[j:j + 4] = jh(nj)
        print(f'seat {oj} {ov} -> {nj} {nv} (offset at {cand[0]}, joint at {j})')
    assert len(b) == n0
    open(path, 'wb').write(bytes(b))


if __name__ == '__main__':
    main(sys.argv[1])
