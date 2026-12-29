import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, json; sys.path.insert(0,f'{SCRIPT_DIR}')
import rszparse
T=rszparse.load(f'{PORT_ROOT}/ref/rszmhwilds_v38.json')
raw=json.load(open(f'{PORT_ROOT}/tools/REasy/resources/data/dumps/rszmhwilds.json'))
n=0
for k,v in raw.items():
    if k=='metadata' or not isinstance(v,dict): continue
    nm=v.get('name','')
    if nm.startswith(('via.effect.script.','app.EPV')):
        h=int(k,16)
        if h in T and T[h]['fields']!=v['fields']: T[h]=v; n+=1
print('types overridden', n)
buf=open(sys.argv[1],'rb').read()
out,end,ln=rszparse.parse(buf,T)
print('parsed', len(out), 'end', end, 'len', ln)
# map container names (GameObject names?) -> element resources
names=[(k,o[1]) for k,o in enumerate(out) if o and o[0]=='via.effect.script.EPVStandardData']
for k,v in names:
    print('EPVStandardData', k, {kk:(vv if not isinstance(vv,list) else vv[:6]) for kk,vv in v.items()})
for k,o in enumerate(out):
    if o and o[0]=='via.effect.script.EPVStandardData.Element':
        v=o[1]; print(k, 'ID',v.get('ID'),'Trigger',v.get('TriggerId'), v.get('Resources'), 'Joint', v.get('JointName'), 'Loop', v.get('LoopFrame'), 'Life', v.get('LifeFrame'))
print('-----')
gos=[(k,o[1].get('v0') or o[1].get('Name')) for k,o in enumerate(out) if o and o[0]=='via.GameObject']
def owner(k):
    nxt=[g for g in gos if g[0]>k]
    return nxt[0][1] if nxt else None
for k,o in enumerate(out):
    if o and o[0]=='app.EPVExpertCommonData':
        els=o[1].get('Elements') or o[1].get('ElementList') or []
        res=[]
        for e in els:
            ev=out[e][1] if e < len(out) and out[e] else {}
            res.append((ev.get('ID'), [r.split('/')[-1] for r in (ev.get('Resources') or ev.get('Resource') or [])] if isinstance(ev.get('Resources') or ev.get('Resource'), list) else ev.get('Resources') or ev.get('Resource'), ev.get('LoopFrame'), ev.get('EndType')))
        print(owner(k), res)
print('=====')
aja=json.load(open(f'{PORT_ROOT}/out/ajarakan_effects.json'))
bytag={v['tag'][0]:k for k,v in aja.items() if v['tag']}
for k,o in enumerate(out):
    if o and o[0]=='app.EPVExpertCommonData':
        v=o[1]; th=v.get('TagNameHash')
        th = th if isinstance(th,int) else (out[th][1].get('_Hash') if isinstance(th,int) and out[th] else th)
        els=v.get('Elements') or []
        res=[ [r.split('/')[-1] for r in out[e][1].get('Resources')] for e in els]
        print(th, bytag.get(th), res)
print('#####')
for k,o in enumerate(out):
    if o and o[0]=='app.EPVExpertCommonData' and o[1].get('TagNameHash') in (3279635296,3392638437,587314575,3724031207,63229856,2071594939):
        v=o[1]
        print(bytag.get(v['TagNameHash']), 'cat', v.get('CategoryID_Fixed'), 'type', v.get('TypeID_Fixed'))
        for e in v['Elements']:
            ev=out[e][1]
            print('   ID', ev['ID'], ev['Resources'][0].split('/')[-1], 'trig', ev['TriggerId'], 'life', ev['LifeFrame'], 'end', ev['EndType'], 'loop', ev['LoopFrame'], 'relation', ev['RelationType'], 'joint', ev['JointName'], 'scale', ev['Scale'])
