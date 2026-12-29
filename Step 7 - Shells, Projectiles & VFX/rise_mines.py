"""Rise gas-mine and hellfire-bomb launch data (EmShell007 move params) -> M.mine / M.bomb in shells_data.lua.
M.bomb[sid] = {v0, accel, vmax, life, yaw, pitch_up, cone_left, cone_right, cone_up, cone_down}: the bomb leaves
along Magnamalo's facing turned by yaw (+ = left) and pitched up by pitch_up (Rise _shotAngleOffsetX, negative =
up), turns toward the hunter as far as the search cone allows, then flies straight, accelerating.
Each mine is launched at yaw _shotAngleOffsetY (deg, + = left of Magnamalo's facing), slides with _speedZ and
_accelerationZ (stopping at 0) and detonates when _lifeTime runs out.  M.mine[sid] = {yaw, slide_m, fuse_s}."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, glob, re; sys.path.insert(0, f'{SCRIPT_DIR}')
import rsz_user as U, rcol_inspect as I
LUA = f'{PORT_ROOT}/out/MagnamaloPort/reframework/autorun/magnamalo_port/shells_data.lua'
base = f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/00/shell/EmShell007/user_data/move/'
mine = {}
for f in sorted(glob.glob(base + 'gasareabomb*_move.user.2')):
    z = U.load(f, f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
    class R: pass
    r = R(); r.rsz = z; r.type_registry = z.type_registry
    d = I.inst(r, len(z.instance_infos) - 1, maxd=1)
    v, a, life = d['_speedZ'], d['_accelerationZ'], d['_lifeTime']
    t = min(life, v / -a) if a < 0 else life
    dist = v * t + 0.5 * a * t * t
    sid = 'GasAreaBomb' + f.split('gasareabomb')[1][0].upper()
    mine[sid] = (round(d['_shotAngleOffsetY'], 1), round(dist, 2), round(life, 2), v, a)
bomb = {}
for f in sorted(glob.glob(base + 'onibibomb*_move.user.2')):
    z = U.load(f, f'{PORT_ROOT}/ref/rszmhrise_fixed.json')
    class R: pass
    r = R(); r.rsz = z; r.type_registry = z.type_registry
    d = I.inst(r, len(z.instance_infos) - 1, maxd=2)
    c = d['_searchAngleMax']
    tail = f.split('onibibomb')[1].split('_move')[0].upper()
    bomb['OnibiBomb' + tail] = (d['_speedZ'], d['_accelerationZ'], d['_maxSpeedZ'], round(d['_lifeTime'], 2),
                                d['_shotAngleOffsetY'], -d['_shotAngleOffsetX'], c['Left'], -c['Right'], -c['Up'], c['Down'])
line_b = 'M.bomb = {' + ','.join(f'["{k}"]={{{",".join(repr(float(x)) for x in v)}}}' for k, v in sorted(bomb.items())) + '}\n'
line = 'M.mine = {' + ','.join(f'["{k}"]={{{y},{s},{l},{v0},{a0}}}' for k, (y, s, l, v0, a0) in sorted(mine.items())) + '}\n'
src = open(LUA, encoding='utf-8').read()
src = re.sub(r'(?m)^-- gas mines.*\n^M\.mine = .*\n', '', src)
src = re.sub(r'(?m)^-- hellfire bombs.*\n^M\.bomb = .*\n', '', src)
src = src.replace('return M', '-- gas mines (Rise EmShell007 move params): sid -> {launch yaw deg (+ = left), slide m, fuse s, speed m/s, accel m/s2}\n' + line
                  + '-- hellfire bombs (Rise EmShell007 move params): sid -> {v0, accel, vmax, life, yaw, pitch up, cone left, right, up, down}\n'
                  + line_b + 'return M')
open(LUA, 'w', encoding='utf-8').write(src)
for k, v in sorted(mine.items()): print(k, v)
for k, v in sorted(bomb.items()): print(k, v)
