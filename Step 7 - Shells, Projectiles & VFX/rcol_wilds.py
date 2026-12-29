"""REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys; sys.path.insert(0,f'{SCRIPT_DIR}'); import reasy_env
from file_handlers.rcol import rcol_structures as RS
from file_handlers.rcol import rcol_file as RF
from file_handlers.rcol.rcol_file import RcolFile
from utils.type_registry import TypeRegistry

def _as27(fn):
    def wrap(self, h):
        v = h.file_version
        if v == 28: h.file_version = 27
        try: return fn(self, h)
        finally: h.file_version = v
    return wrap
RS.RcolShapeInfo.do_read = _as27(RS.RcolShapeInfo.do_read)
RS.RcolShapeInfo.do_write = _as27(RS.RcolShapeInfo.do_write)

_regs = {}
def registry(path):
    if path not in _regs: _regs[path] = TypeRegistry(path)
    return _regs[path]

def load(path, reg_json, version=None):
    r = RcolFile(); r.type_registry = registry(reg_json)
    v = version or int(path.rsplit('.', 1)[-1])
    r.read(open(path, 'rb').read(), file_version=v, file_path=path)
    return r
