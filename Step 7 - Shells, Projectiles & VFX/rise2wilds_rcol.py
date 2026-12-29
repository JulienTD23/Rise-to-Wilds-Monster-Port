"""Convert a Rise enemy attack rcol (v20) to a Wilds attack rcol (v38).

Groups/shapes come from Rise (same skeleton, so joints and geometry are kept as-is).
The file structure, collision layer/mask GUIDs and AttackParamEm defaults come from a working
Wilds v38 attack rcol (templates/attack_template.rcol.38; the layout of kassent's Zinogre), and the field mapping reproduces his
conversion exactly (verified field by field on Zinogre). Request-set IDs stay equal to Rise's, so
motion tracks' _RequestSetID = Rise _hitDataId.

Usage: rise2wilds_rcol.py RISE_RCOL TEMPLATE_RCOL38 OUT_RCOL38 NAME_PREFIX
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, copy, json, collections
sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W, rcol_inspect as I
from file_handlers.rcol.rcol_structures import calc_hash

RISE_REG = f'{PORT_ROOT}/ref/rszmhrise_fixed.json'
WILDS_REG = f'{PORT_ROOT}/ref/rszmhwilds_v38.json'
U = lambda x: x - 2**32 if x >= 2**31 else x          # Fixed-enum hashes are stored as signed ints

DAMAGE_TYPE = {  # Rise snow.hit.DamageType -> app.HitDef.DAMAGE_TYPE_Fixed
    1: 0, 2: 0,                       # None / KnockBack -> NORMAL
    3: 22,                            # FallDown -> SLIP
    4: 21, 38: 21, 41: 21,            # Buttobi (Hm/ExFly) -> SMASH
    5: U(2456244224),                 # ButtobiNoDown -> SMASH_SMALL
    6: 10, 7: 10, 9: 10,              # ButtobiSp / NoEscape / SlamDown -> SMASH_HYPER
    8: 9, 33: 9,                      # Upper / RecoverableUpper -> SMASH_UPPER
    10: 6, 11: 6, 12: 6,              # Wind -> WIND
    13: 3, 14: 3, 37: 3,              # Quake -> QUAKE
    15: 5, 16: 5, 17: 5,              # Ear -> EAR
    18: 55, 19: 55, 21: 55, 34: 55, 39: 55,   # catch / grapple -> NONE (grab handled at runtime)
    26: 55, 29: 18, 30: U(3325922048),
}
ELEMENT = {0: 0, 1: 1, 2: 3, 3: 2, 4: 4, 5: 5}          # Rise AttackElement -> app.HitDef.ATTR_Fixed
CONDITION = {  # Rise DebuffType -> app.HitDef.CONDITION_Fixed
    0: 1220034176, 1: 4053322784, 2: 2874018560, 3: 3410908736, 4: 2410162944, 5: 2163469056,
    6: 1974656256, 7: 3047780352, 23: 3047780352, 8: 1990626048, 9: 204908464,
    10: 2442127360, 19: 2442127360,                     # Bomb, OniBomb (hellfire) -> BLAST
    15: 3092698880, 17: 4811685, 22: 3918673120,
}
BLAST_VALUE = 100.0                                    # Ajarakan's blast build-up
EM_DAMAGE = {0: 3491352192, 1: 1047696320, 2: 156526672, 3: 541445376}  # NONE/S/M/L

def set_value(dobj, v):
    dobj.value = v

class Builder:
    def __init__(self, tpl):
        self.r = tpl
        z = tpl.rsz
        rs0 = tpl.request_sets[0]
        self.root_t = z.object_table[rs0.info.request_set_userdata_index]
        self.shape_t = z.object_table[rs0.info.group_userdata_index_start]
        # template subgraph = instances referenced by the root (+ the root itself)
        lo = min(i for i in self._refs(self.root_t)) if self._refs(self.root_t) else self.root_t
        self.sub = list(range(lo, self.root_t + 1))
        self.infos, self.elems, self.objtab = [z.instance_infos[0]], {0: z.parsed_elements.get(0, {})}, []

    def _refs(self, idx, seen=None):
        from file_handlers.rsz.rsz_data_types import ObjectData, ArrayData
        seen = set() if seen is None else seen
        out = []
        for v in self.r.rsz.parsed_elements[idx].values():
            vals = v.values if isinstance(v, ArrayData) else [v]
            for x in vals:
                if isinstance(x, ObjectData) and x.value > 0 and x.value not in seen:
                    seen.add(x.value); out.append(x.value); out += self._refs(x.value, seen)
        return out

    def _clone(self, src_indices):
        """Append deep copies of template instances; return old->new index map."""
        from file_handlers.rsz.rsz_data_types import ObjectData, ArrayData
        z = self.r.rsz; remap = {}
        for i in src_indices:
            remap[i] = len(self.infos)
            self.infos.append(copy.copy(z.instance_infos[i]))
            self.elems[remap[i]] = copy.deepcopy(z.parsed_elements[i])
        for i in src_indices:
            for v in self.elems[remap[i]].values():
                for x in (v.values if isinstance(v, ArrayData) else [v]):
                    if isinstance(x, ObjectData) and x.value in remap:
                        x.value = remap[x.value]
        return remap

    def add_request_set(self, index, name, values, nshapes, prefix):
        from file_handlers.rsz.rsz_data_types import ObjectData
        remap = self._clone(self.sub)
        root = remap[self.root_t]
        E = self.elems[root]
        E['v0'].value = f'{prefix}_Attack_Req{index}\x00'
        E['v2'].value = index
        for k, v in values.items():
            obj = E[k]
            if isinstance(obj, ObjectData):                 # *_Fixed wrappers: set the wrapped _Value
                self.elems[obj.value]['_Value'].value = v
            else:
                obj.value = v
        rs_ud = len(self.objtab); self.objtab.append(root)
        start = len(self.objtab); shape_ids = []
        for k in range(nshapes):
            m = self._clone([self.shape_t]); s = m[self.shape_t]
            se = self.elems[s]
            se['v0'].value = f'{prefix}_Attack_Shape{k}\x00'
            se['v1'].value = root
            se['v2'].value = index
            self.objtab.append(s); shape_ids.append(s)
        return rs_ud, start, shape_ids

    def commit(self):
        z = self.r.rsz
        z.instance_infos = self.infos
        z.parsed_elements = self.elems
        z.object_table = self.objtab
        z.instance_hierarchy = {i: {'children': [], 'parent': None} for i in range(len(self.infos))}

def rise_values(a):
    dmg = a['_BaseDamage']
    if dmg == 0 and a['_BaseAttackElement'] == 0 and a['_BaseAttackElementValue']:
        dmg = a['_BaseAttackElementValue']                  # Rise stores some damage there (kassent's rule)
    attr = a['_HitAttr']
    angle = U(3495063552) if attr & 1 else 6 if attr & 2 else 0
    deb, debv = a['_BaseDebuffType'], a['_BaseDebuffValue']
    cond = CONDITION.get(deb, 1220034176)
    condv = BLAST_VALUE if deb in (10, 19) else float(debv)
    v = {
        '_Attack': float(dmg),
        '_DamageTypeFixed': DAMAGE_TYPE.get(a['_DamageType'], 0),
        '_DamageAngleFixed': angle,
        '_DamageAngleOffsetDeg': float(a['_DamageDegree']),
        '_GuardType': 1 if attr & 4 else 0,
        '_VersusGuardPower': float(a['_Power']),
        '_StunDamage': float(a['_BasePiyoValue']),
        '_AttackAttrFixed': ELEMENT.get(a['_BaseAttackElement'], 0),
        '_AttrValue': float(a['_BaseAttackElementValue']) if a['_BaseAttackElement'] else 0.0,
        '_AttackCond': U(cond),
        '_CondValue': condv if cond != 1220034176 else 0.0,
        '_EnemyDamageType': U(EM_DAMAGE.get(a['_BaseEm2EmDamageType'], 3491352192)),
    }
    return v

def main(rise_path, tpl_path, out_path, prefix):
    R = W.load(rise_path, RISE_REG)
    T = W.load(tpl_path, WILDS_REG)
    layer_guid, mask_guids = T.groups[0].info.layer_guid, list(T.groups[0].info.mask_guids)
    # --- groups from Rise
    groups, dropped = [], collections.Counter()
    for g in R.groups:
        g2 = copy.deepcopy(g)
        keep = []
        for s in g2.shapes:
            if '風' in s.info.name:                        # Rise wind-pressure shapes (kassent drops them)
                dropped['wind'] += 1; continue
            s.info.ignore_tag_bits = 0; s.info.status = 0; s.info.cmat_path = None
            keep.append(s)
        g2.shapes = keep
        g2.info.num_shapes = len(keep)
        g2.info.layer_guid = layer_guid
        g2.info.mask_guids = list(mask_guids); g2.info.num_mask_guids = len(mask_guids)
        groups.append(g2)
    T.groups = groups
    # --- request sets + RSZ
    B = Builder(T)
    tpl_rs = T.request_sets[0]
    new_sets, report = [], []
    for n, rs in enumerate(R.request_sets):
        a = I.inst(R, rs.instance, maxd=1)
        vals = rise_values(a)
        if GUARD_POWER is not None and vals['_Attack'] > 0:
            # 0.12.20 (shell collider only): every damaging blast guardable from any side, with a heavy guard push
            vals['_GuardType'] = 1                               # app.Hit.GUARD_TYPE.ALL_RANGE
            vals['_VersusGuardPower'] = max(vals['_VersusGuardPower'], GUARD_POWER)
        grp = groups[rs.info.group_index]
        rs_ud, start, shape_ids = B.add_request_set(n, rs.info.name, vals, len(grp.shapes), prefix)
        x = copy.copy(tpl_rs); x.info = copy.copy(tpl_rs.info)
        x.info.id = rs.info.id; x.info.field0 = rs.info.field0; x.info.request_set_index = n   # field0 = lookup ID used by tracks (150/151/161 for sets 65-67)
        x.info.name = rs.info.name; x.info.name_hash = calc_hash(rs.info.name)
        x.info.key_name = ''; x.info.key_hash = calc_hash('')
        x.info.group_index = rs.info.group_index; x.info.status = 0; x.info.shape_offset = 0
        x.info.request_set_userdata_index = rs_ud; x.info.group_userdata_index_start = start
        x.group = grp; x.shape_userdata = shape_ids; x.instance = B.objtab[rs_ud]
        new_sets.append(x)
        report.append({'id': rs.info.id, 'name': rs.info.name, 'rise': {k: a[k] for k in ('_BaseDamage', '_DamageType', '_BaseDebuffType', '_BaseDebuffValue', '_HitAttr')}, 'wilds': vals})
    # 0.12.20 (shell collider only): radius tiers. Each [source lookup ID, new lookup ID, radius] is a copy of the
    # source set (same attack values) on a new group whose only shape is a sphere of that radius at the shell's
    # origin (a zero-length capsule, like set 25), so the runtime can match a blast's hitbox to its visual size.
    import uuid
    by_f0 = {x.info.field0: (x, r) for x, r in zip(new_sets, report)}
    n = len(new_sets)
    # 0.12.24: an entry may carry a 4th value, an _Attack override; a radius of None keeps the source's shapes
    for entry in TIERS:
        src_f0, new_f0, radius = entry[:3]
        attack = entry[3] if len(entry) > 3 else None
        src, srep = by_f0[src_f0]
        tag = (f'_R{radius:g}' if radius is not None else '') + (f'_A{attack:g}' if attack is not None else '')
        g = copy.deepcopy(src.group)
        g.info.guid = uuid.uuid5(uuid.UUID(bytes=bytes(g.info.guid)), f'tier/{entry}').bytes   # deterministic (shipped copies used uuid4)
        g.info.name = f'{g.info.name}{tag}'; g.info.name_hash = calc_hash(g.info.name)
        if radius is not None:
            g.shapes = [g.shapes[0]]
            sh = g.shapes[0]
            if type(sh.shape).__name__ == 'Capsule':
                sh.shape.start = [0.0, 0.0, 0.0]; sh.shape.end = [0.0, 0.0, 0.0]
                sh.shape.radius = float(radius); sh.shape.padding = [float(radius)] * 3
            else:
                sh.shape.center = [0.0, 0.0, 0.0]; sh.shape.radius = float(radius)
        for sh in g.shapes: sh.info.guid = uuid.uuid5(uuid.UUID(bytes=bytes(sh.info.guid)), f'tier/{entry}').bytes
        g.info.num_shapes = len(g.shapes)
        groups.append(g); gi = len(groups) - 1
        vals = dict(srep['wilds'])
        if attack is not None: vals['_Attack'] = float(attack)
        rs_ud, start, shape_ids = B.add_request_set(n, f'{src.info.name}{tag}', vals, len(g.shapes), prefix)
        x = copy.copy(src); x.info = copy.copy(src.info)
        x.info.id = n; x.info.field0 = new_f0; x.info.request_set_index = n
        x.info.name = f'{src.info.name}{tag}'; x.info.name_hash = calc_hash(x.info.name)
        x.info.group_index = gi; x.info.request_set_userdata_index = rs_ud; x.info.group_userdata_index_start = start
        x.group = g; x.shape_userdata = shape_ids; x.instance = B.objtab[rs_ud]
        new_sets.append(x)
        report.append({'id': n, 'name': x.info.name, 'rise': srep['rise'], 'wilds': vals, 'tier_of': src_f0, 'radius': radius})
        n += 1
    T.groups = groups
    B.commit()
    T.request_sets = new_sets
    T.header.num_groups = len(groups); T.header.ukn_count = len(groups)
    T.header.num_request_sets = len(new_sets)
    T.header.num_user_data = sum(len(rs.shape_userdata) for rs in new_sets)
    T.header.max_request_set_id = max(rs.info.field0 for rs in new_sets)
    T.ignore_tags = None
    data = T.write(38)
    open(out_path, 'wb').write(data)
    # --- verify by reloading
    V = W.load(out_path, WILDS_REG)
    assert len(V.request_sets) == len(R.request_sets) + len(TIERS) and len(V.groups) == len(R.groups) + len(TIERS)
    for rs, rep in zip(V.request_sets, report):
        b = I.inst(V, V.rsz.object_table[rs.info.request_set_userdata_index], maxd=2)
        assert rs.info.id == rep['id'] and abs(b['_Attack'] - rep['wilds']['_Attack']) < 1e-6
        assert b['_AttackCond'] == rep['wilds']['_AttackCond'] and b['_DamageTypeFixed'] == rep['wilds']['_DamageTypeFixed']
    print(f'{out_path.split("/")[-1]}: {len(V.groups)} groups, {sum(len(g.shapes) for g in V.groups)} shapes, '
          f'{len(V.request_sets)} request sets, {len(data)} bytes; dropped {dict(dropped)}')
    return report

import os
GUARD_POWER = float(os.environ['RCOL_GUARD_POWER']) if os.environ.get('RCOL_GUARD_POWER') else None
TIERS = json.loads(os.environ.get('RCOL_TIERS', '[]'))

if __name__ == '__main__':
    rep = main(*sys.argv[1:5])
    json.dump(rep, open(sys.argv[3] + '.report.json', 'w'), ensure_ascii=False, indent=0)
