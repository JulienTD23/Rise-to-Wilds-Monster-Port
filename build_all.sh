#!/bin/sh
# The whole Magnamalo Wilds build, in order, into an empty $PORT_ROOT/out/MagnamaloPort.
#   PORT_ROOT=~/rise2wilds sh build_all.sh RELEASE_ZIP
# RELEASE_ZIP is the released mod (MagnamaloWilds_install.zip). It supplies what this repo doesn't rebuild: the music
# bank (its chain needs your own Rise .pck files and audio), the two icons, and the Teostra effect layer.
# Every path below is explained in "Step 0 - Setup/README.md". Each "# --- N" block belongs to guide step N.
set -e
REL=${1:?usage: build_all.sh RELEASE_ZIP}
PORT_ROOT=${PORT_ROOT:-$HOME/rise2wilds}; export PORT_ROOT
R=$(cd "$(dirname "$0")" && pwd)
PY=${REASY_PYTHON:-$PORT_ROOT/tools/venv315/bin/python}   # Python 3.15 + REasy
P3=${PYTHON:-python3}                                      # plain scripts
OUT=$PORT_ROOT/out; PORT=$OUT/MagnamaloPort; STM=$PORT/natives/STM
RISE=$PORT_ROOT/input/rise/natives/STM
HOST=$PORT_ROOT/input/wilds/natives/stm
MESH="$PORT_ROOT/input/model/natives/STM/Art/Model/Character/ch90/089/0000"
DUMP=$PORT_ROOT/input/sdk/json/il2cpp_dump.json
PERILOUS=${PERILOUS:-$PORT_ROOT/input/sfx/perilous.mp3}
S2="$R/Step 2 - Host & Registration"; S3="$R/Step 3 - Model, Materials & Parts"
S4="$R/Step 4 - Motions & Host Action Remap"; S5="$R/Step 5 - Collision"; S6="$R/Step 6 - Lua Runtime & Rise AI"
S7="$R/Step 7 - Shells, Projectiles & VFX"; S8="$R/Step 8 - Sound & Music"; S9="$R/Step 9 - Quests"
[ -e "$PORT" ] && { echo "$PORT exists; move it away first"; exit 1; }
mkdir -p "$STM" "$OUT/work"
step() { echo; echo "=== $*"; }

# --- 3 (model: your Blender export, then the materials; Step 2's host remap reads this skeleton)
step "Step 3: model"
mkdir -p "$STM/Art/Model/Character/ch90/089/0000"
cp -r "$MESH/." "$STM/Art/Model/Character/ch90/089/0000/"
$PY -I "$S3/fix_mdf.py" "$MESH" "$STM/Art/Model/Character/ch90/089/0000"

# --- 2 (host files under the new identity, host data re-pointed at the port, registration JSON)
step "Step 2: host and registration"
$P3 -I "$S2/build_host_files.py"
$P3 -I "$S2/build_host_remap.py"
$P3 -I "$S2/gen_registration.py" "$S2/registration/magnamalo.monster.json" "$PORT/reframework"

# --- 3 (parts and hitzones, mount seats, attach points)
step "Step 3: parts, seats, attach points"
$PY -I "$S3/build_parts.py" "$STM/GameDesign/Enemy/Em1089/00/Data/Em1089_00_Param_Parts.user.3" "$PORT/parts_map.json"
$P3 -I "$S3/fix_ride_constraint.py" "$STM/GameDesign/Enemy/Em1089/00/Data/Em1089_00_Param_Constraint.user.3"
$PY -I "$S3/mesh_constraints.py" apply "$STM/GameDesign/Enemy/Em1089/00/Data/Em1089_00_MeshConstraintData.user.3" "$S3/mesh_constraints_0.12.75.json"

# --- 5 (collision: attack rcol and its edits, body and sensor in the host's layout)
step "Step 5: collision"
sh "$S5/build_attack_rcol.sh"
$PY -I "$S5/rise2wilds_body.py" "$RISE/enemy/em089/00/collision/em089_00_colliders.rcol.20" \
    "$S5/templates/body_template.rcol.38" "$PORT/parts_map.json" "$OUT/work/Em1089_00_Body_rise.rcol.38" Em1089_00
$PY -I "$S5/host_layout_rcol.py"

# --- 4 (motions, motion groups, redirects)
step "Step 4: motions and the host action remap"
$PY -I "$S4/build_motion_folder.py"
$P3 -I "$S4/gen_motgrp_consts.py" "$DUMP" "$OUT/motgrp_consts.json"
$PY -I "$S4/build_motion_ext.py"
$PY -I "$S4/gen_host_groups.py" "$HOST/motion/enemy/em0152/00/em0152_00_meb.user.3" "$OUT/dosha_groups_named.json"
mkdir -p "$PORT/reframework/autorun/magnamalo_port"
$PY -I "$S4/gen_redirect_lua.py"
$PY -I "$S4/motnames.py" "$OUT/rise_motnames.json" "$RISE"/enemy/em089/00/mot/em089_00_*.motlist.528

# --- 6 (Rise AI -> moveset_data.lua; the hand-written runtime)
step "Step 6: the Rise AI and the Lua runtime"
$P3 -I "$S6/rise_ai_export.py"
$P3 -I "$S6/rise_ai_reach.py" em089_00_attack_stance_same_main_master.user
$PY -I "$S6/rise_fsm_export.py" "$RISE/enemy/em089/common/motion_fsm/em089.motfsm2.43" "$OUT/rise_em089_fsm_full.json"
$P3 -I "$S6/rise_actno.py" "$OUT/rise_em089_fsm_full.json" "$OUT/rise_em089_actno.json"
$PY -I "$S6/rise_tree_leaves.py" "$OUT/rise_tree_leaves.json" "$RISE/enemy/em089/00/mot/em089_00_tree.motlist.528"
$PY -I "$S6/rise_homing.py"
$PY -I "$S6/rise_root_yaw.py"
$PY -I "$S6/rise_root_trans.py"
$P3 -I "$S6/build_moveset.py" "$PORT/reframework/autorun/magnamalo_port/moveset_data.lua"
cp -r "$S6/runtime/." "$PORT/"

# --- 8 (SE bank with the Rise sounds and Teostra's blasts, trigger list, grab warning)
step "Step 8: sound"
$PY -I "$S8/rise_sound_triggers.py"
$PY -I "$S8/build_se_bank.py"
$PY -I "$S8/build_sound_userdata.py"
B=$STM/Sound/Wwise/MagnamaloPort/MagnamaloPort.sbnk.1.x64
T=$STM/Sound/UserData/11_TriggerInfoList/Enemy/EnemyBoss/Em1089_00_0_SoundTriggerInfoListData.user.3
if [ -f "$PERILOUS" ]; then      # the grab warning sound (optional)
    $P3 -I "$S8/add_sfx.py" "$PERILOUS" "$B" "$B.new" "$T" "$T.new" --name magnamalo_perilous --volume -11
    mv "$B.new" "$B"; mv "$T.new" "$T"
fi

# --- 7 (effects, then shells)
step "Step 7: effects and shells"
$P3 -I "$S7/build_hellfire_vfx.py"
cp "$STM/Art/VFX/EffectProvider/Enemy/em1089/epvr_em1089.pfb.18" "$OUT/epvr_em1089_before_0122.pfb.18"
$P3 -I "$S7/build_mizutsune_vfx.py"
$P3 -I "$S7/build_dust_vfx.py"
$P3 -I "$S7/apply_late_overlay.py" "$REL" "$PORT"
$PY -I "$S7/gen_ajarakan_effects.py"
$PY -I "$S7/rise_motseq_filters.py"
rm -f "$PORT/host_shell_creator_backup.user.3"
$PY -I "$S7/build_shells.py"

# --- 9 (more quests from the main one)
step "Step 9: quests"
$P3 -I "$S9/gen_quest_variants.py" "$PORT/reframework/plugins/PermanentEventQuest/MagnamaloPort" "$S9/quest_variants.json"

# --- 8 (music bank, from the release; see Step 8 for the scripts that build it)
step "From the release: music bank and icons"
$P3 -I - "$REL" "$PORT" <<'EOF'
import sys, zipfile, os
rel, port = sys.argv[1:3]
z = zipfile.ZipFile(rel)
keep = ('natives/STM/Sound/Wwise/bgm_resident_ev.sbnk.1.X64',
        'natives/STM/gui/custom/enemyregistry/tiles/900089.tex.241106027',
        'natives/STM/gui/ui_texture/tex000000/tex_emicon_00/tex_emicon_em0152_00_1_imlm4.tex.241106027')
n = 0
for name in z.namelist():
    rel_name = name.split('/', 1)[1] if '/' in name else name
    if rel_name in keep:
        dst = os.path.join(port, rel_name); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(z.read(name)); n += 1
assert n == len(keep), f'{n} of {len(keep)} found in {rel}'
print(n, 'files from the release')
EOF
echo; echo "done: $PORT"
