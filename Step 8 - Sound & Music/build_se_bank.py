"""Build Magnamalo's sound bank for Wilds from the Rise banks, plus the trigger list and the runtime table.

Every playable Rise sound becomes one simple Wilds object chain (Event -> Play -> Sound, media in the bank),
laid out like the Rajang port's working custom bank (v145). Rise's container logic is flattened into
"layers of alternatives": the runtime plays one random alternative from each layer, which is what Rise's
random containers do; switch containers use their default branch; blend containers become extra layers.

Outputs
  natives/STM/Sound/Wwise/MagnamaloPort/MagnamaloPort.sbnk.1.x64
  out/se_build.json   (cues for the trigger list, the motion table, stats)
  reframework/autorun/magnamalo_port/sounds.lua
"""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, json, struct, random
sys.path.insert(0, f'{SCRIPT_DIR}')
import wwise
from rise_wwise import Bank

RW = f'{PORT_ROOT}/input/rise/natives/STM/Sound/Wwise/'
# Template bank (templates/ next to this script): this port's own released bank. Used for its bank header, the two
# attenuation curves and the tail of a plain Sound object (positioning and the rest), all of which first came from
# a working custom bank (the Tempered Furious Rajang port's, bank v145).
TPL = f'{SCRIPT_DIR}/templates/se_bank_template.sbnk.1.x64'
PORT = f'{PORT_ROOT}/out/MagnamaloPort'
BANK_NAME = 'MagnamaloPort'
OUT_BANK = f'{PORT}/natives/STM/Sound/Wwise/{BANK_NAME}/{BANK_NAME}.sbnk.1.x64'
BANKS = ['em089_00_se', 'em089_00_fx', 'em089_00_vo', 'em089_00_fx_vo_intro']
SE_BUS = 1745785271                       # Wilds bus the Rajang port's sounds use
TPL_ATTEN = {'se': 0, 'vo': 0}                 # filled below from the template's object names
COG = 0x0                                   # wel joint 0 -> no joint offset
GAIN_DB = 1.5
# Rise plays these from the shell prefabs' own sound container (em089_00_shellbase.wcc -> em089_00_fx); none is on a
# motion track. 1211458988: the onibi (hellfire) explosion, the same three takes the body joints' blast cues use, on
# joint 0. 1301338980: the larger 1.4-1.7 s blast (three takes), joint 0.
# 0.12.16 'cloud': played when a gas cloud appears (kinsect-dust mine look). 1177868980 is one of four unused fx
# triggers on one short (0.97 s) event, 1382143309; picked by length, not by ear (no Wwise decoder here).
# 0.12.19: the user found the gas-cloud detonation "a bit off": every other explosion-length fx event in Rise's bank
# goes in as a candidate (still picked blind: no Wwise decoder here), chosen in the panel with a play button.
#   alt1 1479402569  2.0-2.1 s, 2 takes, unused in Rise's motions
#   alt2 2793555685  2.0-2.1 s, 3 takes (the same takes as motions 4,71 / 4,72)
#   alt3  807737900  1.5 + 1.7 s, two layers together, unused
#   alt4  377420866  2.1 s, unused
#   alt5 2193464361  2.8 s, unused
#   alt6 3180726032  1.5 s, unused
BLAST = {'wisp': 1211458988, 'mine': 1301338980, 'cloud': 1177868980,
         'alt1': 2060686051, 'alt2': 1829726678, 'alt3': 1594059598, 'alt4': 1103949716, 'alt5': 1445044409, 'alt6': 3974233013}                               # user test: about 10 % louder overall (~ +1.4 dB perceived)

FAR_STRETCH = 4.0
# Teostra's blast sounds (user choice, panel "Teostra sounds"): the Ascendance beta's Teostra shell bank (a Wilds sbnk,
# media inside) has the dust-cloud and explosion events; each becomes a cue set under our own trigger
# fnv('magnamaloport_trig_<name>'), played by the runtime at blast time (M.blast.teo_*), far attenuation, joint 0.
TEO_BANK = f'{PORT_ROOT}/input/ascendance/natives/STM/Sound/Wwise/em0027_00_0_shell.sbnk.1.x64'
TEO = {'teo_cloud': 2943149233, 'teo_boom': 2244276845, 'teo_boom_m': 1629522150, 'teo_boom_s': 4035361669}

def stretch_atten(b, k):
    """Scale the distance (x) of every curve point of an Attenuation body by k."""
    b = bytearray(b)
    i, n = 1 + 19, 0                                  # cone flag (no cone data when 0x01? see below) + curve map
    # find the curve count: the first byte after the 19-byte curve map at which a valid curve list starts
    for start in range(1, 40):
        cnt = b[start]
        p = start + 1
        ok = 1 <= cnt <= 7
        pts = []
        for _ in range(cnt if ok else 0):
            if p + 3 > len(b): ok = False; break
            scal, num = b[p], struct.unpack_from('<H', b, p + 1)[0]
            if scal > 4 or not 1 <= num <= 16 or p + 3 + num * 12 > len(b): ok = False; break
            xs = [struct.unpack_from('<f', b, p + 3 + j * 12)[0] for j in range(num)]
            its = [struct.unpack_from('<I', b, p + 3 + j * 12 + 8)[0] for j in range(num)]
            if xs[0] != 0.0 or xs != sorted(xs) or max(its) > 9: ok = False; break
            pts.append((p + 3, num)); p += 3 + num * 12
        if ok and pts:
            for q, num in pts:
                for j in range(num):
                    x = struct.unpack_from('<f', b, q + j * 12)[0]
                    struct.pack_into('<f', b, q + j * 12, x * k); n += 1
            print(f'far attenuation: {len(pts)} curves, {n} points x{k} (curve list at {start})')
            return bytes(b)
    raise SystemExit('attenuation layout not recognised')

def fnv(s):
    h = 2166136261
    for c in s.lower().encode(): h = ((h * 16777619) & 0xFFFFFFFF) ^ c
    return h

def obj(t, oid, body): return struct.pack('<BII', t, len(body) + 4, oid) + body

def main():
    T = open(TPL, 'rb').read(); TH = {o['id']: o for o in wwise.hirc(T)}
    tb = lambda oid: T[TH[oid]['body']:TH[oid]['end']]
    # template Sound tail (ranged props + positioning + rest) from the first one-prop sound
    # a Sound with two props (volume 0x00, attenuation 0x46): its tail after the props is what every new Sound gets
    s_tpl = next(tb(o['id']) for o in TH.values() if o['type'] == 2 and tb(o['id'])[28:31] == bytes([2, 0x00, 0x46]))
    s_tail = s_tpl[39:]
    TPL_ATTEN.update(se=fnv('magnamaloport_atten_se'), vo=fnv('magnamaloport_atten_vo'))
    assert all(v in TH for v in TPL_ATTEN.values()), 'template bank lacks the attenuation objects'
    bank_id = fnv(BANK_NAME)
    taken = set()
    def nid(name):
        i = fnv('magnamaloport_' + name); assert i not in taken, name; taken.add(i); return i

    atten = {k: nid(f'atten_{k}') for k in TPL_ATTEN}
    objs = [obj(14, atten[k], tb(v)) for k, v in TPL_ATTEN.items()]
    # 0.12.14: the hellfire blasts play through Magnamalo's container, i.e. from his body, while the wisps burst on the
    # hunter 20-45 m away; the 'se' curve fades to silence at 50 m (-0.5 at 20 m), so the user heard nothing. They get
    # their own copy of it stretched x FAR_STRETCH.
    atten['far'] = nid('atten_far')
    objs.append(obj(14, atten['far'], stretch_atten(tb(TPL_ATTEN['se']), FAR_STRETCH)))
    media, sounds = {}, {}                         # rise media id -> new id; (bank, rise sound) -> event id
    stats = dict(events=0, sounds=0, media_bytes=0)

    triggers = json.load(open(f'{PORT_ROOT}/out/rise_wel.json'))
    motion_keys = json.load(open(f'{PORT_ROOT}/out/rise_sound_triggers.json'))
    used = {str(k[1]) for per in motion_keys.values() for keys in per.values() for k in keys}
    used |= {str(t) for t in BLAST.values()}       # 0.12.13: shell explosions, fired by the runtime at blast time

    loaded = {n: Bank(RW + n + '.bnk.2.X64', RW + n + '_media.bnk.2.X64') for n in BANKS}
    cue_list = []                                  # trigger-list rows: (cue id, event id, joint)
    cue_of = {}
    trig_out = {}                                  # rise trigger -> layers of cue ids
    for t, rec in sorted(triggers.items()):
        if t not in used or rec['bank'] not in loaded: continue
        B = loaded[rec['bank']]
        layers = B.event_layers(rec['event'])
        if not layers: continue
        kind = 'vo' if rec['bank'].endswith('_vo') else 'se'
        if int(t) in BLAST.values(): kind = 'far'
        joint = rec['joint']
        out_layers = []
        for layer in layers:
            alts = []
            for snd in layer:
                key = (rec['bank'], snd, kind)
                if key not in sounds:
                    pid, stype, mid, size = B.sound_source(snd)
                    wem = B.media.get(mid)
                    if wem is None: continue
                    if mid not in media:
                        media[mid] = (nid(f'wem_{rec["bank"]}_{mid}'), wem); stats['media_bytes'] += len(wem)
                    new_mid = media[mid][0]
                    tag = f'{rec["bank"]}_{snd}' + ('_far' if kind == 'far' else '')
                    sid, aid, eid = nid(f'snd_{tag}'), nid(f'act_{tag}'), nid(f'evt_{tag}')
                    vol = max(-30.0, min(6.0, B.volume(snd) + GAIN_DB))
                    body = struct.pack('<IBIIB', 0x40001, 0, new_mid, len(wem), 0) + b'\x00' * 5
                    body += struct.pack('<IIB', SE_BUS, 0, 0)
                    body += bytes([2, 0x00, 0x46]) + struct.pack('<fI', vol, atten[kind]) + s_tail
                    objs.append(obj(2, sid, body))
                    objs.append(obj(3, aid, struct.pack('<HIBBBBI', 0x0403, sid, 0, 0, 0, 4, bank_id) + b'\x00' * 4))
                    objs.append(obj(4, eid, bytes([1]) + struct.pack('<I', aid)))
                    sounds[key] = eid; stats['sounds'] += 1; stats['events'] += 1
                ck = (sounds[key], joint)
                if ck not in cue_of:
                    cue_of[ck] = nid(f'cue_{sounds[key]}_{joint}')
                    cue_list.append((cue_of[ck], sounds[key], joint))
                alts.append(cue_of[ck])
            if alts: out_layers.append(alts)
        if out_layers: trig_out[int(t)] = out_layers

    # --- Teostra blasts (after every Rise cue, so the Rise IDs and order don't depend on them)
    teo_blast = {}
    if os.path.exists(TEO_BANK):
        TB = Bank(TEO_BANK, TEO_BANK)
        for name, ev in TEO.items():
            out_layers = []
            for layer in TB.event_layers(ev) or []:
                alts = []
                for snd in layer:
                    pid, stype, mid, size = TB.sound_source(snd)
                    wem = TB.media[mid]
                    if ('teo', mid) not in media:
                        media[('teo', mid)] = (nid(f'wem_teo_{mid}'), wem); stats['media_bytes'] += len(wem)
                    sid, aid, eid = nid(f'snd_teo_{snd}'), nid(f'act_teo_{snd}'), nid(f'evt_teo_{snd}')
                    vol = max(-30.0, min(6.0, TB.volume(snd) + GAIN_DB))
                    body = struct.pack('<IBIIB', 0x40001, 0, media[('teo', mid)][0], len(wem), 0) + b'\x00' * 5
                    body += struct.pack('<IIB', SE_BUS, 0, 0)
                    body += bytes([2, 0x00, 0x46]) + struct.pack('<fI', vol, atten['far']) + s_tail
                    objs.append(obj(2, sid, body))
                    objs.append(obj(3, aid, struct.pack('<HIBBBBI', 0x0403, sid, 0, 0, 0, 4, bank_id) + b'\x00' * 4))
                    objs.append(obj(4, eid, bytes([1]) + struct.pack('<I', aid)))
                    stats['sounds'] += 1; stats['events'] += 1
                    cid = nid(f'cue_{eid}_0'); cue_list.append((cid, eid, 0)); alts.append(cid)
                if alts: out_layers.append(alts)
            if out_layers:
                t = fnv('magnamaloport_trig_' + name); trig_out[t] = out_layers; teo_blast[name] = t
    else:
        print('Teostra shell bank not found, skipping the teo_* blasts:', TEO_BANK)

    # --- assemble bank: BKHD (template, new id), DIDX/DATA, HIRC
    c = wwise.chunks(T)
    bkhd = bytearray(T[c['BKHD'][0]:c['BKHD'][0] + c['BKHD'][1]]); struct.pack_into('<I', bkhd, 4, bank_id)
    didx, data = bytearray(), bytearray()
    for _, (mid, w) in sorted(media.items(), key=lambda kv: kv[1][0]):
        data += b'\x00' * (-len(data) % 16)
        didx += struct.pack('<III', mid, len(data), len(w)); data += w
    hirc = struct.pack('<I', len(objs)) + b''.join(objs)
    ch = lambda tag, p: tag + struct.pack('<I', len(p)) + bytes(p)
    out = ch(b'BKHD', bkhd) + ch(b'DIDX', didx) + ch(b'DATA', data) + ch(b'HIRC', hirc)
    os.makedirs(os.path.dirname(OUT_BANK), exist_ok=True)
    open(OUT_BANK, 'wb').write(out)

    # --- verify
    V = open(OUT_BANK, 'rb').read(); VH = {o['id']: o for o in wwise.hirc(V)}
    assert len(VH) == len(objs)
    vm = {m['id'] for m in wwise.didx(V)}
    for cid, eid, j in cue_list:
        e = VH[eid]; aid = struct.unpack_from('<I', V, e['body'] + 1)[0]
        sid = struct.unpack_from('<I', V, VH[aid]['body'] + 2)[0]
        assert struct.unpack_from('<I', V, VH[sid]['body'] + 5)[0] in vm

    # --- motion table: (bank << 12 | mid) -> {{frame, trigger}, ...}
    motions = {}
    for key, per in motion_keys.items():
        if key == 'tree': continue
        bank = int(key)
        for mid, keys in per.items():
            rows = [[f, t] for f, t, tr, ct in keys if t in trig_out]
            if rows: motions[(bank << 12) | int(mid)] = rows
    lua = ['-- generated by scripts/build_se_bank.py; do not edit', 'local M = {}', 'M.motions = {']
    for k in sorted(motions):
        lua.append(f'  [{k}] = {{' + ', '.join(f'{{{f:g}, {t}}}' for f, t in motions[k]) + f'}},  -- {k >> 12},{k & 0xfff}')
    lua += ['}', 'M.triggers = {']
    for t in sorted(trig_out):
        lua.append(f'  [{t}] = {{' + ', '.join('{' + ', '.join(str(c) for c in l) + '}' for l in trig_out[t]) + '},')
    vo = [t for f, t in motions.get((4 << 12) | 62, []) + motions.get((4 << 12) | 61, [])
          if triggers[str(t)]['bank'].endswith('_vo')]
    test = vo[0] if vo else next(iter(trig_out))
    lua += ['}', f'M.first_cue = {cue_list[0][0]}', 'M.blast = {' + ', '.join(f'{k} = {v}' for k, v in (BLAST | teo_blast).items() if v in trig_out) + '}', f'M.test_trigger = {test}  -- roar from the discover motion', 'return M', '']
    open(f'{PORT}/reframework/autorun/magnamalo_port/sounds.lua', 'w').write('\n'.join(lua))
    stats.update(bank_bytes=len(out), cues=len(cue_list), triggers=len(trig_out), motions=len(motions),
                 keys=sum(len(v) for v in motions.values()), media=len(media))
    json.dump({'cues': cue_list, 'stats': stats, 'bank_id': bank_id}, open(f'{PORT_ROOT}/out/se_build.json', 'w'))
    print(json.dumps(stats))

if __name__ == '__main__':
    main()
