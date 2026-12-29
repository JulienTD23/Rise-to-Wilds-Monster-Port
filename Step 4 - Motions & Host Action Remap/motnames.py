import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys,json,glob,os; sys.path.insert(0,f'{SCRIPT_DIR}'); import reasy_env
from reasy_env import read_file
out={}
for p in sys.argv[2:]:
    ml=read_file(open(p,'rb').read())
    b=os.path.basename(p).split('.')[0]
    out[b]={int(e.motion_id):[getattr(e.item,'name',''),round(float(getattr(e.item,'end_frame',0) or 0),1)] for e in ml.entries}
json.dump(out,open(sys.argv[1],'w'),ensure_ascii=False,indent=0)
for b,d in out.items(): print(b,len(d),list(d.items())[:6])
