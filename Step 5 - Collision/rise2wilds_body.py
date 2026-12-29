"""Convert Rise em089 body rcol (hurtboxes/press) to Wilds v38, linked to the generated Param_Parts.

Template: templates/body_template.rcol.38 (PressParam / DamageParamEm request sets, layer GUIDs,
whole-body fallback). Shapes come from Rise. Each Rise damage request set is split by hitzone:
main-hitzone shapes -> the part, secondary hitzones -> the part's weak point (Doshaguma's tongue
pattern); Rise hellfire bonus shapes (おまけ) are dropped because hellfire now switches the part
hitzone (Custom1). Rise sensor request sets go to the sensor rcol instead.

Usage: rise2wilds_body.py RISE_BODY_RCOL TEMPLATE_BODY38 PARTS_MAP OUT_BODY38 PREFIX
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, copy, json, uuid
sys.path.insert(0, f'{SCRIPT_DIR}')
import rcol_wilds as W, rcol_inspect as I
from rise2wilds_rcol import RISE_REG, WILDS_REG
from file_handlers.rcol.rcol_structures import calc_hash
from file_handlers.rsz.rsz_data_types import ObjectData

PRIORITY = {0: 6, 1: 7, 2: 6, 3: 6, 4: 7, 5: 6, 6: 8}   # per Rise part group (Doshaguma-like)
WEAK_PRIORITY = 5
SENSOR_NAMES = ('罠センサ', '敵リアクションセンサ', '汎用センサ', 'カメラ押し')

class MultiBuilder:
    def __init__(self, tpl):
        self.r = tpl; z = tpl.rsz
        self.infos, self.elems, self.objtab = [z.instance_infos[0]], {0: z.parsed_elements.get(0, {})}, []

    def _sub(self, root):
        from file_handlers.rsz.rsz_data_types import ArrayData
        out, stack = set(), [root]
        while stack:
            i = stack.pop()
            for v in self.r.rsz.parsed_elements[i].values():
                for x in (v.values if isinstance(v, ArrayData) else [v]):
                    if isinstance(x, ObjectData) and x.value > 0 and x.value not in out:
                        out.add(x.value); stack.append(x.value)
        return sorted(out) + [root]

    def _clone(self, src):
        from file_handlers.rsz.rsz_data_types import ArrayData
        z = self.r.rsz; remap = {}
        for i in src:
            remap[i] = len(self.infos); self.infos.append(copy.copy(z.instance_infos[i]))
            self.elems[remap[i]] = copy.deepcopy(z.parsed_elements[i])
        for i in src:
            for v in self.elems[remap[i]].values():
                for x in (v.values if isinstance(v, ArrayData) else [v]):
                    if isinstance(x, ObjectData) and x.value in remap: x.value = remap[x.value]
        return remap

    def add(self, tpl_rs, index, nshapes, prefix, edit):
        z = self.r.rsz
        root_t = z.object_table[tpl_rs.info.request_set_userdata_index]
        shape_t = z.object_table[tpl_rs.info.group_userdata_index_start]
        remap = self._clone(self._sub(root_t)); root = remap[root_t]
        E = self.elems[root]
        E['v0'].value = f'{prefix}_Body_Req{index}\x00'; E['v2'].value = index
        edit(self, E)
        rs_ud = len(self.objtab); self.objtab.append(root)
        start = len(self.objtab); ids = []
        for k in range(nshapes):
            s = self._clone([shape_t])[shape_t]; se = self.elems[s]
            se['v0'].value = f'{prefix}_Body_Shape{k}\x00'; se['v1'].value = root; se['v2'].value = index
            self.objtab.append(s); ids.append(s)
        return rs_ud, start, ids

    def commit(self):
        z = self.r.rsz
        z.instance_infos, z.parsed_elements, z.object_table = self.infos, self.elems, self.objtab
        z.instance_hierarchy = {i: {'children': [], 'parent': None} for i in range(len(self.infos))}

def main(rise_path, tpl_path, map_path, out_path, prefix):
    R = W.load(rise_path, RISE_REG); T = W.load(tpl_path, WILDS_REG); M = json.load(open(map_path))
    kinds = {}
    for rs in T.request_sets:
        t = I.inst(T, T.rsz.object_table[rs.info.request_set_userdata_index], maxd=1)['$type'].split('.')[-1]
        part = I.inst(T, T.rsz.object_table[rs.info.request_set_userdata_index], maxd=2).get('_Parts', {})
        key = 'press' if t == 'PressParam' and rs.info.id == 0 else 'empress' if t == 'PressParam' else \
              'fallback' if isinstance(part, dict) and part.get('_PartsDataGuid', '').strip('0') == '' else 'damage'
        kinds.setdefault(key, rs)
    B = MultiBuilder(T)
    groups, sets = [], []

    def add_set(kind, name, shapes, edit):
        tpl_rs = kinds[kind]
        g = copy.deepcopy(tpl_rs.group)
        g.shapes = shapes; g.info.num_shapes = len(shapes)
        g.info.name = name; g.info.name_hash = calc_hash(name)
        g.info.guid = uuid.uuid5(uuid.NAMESPACE_URL, f'MagnamaloPort/body/{name}/{len(groups)}').bytes_le
        n = len(sets)
        rs_ud, start, ids = B.add(tpl_rs, n, len(shapes), prefix, edit)
        x = copy.copy(tpl_rs); x.info = copy.copy(tpl_rs.info)
        x.info.id = n; x.info.field0 = n; x.info.request_set_index = n
        x.info.name = name; x.info.name_hash = calc_hash(name); x.info.key_name = ''; x.info.key_hash = calc_hash('')
        x.info.group_index = len(groups); x.info.status = 0
        x.info.request_set_userdata_index = rs_ud; x.info.group_userdata_index_start = start
        x.group = g; x.shape_userdata = ids; x.instance = B.objtab[rs_ud]
        groups.append(g); sets.append(x)

    def damage(guid, category, priority):
        def edit(b, E):
            p = b.elems[E['_Parts'].value]
            raw = uuid.UUID(guid).bytes_le if guid else b'\0' * 16
            p['_PartsDataGuid'].raw_bytes = raw; p['_PartsDataGuid'].guid_str = guid or '00000000-0000-0000-0000-000000000000'
            p['_Category'].value = category
            b.elems[E['_PriorityFixed'].value]['_Value'].value = priority
        return edit

    def clean(shapes):
        out = []
        for s in shapes:
            s = copy.deepcopy(s); s.info.ignore_tag_bits = 0; s.info.status = 0; s.info.cmat_path = None; out.append(s)
        return out

    report = []
    for rs in R.request_sets:
        name = rs.info.name
        root = I.inst(R, rs.instance, maxd=1) if isinstance(rs.instance, int) else {}
        if any(k in name for k in SENSOR_NAMES):
            continue
        if rs.info.id == 0:
            add_set('press', name, clean(rs.group.shapes), lambda b, E: None); report.append((name, 'press', len(rs.group.shapes))); continue
        if '敵同士' in name:
            add_set('empress', name, clean(rs.group.shapes), lambda b, E: None); report.append((name, 'enemy press', len(rs.group.shapes))); continue
        g = root.get('_Group')
        if g is None or str(g) not in M['parts']:
            report.append((name, 'SKIPPED', len(rs.group.shapes))); continue
        part = M['parts'][str(g)]
        by_meat = {}
        for s in rs.group.shapes:
            if 'おまけ' in s.info.name:
                continue
            by_meat.setdefault(I.inst(R, s.instance, maxd=1)['_Meat'], []).append(s)
        for meat, shapes in sorted(by_meat.items(), key=lambda kv: kv[0] != part['main_meat']):
            wp = M['weak_points'].get(f'{g}:{meat}')
            if meat == part['main_meat'] or wp is None:
                add_set('damage', name, clean(shapes), damage(part['guid'], 0, PRIORITY.get(int(g), 6)))
                report.append((name, f"part {part['name']}", len(shapes)))
            else:
                add_set('damage', f'{name}_弱点{meat}', clean(shapes), damage(wp, 1, WEAK_PRIORITY))
                report.append((name, f"weak point {part['name']}/meat {meat}", len(shapes)))
    fb = kinds['fallback']
    add_set('fallback', fb.info.name, copy.deepcopy(fb.group.shapes), lambda b, E: None); report.append(('fallback', 'whole body', len(fb.group.shapes)))

    B.commit()
    T.groups, T.request_sets = groups, sets
    T.header.num_groups = T.header.ukn_count = len(groups); T.header.num_request_sets = len(sets)
    T.header.num_user_data = sum(len(x.shape_userdata) for x in sets)
    T.header.max_request_set_id = max(x.info.field0 for x in sets)
    T.ignore_tags = None
    data = T.write(38); open(out_path, 'wb').write(data)
    V = W.load(out_path, WILDS_REG)
    assert len(V.request_sets) == len(sets)
    for x in report: print('  ', x)
    print(f'{out_path.split("/")[-1]}: {len(V.groups)} groups, {sum(len(g.shapes) for g in V.groups)} shapes, {len(V.request_sets)} request sets, {len(data)} bytes')

if __name__ == '__main__':
    main(*sys.argv[1:6])
