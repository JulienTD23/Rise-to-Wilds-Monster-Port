"""Rise action numbers -> motion-FSM states, for build_moveset.py.

  python rise_actno.py FSM_JSON OUT_JSON

Input: the whole motion FSM as JSON (rise_fsm_export.py). Rise's AI asks for an action by category and number
("Attack 31"); the FSM's ActNoSwitchState nodes branch to the state for each number through conditions named
Em089<Category>ActionNo with an _ActionNo field. Output: {"Attack": {"31": [[node id, ex id], "HeatEndBite"], ...},
"Move": {...}, ...}. For another monster, change the condition prefix (Em089) below.
"""
import sys, json, re, collections

fsm_path, out_path = sys.argv[1], sys.argv[2]
PREFIX = 'Em089'
F = json.load(open(fsm_path))
by = {(n['id'], n['ex']): n for n in F}
rx = re.compile(r'\.%s(\w+?)ActionNo$' % PREFIX)
out = collections.defaultdict(dict)
dup = collections.Counter()
for n in F:
    if n['name'] != 'ActNoSwitchState':
        continue
    for tr in n['trans']:
        c = tr['cond']
        m = c and rx.search(c['$t'])
        if not m:
            continue
        cat, no = m.group(1), str(c.get('_ActionNo'))
        tgt = by.get(tuple(tr['to']))
        if tgt is None:
            continue
        if no in out[cat]:
            dup[cat] += 1
            continue
        out[cat][no] = [list(tr['to']), tgt['name']]
# kept in the FSM's own transition order: build_moveset.py numbers the programs in this order
json.dump(out, open(out_path, 'w'), indent=1)
print({k: len(v) for k, v in out.items()}, 'duplicates skipped:', dict(dup))
