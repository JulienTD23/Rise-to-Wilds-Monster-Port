"""REasy-backed .user file editing: load, clone instance subgraphs, set fields, rebuild."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, copy, uuid; sys.path.insert(0, f'{SCRIPT_DIR}'); import reasy_env
from file_handlers.rsz.rsz_file import RszFile
from file_handlers.rsz.rsz_data_types import ObjectData, ArrayData, GuidData
import rcol_wilds as W

def load(path, reg):
    z = RszFile(); z.type_registry = W.registry(reg); z.filepath = path
    z.read(open(path, 'rb').read())
    return z

def tname(z, i):
    return z.type_registry.get_type_info(z.instance_infos[i].type_id)['name']

def guid(raw_hex=None, name=None, ns=uuid.UUID('5f1d3c2a-8b8e-4a51-9c37-3a3b2f6d0089')):
    u = uuid.uuid5(ns, name) if name else uuid.UUID(bytes_le=bytes.fromhex(raw_hex))
    return u

def set_guid(dobj, u):
    dobj.raw_bytes = u.bytes_le; dobj.guid_str = str(u)

class Graph:
    """Builds a fresh instance list from template instances (children before parents)."""
    def __init__(self, tpl):
        self.t = tpl
        self.infos = [tpl.instance_infos[0]]
        self.elems = {0: tpl.parsed_elements.get(0, {})}
        self.userdata = []          # (template RSZUserDataInfo, new index, path)

    def _refs(self, fields):
        for v in fields.values():
            for x in (v.values if isinstance(v, ArrayData) else [v]):
                if isinstance(x, ObjectData) and x.value > 0:
                    yield x

    def clone(self, idx, deep=True, keep_arrays=True):
        """Copy template instance idx (and, if deep, every object it references) into the graph."""
        f = copy.deepcopy(self.t.parsed_elements[idx])
        if deep:
            for x in self._refs(f):
                x.value = self.clone(x.value, True)
        if not keep_arrays:
            for v in f.values():
                if isinstance(v, ArrayData) and v.values and isinstance(v.values[0], ObjectData):
                    v.values = []
        new = len(self.infos)
        self.infos.append(copy.copy(self.t.instance_infos[idx])); self.elems[new] = f
        return new

    def dup(self, gidx):
        """Duplicate an instance already in the graph (shallow in references)."""
        new = len(self.infos)
        self.infos.append(copy.copy(self.infos[gidx])); self.elems[new] = copy.deepcopy(self.elems[gidx])
        return new

    def add_userdata(self, tpl_idx, path=None):
        """Re-create an external-userdata reference (template instance tpl_idx), optionally re-pathed."""
        rui = copy.copy(self.t._rsz_userdata_dict[tpl_idx])
        new = len(self.infos)
        self.infos.append(copy.copy(self.t.instance_infos[tpl_idx])); self.elems[new] = {}
        self.userdata.append((rui, new, path or self.t._rsz_userdata_str_map[self.t._rsz_userdata_dict[tpl_idx]]))
        return new

    def fields(self, i):
        return self.elems[i]

    def obj_list(self, i, field, children):
        arr = self.elems[i][field]
        proto = ObjectData(0, '') if not arr.values else copy.copy(arr.values[0])
        arr.values = []
        for c in children:
            o = copy.copy(proto); o.value = c; arr.values.append(o)

    def commit(self, root):
        z = self.t
        z.instance_infos = self.infos
        z.parsed_elements = self.elems
        z.object_table = [root]
        z.instance_hierarchy = {i: {'children': [], 'parent': None} for i in range(len(self.infos))}
        z.rsz_userdata_infos = []; z._rsz_userdata_dict = {}; z._rsz_userdata_str_map = {}
        for rui, idx, path in self.userdata:
            rui.instance_id = idx
            z.rsz_userdata_infos.append(rui); z._rsz_userdata_dict[idx] = rui; z._rsz_userdata_str_map[rui] = path
        z._rsz_userdata_set = set(z._rsz_userdata_dict)
        return z.build()
