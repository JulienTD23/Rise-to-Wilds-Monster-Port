"""Export a Rise motfsm2 completely: nodes, children, start states, transitions (+conditions), actions (+fields)."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json, collections; sys.path.insert(0,f'{SCRIPT_DIR}'); import reasy_env, rcol_wilds as W
from file_handlers.bhvt.files import read_resource
from file_handlers.bhvt.rsz_blocks import RszBlocks
from file_handlers.bhvt.references import object_ref, action_objects
from file_handlers.rsz.rsz_data_types import ObjectData, ArrayData
p, out = sys.argv[1], sys.argv[2]
reg=W.registry(f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
res=read_resource(open(p,'rb').read(),p,RszBlocks(reg,'MHRise',p)); t=res.model.tree
amap=action_objects(t)
def tn(z,i): return reg.get_type_info(z.instance_infos[i].type_id)['name']
def val(z,v,depth=0):
    if isinstance(v,ArrayData): return [val(z,x,depth) for x in v.values]
    if isinstance(v,ObjectData):
        if v.value<=0 or depth>10: return None
        f=z.parsed_elements[v.value]; return {'$t':tn(z,v.value), **{k:val(z,x,depth+1) for k,x in f.items()}}
    x=getattr(v,'value',None)
    if isinstance(x,(bytes,bytearray)): return x.hex()
    if hasattr(x,'hex') and not isinstance(x,(int,float)): return str(x)
    return x
def obj(field, value):
    if value in (-1, None): return None
    r=object_ref(t, field, value)
    if not r: return {'$missing': value}
    z=t.blocks[r[0]]; inst=z.object_table[r[1]]
    return {'$t':tn(z,inst), **{k:val(z,x) for k,x in z.parsed_elements[inst].items()}}
def act(a,ex):
    r=amap.get((a,ex)) or amap.get((a,0))
    if not r: return {'$missing':a}
    z=t.blocks[r[0]]; inst=z.object_table[r[1]]
    return {'$t':tn(z,inst), **{k:val(z,x) for k,x in z.parsed_elements[inst].items()}}
nodes=[]
for n in t.nodes:
    nodes.append(dict(id=n.id, ex=n.ex_id, name=n.name, children=[[a,b] for a,b in zip(n.children, n.children_ex or [0]*len(n.children))], child_conds=[obj('conditions',c) for c in n.conditions],
        start=[[a,b] for a,b in zip(n.start_states, n.start_states_ex or [0]*len(n.start_states))], start_conds=[obj('transitions',c) for c in n.start_transitions],
        selector=obj('selector_id', n.selector_id),
        actions=[act(a,e) for a,e in zip(n.actions, n.actions_ex or [0]*len(n.actions))],
        trans=[dict(to=[s,sx], cond=obj('transitions',c), events=[obj('transition_events',e) for e in ev] if ev else []) for s,sx,c,ev in zip(n.states, n.states_ex or [0]*len(n.states), n.transitions, n.transition_events or [[]]*len(n.states))],
        all_trans=[dict(to=[s,sx], cond=obj('transitions',c)) for s,sx,c in zip(n.all_states, n.all_states_ex or [0]*len(n.all_states), n.all_transitions)],
        is_end=n.is_end, is_branch=n.is_branch))
json.dump(nodes, open(out,'w'), default=str)
c=collections.Counter()
for n in nodes:
    for tr in n['trans']+n['all_trans']:
        if tr['cond']: c['C '+tr['cond']['$t']]+=1
    for a in n['actions']: c['A '+a.get('$t','?')]+=1
for k,v in c.most_common(80): print(v,k)
