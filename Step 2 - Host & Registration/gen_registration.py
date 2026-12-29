"""EnemyRegistry declaration, User Data Extension patches and the main quest for a ported monster.

  python gen_registration.py MONSTER_JSON [OUT_REFRAMEWORK_DIR]

Fills the templates in registration/ (next to this script) from MONSTER_JSON (registration/magnamalo.monster.json is
this port's). The templates are a complete, working set for one large monster on a host variant:
  enemy.template.json        EnemyRegistry: fixed ID, enum name, icon, the field-guide and HUD texts
  ude.template.json          User Data Extension: package list, parameter sets, difficulty rates, size, weakness,
                             appearance stages, rewards, icon, battle-music define, bad-condition presets
  camera.template.json       camera settings for the new fixed ID
  quest.raw/ext.template.json  Permanent Event Quest: a one-on-one quest on one stage
They began as the structure of kassent's Wilds Thunderlord Zinogre registration (the first working one) and are
this port's released files with every monster-specific value turned into a ${TOKEN}:

  ${FIXED_ID}  fixed_id          the new app.EnemyDef.ID_Fixed (pick one no other mod uses; 9000xx is the convention)
  ${ENUM}, ${ENUM_CAP}, ${ENUM_LOW}  enum (EM0152_00_1: the host's species + a variant number no vanilla monster uses)
  ${MSG_KEY}   message_key       suffix of the EnemyText_* message keys
  ${QUEST_ID}  quest_id          quest number; also prefixes the quest's message GUIDs
  ${TEXTS:K}   texts[K]          {lang: text} or {"en": text}; missing languages fall back to English
  ${QUEST_TITLE} / _CLIENT / _DETAIL / ${SPAWN_POS}   quest.title / client / detail / spawn_pos
  ${BASE_SIZE}, ${WEAK_FIRE} ... ${WEAK_DRAGON}, ${MUSIC_STATE}, ${RIDE_PRESET}   base_size, weakness, music_state
               (the Wwise state build_music_bank.py adds; 0 = shared battle music), ride_preset (a vanilla
               EmParamGuid_RidePriset GUID: use your host's)
  ${GUID:gNN}  guids[gNN]        this mod's own GUIDs; any not listed are made as uuid5(name, key), so two ports
                                 never share one
Values the templates keep as they are (edit the template if your monster differs): the difficulty-rate rows, the
appearance stage (Wounded Hollow), the reward table path pattern, the camera values, and the quest's stage, time
and weather. gen_quest_variants.py makes more quests from the main one.
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import json, os, re, sys, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, 'registration')
LANGS = ['en', 'ja', 'zh-Hans', 'zh-Hant', 'fr', 'it', 'de', 'es', 'ru', 'pl', 'pt-BR', 'ko', 'ar', 'th', 'es-419']
TOKEN = re.compile(r'\$\{([A-Z_]+(?::[A-Za-z0-9_]+)?)\}')


def values(cfg):
    e = cfg['enum']
    v = {'FIXED_ID': cfg['fixed_id'], 'ENUM': e, 'ENUM_CAP': e[:2].capitalize() + e[2:], 'ENUM_LOW': e.lower(),
         'MSG_KEY': cfg['message_key'], 'QUEST_ID': cfg['quest_id'], 'BASE_SIZE': cfg['base_size'],
         'MUSIC_STATE': cfg.get('music_state', 0), 'RIDE_PRESET': cfg['ride_preset'],
         'QUEST_TITLE': cfg['quest']['title'], 'QUEST_CLIENT': cfg['quest']['client'],
         'QUEST_DETAIL': cfg['quest']['detail'], 'SPAWN_POS': cfg['quest']['spawn_pos']}
    for k in ('fire', 'water', 'ice', 'elec', 'dragon'):
        v['WEAK_' + k.upper()] = cfg['weakness'][k]
    for k, t in cfg['texts'].items():
        v['TEXTS:' + k] = {l: t.get(l, t['en']) for l in LANGS}
    guids = cfg.get('guids', {})
    def guid(key):
        return guids.get(key) or str(uuid.uuid5(uuid.NAMESPACE_URL, f"{cfg['name']}:{key}"))
    return v, guid


def fill(o, v, guid):
    if isinstance(o, dict):
        return {fill(k, v, guid): fill(x, v, guid) for k, x in o.items()}
    if isinstance(o, list):
        return [fill(x, v, guid) for x in o]
    if isinstance(o, str):
        m = TOKEN.fullmatch(o)
        if m and not m.group(1).startswith('GUID:'):
            return v[m.group(1)]
        return TOKEN.sub(lambda m: guid(m.group(1)[5:]) if m.group(1).startswith('GUID:') else str(v[m.group(1)]), o)
    return o


def main(cfg_path, out):
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    v, guid = values(cfg)
    load = lambda n: json.load(open(os.path.join(TPL, f'{n}.template.json'), encoding='utf-8'))
    files = {f"data/EnemyRegistry/{cfg['fixed_id']}.enemy.json": (load('enemy'), 2),
             f"data/UserDataExtension/{cfg['ude_folder']}/{cfg['ude_file']}.userdata.json": (load('ude'), 1),
             f"data/UserDataExtension/{cfg['ude_folder']}/{cfg['ude_file']}-camera.userdata.json": (load('camera'), 2),
             f"plugins/PermanentEventQuest/{cfg['quest_folder']}/{cfg['quest_id']}.raw.json": (load('quest.raw'), 2),
             f"plugins/PermanentEventQuest/{cfg['quest_folder']}/{cfg['quest_id']}.ext.json": (load('quest.ext'), 2)}
    for rel, (obj, indent) in files.items():
        obj = fill(obj, v, guid)
        left = TOKEN.findall(json.dumps(obj, ensure_ascii=False))
        assert not left, f'{rel}: unfilled {left}'
        p = os.path.join(out, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(obj, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=indent)
    print('wrote', len(files), 'files to', out)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else f'{PORT_ROOT}/out/MagnamaloPort/reframework')
