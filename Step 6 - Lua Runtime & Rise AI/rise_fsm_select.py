"""Dump how Rise motfsm2 selects Attack sub-states: child conditions of a node."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json; sys.path.insert(0,f'{SCRIPT_DIR}'); import reasy_env, rcol_wilds as W
from file_handlers.bhvt.files import read_resource
from file_handlers.bhvt.rsz_blocks import RszBlocks
from file_handlers.bhvt.references import object_ref
from file_handlers.rsz.rsz_data_types import ObjectData, ArrayData
p=sys.argv[1]; target=sys.argv[2]
reg=W.registry(f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
res=read_resource(open(p,'rb').read(),p,RszBlocks(reg,'MHRise',p)); t=res.model.tree
n=next(x for x in t.nodes if x.name==target)
print({k:(v if not isinstance(v,list) else v[:12]) for k,v in vars(n).items()})
print('blocks', list(t.blocks))
def tn(z,i): return reg.get_type_info(z.instance_infos[i].type_id)['name']
def val(z,v,depth=0):
    if isinstance(v,ArrayData): return [val(z,x,depth) for x in v.values]
    if isinstance(v,ObjectData):
        if v.value<=0 or depth>8: return None
        f=z.parsed_elements[v.value]; return {'$t':tn(z,v.value), **{k:val(z,x,depth+1) for k,x in f.items()}}
    x=getattr(v,'value',None); return x.hex() if isinstance(x,(bytes,bytearray)) else x
def obj(field, value):
    r=object_ref(t, field, value)
    if not r: return None
    z=t.blocks[r[0]]; inst=z.object_table[r[1]]
    return {'$t':tn(z,inst), **{k:val(z,x) for k,x in z.parsed_elements[inst].items()}}
byid={x.id:x for x in t.nodes}
print('selector:', json.dumps(obj('selector_id', n.selector_id), default=str)[:3000])
for c in n.children[:200]:
    cn=byid.get(c); print(' child', cn.name if cn else c)
print('=====')
s=byid[n.start_states[0]]; print('start', s.name, {k:(v[:6] if isinstance(v,list) else v) for k,v in vars(s).items() if k not in('name',)})
for i,(st,tr) in enumerate(zip(s.states, s.transitions)):
    if i>=8: break
    print(' ->', byid[st].name if st in byid else st, json.dumps(obj('transitions', tr) if tr!=-1 else None, default=str)[:700])
