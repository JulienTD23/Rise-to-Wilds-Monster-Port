"""Extract Rise motion-FSM state paths and the motions each state plays (bank, id)."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json, collections; sys.path.insert(0,f'{SCRIPT_DIR}'); import reasy_env, rcol_wilds as W
from file_handlers.bhvt.files import read_resource
from file_handlers.bhvt.rsz_blocks import RszBlocks
from file_handlers.bhvt.references import action_objects
from file_handlers.rsz.rsz_data_types import ObjectData, ArrayData
p, out = sys.argv[1], sys.argv[2]
reg=W.registry(f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
res=read_resource(open(p,'rb').read(),p,RszBlocks(reg,'MHRise',p)); t=res.model.tree
amap=action_objects(t)
def tn(z,i): return reg.get_type_info(z.instance_infos[i].type_id)['name']
def val(z,v,depth=0):
    if isinstance(v,ArrayData): return [val(z,x,depth) for x in v.values]
    if isinstance(v,ObjectData):
        if v.value<=0 or depth>8: return None
        f=z.parsed_elements[v.value]; return {'$t':tn(z,v.value).split('.')[-1], **{k:val(z,x,depth+1) for k,x in f.items()}}
    x=getattr(v,'value',None); return x.hex() if isinstance(x,(bytes,bytearray)) else x
from file_handlers.bhvt.tree_codec import _parents
links=_parents(t)
def path(n):
    out=[n.name]
    while (p:=links.get(id(n))) is not None: out.append(p.name); n=p
    return '/'.join(reversed(out))
def motids(o, acc):
    if isinstance(o,dict):
        if o.get('$t')=='MotID': acc.append((o.get('_BankID') if '_BankID' in o else o.get('_Bank'), o.get('_MotionID') if '_MotionID' in o else o.get('_Mot'), {k:v for k,v in o.items() if k!='$t'}))
        for v in o.values(): motids(v,acc)
    elif isinstance(o,list):
        for v in o: motids(v,acc)
states=[]
for n in t.nodes:
    if not n.actions: continue
    acc=[]; kinds=[]
    for a,ex in zip(n.actions, n.actions_ex if n.actions_ex else [0]*len(n.actions)):
        ref=amap.get((a,ex)) or amap.get((a,0))
        if not ref: continue
        block,index=ref; z=t.blocks[block]; inst=z.object_table[index]; name=tn(z,inst).split('.')[-1]
        kinds.append(name)
        if 'Motion' in name or 'Mot' in name:
            f={k:val(z,x) for k,x in z.parsed_elements[inst].items()}
            if f.get('_PlayType',0)==0 and 'v3_BankID' in f:
                acc.append((f['v3_BankID'], f['v4_MotionID'], {'slot':'direct','loop':f.get('_IsLoop'),'mirror':f.get('v7_Mirror')}))
            else:
                motids(f.get('_MotInfo'), acc)
    real=[x for x in acc if (x[0],x[1])!=(0,0)]
    if acc: states.append({'path':path(n),'name':n.name,'actions':kinds,'motions':real or acc[:1]})
json.dump(states,open(out,'w'),indent=0,default=str)
print(len(states),'states with motions; sample:')
for s in states[:6]: print(' ',s['path'],s['motions'][:2])
