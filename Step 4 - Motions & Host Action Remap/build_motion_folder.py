"""Assemble Magnamalo's Wilds motion folder: motlists, tree list, uvar, motbank."""
import os as _os
SCRIPT_DIR = _os.path.dirname(_os.path.abspath(__file__))   # this step's folder (imports, templates)
PORT_ROOT = _os.environ.get('PORT_ROOT') or _os.path.join(_os.path.expanduser('~'), 'rise2wilds')   # inputs, out/
import sys, os, shutil, subprocess
sys.path.insert(0,f'{SCRIPT_DIR}'); import reasy_env
from file_handlers.motbank.motbank_file import MotbankFile, MotlistItem
PY=f'{PORT_ROOT}/tools/venv315/bin/python'
RISE=f'{PORT_ROOT}/input/rise/natives/STM/enemy/em089/00'
OUT=f'{PORT_ROOT}/out/MagnamaloPort/natives/STM/Motion/Enemy/em1089/00'
REL='Motion/Enemy/em1089/00'
os.makedirs(OUT, exist_ok=True)
banks=[0,2,3,4,5,9,22,35]
lists=[f'{RISE}/mot/em089_00_{b:02d}.motlist.528' for b in banks]
if '--motbank-only' not in sys.argv:
  subprocess.run([PY,'-I',f'{SCRIPT_DIR}/rise2wilds_mot.py','--templates',f'{PORT_ROOT}/input/wilds/natives/stm/motion/enemy/em0152',
                '--out',OUT,'--rename','em089_00','em1089_00',*lists],check=True)
  subprocess.run([PY,'-I',f'{SCRIPT_DIR}/tree_convert.py',f'{RISE}/mot/em089_00_tree.motlist.528',f'{OUT}/em1089_00_tree.motlist.992','em089_00','em1089_00'],check=True)
  os.replace(f'{OUT}/rise_timing.json',f'{PORT_ROOT}/out/MagnamaloPort/rise_timing.json')
mb=MotbankFile(); mb.version=4; mb.uvar_path='Motion/Enemy/Decorate/UserVariable/Enemy_UserVariable.uvar'; mb.jmap_path=''  # host's shared variables, as Doshaguma uses
for b in banks+[50]:
    it=MotlistItem(); it.bank_id=b; it.bank_type=0; it.bank_type_mask_bits=0
    it.path=f'{REL}/em1089_00_{"tree" if b==50 else "%02d"%b}.motlist'; mb.items.append(it)
data=mb.write(); open(f'{OUT}/em1089_00.motbank.4','wb').write(data)
chk=MotbankFile(); chk.read(data); print('motbank', chk.version, chk.uvar_path, [(i.bank_id,i.path) for i in chk.items])
