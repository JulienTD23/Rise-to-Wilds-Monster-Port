"""Walk Rise ThinkData references from given roots; report files, ActionSet uses, condition/action types."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import json, sys, collections, re
D = json.load(open(f'{PORT_ROOT}/out/rise_em089_ai.json'))
idx = {}
for k in D: idx[k.split('/')[-1].rsplit('.',1)[0]] = k   # 'em089_act_004.user' -> key
# act tables are also referenced indirectly by RoutineLotSet ActionTableData(category,tableNo)
CAT = {0:'action/em089_act_%03d.user', 1:'combo/em089_combo_%03d.user', 2:'routine', 3:'damage/em089_damage_%03d.user', 4:None}
def table_key(cat, no):
    pat = {0:'em089_act_%03d.user', 1:'em089_combo_%03d.user'}.get(cat)
    return idx.get(pat % no) if pat else None
roots = sys.argv[1:]
seen, order = set(), []
acts = collections.Counter(); conds = collections.Counter(); asets = collections.Counter()
def walk_obj(o, src):
    if isinstance(o, dict):
        if '$ref' in o:
            r = idx.get(o['$ref'].split('/')[-1])
            if r: visit(r)
            return
        t = o.get('$t','')
        if t.endswith('ConditionInfo') and '_TransitionActTbl' in o:
            a = o['_TransitionActTbl']; r = table_key(a.get('_Category',0), a.get('_TableNo',0))
            if r: visit(r)
        for v in o.values(): walk_obj(v, src)
    elif isinstance(o, list):
        for v in o: walk_obj(v, src)
def visit(k):
    if k in seen: return
    seen.add(k); order.append(k)
    for root in D[k]:
        if not root: continue
        for st in root.get('_StateList', []):
            for a in st['_ActionList']:
                t = a['$t'].split('.')[-1]; acts[t] += 1
                if 'ActionSet' in t and 'TableSet' not in t: asets[(t, a.get('_ActionNo'))] += 1
            for c in st['_ConditionList']:
                conds[c['_Condition']['$t'].split('.')[-1]] += 1
        walk_obj(root, k)
for r in roots: visit(idx[r] if r in idx else r)
print(len(order), 'files')
print('ACTIONS', acts.most_common())
print('CONDS', conds.most_common())
by = collections.defaultdict(list)
for (t, n), c in sorted(asets.items(), key=lambda x: (x[0][0], x[0][1] or 0)): by[t].append(n)
for t, l in by.items(): print(t, len(l), l)
json.dump(order, open(f'{PORT_ROOT}/out/rise_mr_reach.json','w'), indent=0)
