#!/bin/sh
# Magnamalo's body attack rcol (Em1089_00_Attack.rcol.38): Rise's em089_00_atk_colliders converted with a
# template attack rcol for the structure, then every in-place edit made during testing, in the order it was made
# (NOTES.md version in brackets). Each edit script refuses to run unless REasy's round trip of its input is exact.
#   sh build_attack_rcol.sh [OUT]          (needs the venv: REasy + the inline-struct patch)
set -e
PORT_ROOT=${PORT_ROOT:-$HOME/rise2wilds}
PY=$PORT_ROOT/tools/venv315/bin/python
S=$(cd "$(dirname "$0")" && pwd)
RISE=$PORT_ROOT/input/rise/natives/STM/enemy/em089/00/collision/em089_00_atk_colliders.rcol.20
TPL="$S/templates/attack_template.rcol.38"   # a working Wilds attack rcol: layer and mask GUIDs, AttackParamEm layout
OUT=${1:-$PORT_ROOT/out/MagnamaloPort/natives/STM/GameDesign/Enemy/Em1089/00/Collision/Collider/Em1089_00_Attack.rcol.38}
mkdir -p "$(dirname "$OUT")"
$PY -I "$S/rise2wilds_rcol.py" "$RISE" "$TPL" "$OUT" Em0089_00                  # 68 sets, Rise IDs and damage (name prefix from the first build, kept)
mv "$OUT.report.json" $PORT_ROOT/out/work/attack_rcol_report.json                    # converter's per-set report
$PY -I "$S/rcol_buff.py" "$OUT" 13 1.35 1.25                                      # [0.10.3] tail slam reach
$PY -I "$S/rcol_buff.py" "$OUT" 9,10,15,16,47,48,11,32,44,52,58,59,66,67 1.35 1.2 # [0.11.2] paws, sweeps, thin tail
$PY -I "$S/rcol_tailtip.py" "$OUT" 11 -6.0 1.15                                   # [0.11.4] spear-tail tip capsule
$PY -I "$S/rcol_shape_ids.py" "$OUT" 1                                            # [0.11.6] unique shape IDs
$PY -I "$S/rcol_fix_field0.py" "$OUT" "$RISE"                                     # [0.11.7] lookups 150/151/161
$PY -I "$S/rcol_set_block.py" "$OUT" 6,9,10,15,16,47,48                           # [0.12.25] power clash
$PY -I "$S/rcol_set_block.py" "$OUT" 44 _IsTechGuardBreak true                    # [0.12.27] GigaDrill guard break
$PY -I "$S/rcol_set_block.py" "$OUT" 7,8,19,56,57 _GuardType 3                    # [0.12.27] grab bites: SKILL_GUARD
$PY -I "$S/rcol_widen_set.py" "$OUT" 35 1.75                                      # [0.12.32] dashing tail stab
$PY -I "$S/rcol_set_block.py" "$OUT" 34 _IsTechGuardBreak true                    # [0.12.36] dive body hit
$PY -I "$S/rcol_set_block.py" "$OUT" 34 _VersusGuardPower 200
$PY -I "$S/rcol_widen_set.py" "$OUT" 37 1.25                                      # [0.12.36] rolling fall tail hit
$PY -I "$S/rcol_set_block.py" "$OUT" 8,56 _Attack 22.5                            # [0.12.33/0.12.39] grab bites x2.25
$PY -I "$S/rcol_set_block.py" "$OUT" 3,4,18                                       # [0.12.39/0.12.45] quick-bite clash
