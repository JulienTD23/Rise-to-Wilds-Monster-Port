"""Run scripts/sim_moveset.lua (or another sim file) under Lua 5.4 via lupa: sim_moveset.py [sim.lua] [args...]"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys
from lupa import lua54
L = lua54.LuaRuntime(unpack_returned_tuples=True)
args = sys.argv[1:]
path = f'{SCRIPT_DIR}/sim_moveset.lua'
if args and args[0].endswith('.lua'):
    path = args.pop(0)
chunk = L.execute('return function(p, ...) return assert(loadfile(p))(...) end')
chunk(path, *args)
