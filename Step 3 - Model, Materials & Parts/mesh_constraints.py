"""Magnamalo's MeshConstraintData attach points (0.12.75 two-seat layout), kept as data.

  python mesh_constraints.py extract MESH_CONSTRAINT_USER OUT_JSON     (record a file's points)
  python mesh_constraints.py apply   MESH_CONSTRAINT_USER IN_JSON       (write them back, in place)
  (Python 3.15 + REasy)

Em1089_00_MeshConstraintData.user holds 17 attach points (cMeshConstraintData _ID -> MeshIntersectionResultData):
a model-space position and normal on the body surface plus the skin weights there, packed as
(joint index << 16) | weight with weights summing to 511. The game snaps riders, the Block (clash) point and
other attachments to them.
build_host_remap.py moves Doshaguma's points onto the nearest Magnamalo joints, which leaves them off the body.
In 0.12.75 the points were placed again on Magnamalo's own mesh surface, with two seat points (head and back) for
the mount. That placement is kept as data (mesh_constraints_0.12.75.json, recorded from the released file), and
this script writes it over the host-remap output. Match is by _ID; every ID in the JSON must exist.
For a new port: place the points in the RE Engine editor or by ray-casting your mesh, then 'extract' them.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json
sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U
from file_handlers.rsz.rsz_data_types import U32Data

REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'


def points(z):
    P = z.parsed_elements
    for i in range(1, len(z.instance_infos)):
        if U.tname(z, i).endswith('MeshConstraintUserData.cMeshConstraintData'):
            yield P[i]['_ID'].value, P[P[i]['ResultData'].value]


def extract(path, dst):
    z = U.load(path, REG); out = []
    for pid, r in points(z):
        v = lambda f: [r[f].x, r[f].y, r[f].z]
        out.append({'id': pid, 'pos': v('v0_LocalPosition'), 'normal': v('v1_LocalNormal'),
                    'joints': [x.value for x in r['v2_JointElement'].values], 'part': r['v4_PartId'].value})
    json.dump(out, open(dst, 'w'), indent=1)
    print(len(out), 'points ->', dst)


def apply(path, src):
    z = U.load(path, REG)
    want = {p['id']: p for p in json.load(open(src))}
    seen = set()
    for pid, r in points(z):
        p = want.get(pid)
        if p is None: continue
        for f, key in (('v0_LocalPosition', 'pos'), ('v1_LocalNormal', 'normal')):
            r[f].x, r[f].y, r[f].z = p[key]
        arr = r['v2_JointElement']
        arr.values = [U32Data(j, 'System.UInt32') for j in p['joints']]
        r['v4_PartId'].value = p['part']
        seen.add(pid)
    missing = set(want) - seen
    assert not missing, f'IDs not in {path}: {sorted(missing)}'
    open(path, 'wb').write(z.build())
    print(f'{len(seen)} attach points written to {path}')


if __name__ == '__main__':
    {'extract': extract, 'apply': apply}[sys.argv[1]](*sys.argv[2:4])
