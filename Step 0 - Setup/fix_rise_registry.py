"""Patch the community Rise RSZ template (rszmhrise.json) where it doesn't match Magnamalo's files.

  python fix_rise_registry.py rszmhrise.json rszmhrise_fixed.json

rszmhrise.json comes from https://github.com/alphazolam/RE_RSZ. Its EnemyActionTuneVariationData lists only
_VariationDataID; the game's files also carry five value-type lists (inline structs, one per parameter type), so
em089_actiontune_data.user (pounce distances and frames that build_moveset.py reads) can't be parsed without this.
Every file in a set is checked afterwards with check(): each instance's fields must end exactly where the next begins.
"""
import sys, json

VAR = 'snow.enemy.EnemyActionTuneData.EnemyActionTuneActionData.EnemyActionTuneVariationData'
PARAM = VAR + '.EnemyActionTuneParam`1<%s>'
LISTS = [('_FloatParamList', 'System.Single'), ('_IntParamList', 'System.Int32'), ('_UIntParamList', 'System.UInt32'),
         ('_Vec3ParamList', 'via.vec3'), ('_BoolParamList', 'System.Boolean')]


def patch(d):
    byname = {v['name']: (k, v) for k, v in d.items()}
    k, t = byname[VAR]
    names = [f['name'] for f in t['fields']]
    added = []
    for fname, vt in LISTS:
        if fname in names:
            continue
        assert PARAM % vt in byname, PARAM % vt
        t['fields'].append({'align': 4, 'array': True, 'name': fname, 'native': False,
                            'original_type': PARAM % vt, 'size': 0, 'type': 'Struct'})
        added.append(fname)
    return added


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    d = json.load(open(src))
    print('added to', VAR.split('.')[-1], patch(d))
    json.dump(d, open(dst, 'w'), indent='\t')
