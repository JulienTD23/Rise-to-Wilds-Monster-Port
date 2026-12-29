"""Clean Magnamalo's mdf2: match mesh material names and neutralise textures left from the
copied ch90_150 material (they are UV-specific to another monster)."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os; sys.path.insert(0, f'{SCRIPT_DIR}'); import reasy_env
from file_handlers.mdf.mdf_file import MdfFile

NULLS = {  # slot -> replacement (engine null textures; all ship with the game)
    'LocalPosMap': 'systems/rendering/NullBlack.tex',
    'LocalNormalMap': 'systems/rendering/NullBlack.tex',
    'FxMap': 'systems/rendering/NullBlack.tex',
    'AlphaTranslucentOcclusionSSSMap': 'systems/rendering/NullATOS.tex',
    'DetailMaskMap': 'systems/rendering/NullBlack.tex',
    'MultiBlend_ALBDMap': 'systems/rendering/NullBlack.tex',
    'MultiBlend_NRMMap': 'systems/rendering/NullNormal.tex',
    'ColorLayer_MaskMap': 'systems/rendering/NullBlack.tex',
    'ColorLayer_DetailMaskMap': 'MasterMaterial/Textures/ColorLayer_DetailNoise_01_ALB.tex',
}
PARAMS = {'UseDetail': (0.0, 0.0, 0.0, 0.0)}
RENAME = {'eye': 'eye_00'}

def fix(src, dst, mesh_materials):
    d = open(src, 'rb').read(); m = MdfFile(); m.read(d, src)
    log = []
    for mat in m.materials:
        h = mat.header
        if h.mat_name in RENAME:
            log.append(f'renamed material {h.mat_name} -> {RENAME[h.mat_name]}'); h.mat_name = RENAME[h.mat_name]
        for t in mat.textures:
            if 'ch90/150/' in t.tex_path and t.tex_type in NULLS:
                log.append(f'  {h.mat_name}.{t.tex_type}: {t.tex_path.split("/")[-1]} -> {NULLS[t.tex_type].split("/")[-1]}')
                t.tex_path = NULLS[t.tex_type]
            elif 'ch90/150/' in t.tex_path:
                log.append(f'  {h.mat_name}.{t.tex_type}: LEFT {t.tex_path}')
        for q in mat.parameters:
            if q.name in PARAMS and tuple(q.parameter)[:len(PARAMS[q.name])] != PARAMS[q.name][:len(q.parameter)]:
                log.append(f'  {h.mat_name}.{q.name}: {q.parameter} -> {PARAMS[q.name][:q.component_count]}')
                q.parameter = PARAMS[q.name][:q.component_count]
    names = [x.header.mat_name for x in m.materials]
    missing = [n for n in mesh_materials if n not in names]
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    out = m.write(); open(dst, 'wb').write(out)
    chk = MdfFile(); chk.read(out, dst)
    left = [(x.header.mat_name, t.tex_type) for x in chk.materials for t in x.textures if 'ch90/150/' in t.tex_path]
    print(os.path.basename(dst), '| materials', names, '| mesh materials without mdf entry:', missing or 'none',
          '| ch90_150 refs left:', left or 'none')
    for l in log: print(l)

if __name__ == '__main__':
    src_dir, dst_dir = sys.argv[1], sys.argv[2]
    fix(f'{src_dir}/ch90_089_0000.mdf2.45', f'{dst_dir}/ch90_089_0000.mdf2.45',
        ['eye_00', 'body_00', 'backshell_blade_00', 'damage_body', 'damage_blade'])
    fix(f'{src_dir}/ch90_089_0000_tail.mdf2.45', f'{dst_dir}/ch90_089_0000_tail.mdf2.45', ['body_00', 'damage_body'])
