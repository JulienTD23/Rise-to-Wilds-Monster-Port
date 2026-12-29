import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys
sys.path.insert(0, f'{PORT_ROOT}/tools/REasy')
from file_handlers.motion.decode import read_file
from file_handlers.motion.encode import write_file
