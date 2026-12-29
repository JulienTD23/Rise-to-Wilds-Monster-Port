import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, collections; sys.path.insert(0,f'{SCRIPT_DIR}'); import rcol_wilds as W
def val(v):
    from file_handlers.rsz.rsz_data_types import ArrayData, ObjectData, StructData, UserDataData
    if isinstance(v, ArrayData): return [val(x) for x in v.values]
    if isinstance(v, ObjectData): return ('obj', v.value)
    if isinstance(v, StructData): return [{k: val(x) for k, x in e.items()} for e in v.values] if hasattr(v,'values') else '?'
    if hasattr(v, 'value'): 
        x = v.value
        return x.hex() if isinstance(x, (bytes, bytearray)) else x
    for a in ('guid_le', 'raw', 'raw_bytes', 'data', 'bytes'):
        if hasattr(v, a):
            x = getattr(v, a)
            return x.hex() if isinstance(x, (bytes, bytearray)) else str(x)
    return type(v).__name__
def inst(r, idx, depth=0, maxd=2):
    ii = r.rsz.instance_infos[idx]
    name = r.type_registry.get_type_info(ii.type_id)['name'] if r.type_registry.get_type_info(ii.type_id) else hex(ii.type_id)
    f = r.rsz.parsed_elements.get(idx, {})
    out = {'$type': name}
    for k, v in f.items():
        x = val(v)
        if isinstance(x, tuple) and x[0] == 'obj' and depth < maxd and x[1] > 0:
            x = inst(r, x[1], depth + 1, maxd)
            if set(x) <= {'$type', '_Value'}: x = x.get('_Value')
        out[k] = x
    return out
if __name__ == '__main__':
    path, reg = sys.argv[1], sys.argv[2]; which = [int(x) for x in sys.argv[3].split(',')]
    r = W.load(path, reg)
    for w in which:
        rs = r.request_sets[w]
        root = rs.instance if isinstance(rs.instance, int) else None
        print('== rset', rs.info.id, rs.info.name, '| group', rs.group.info.name, 'shapes', len(rs.group.shapes), '| root idx', root, 'shape ud', rs.shape_userdata[:3])
        if root: print(inst(r, root))
        if rs.shape_userdata and isinstance(rs.shape_userdata[0], int): print(' shape0 ud', inst(r, rs.shape_userdata[0]))
