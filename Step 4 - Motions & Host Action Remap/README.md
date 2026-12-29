# Step 4: Motions and the host action remap

[← Back to the guide](../README.md)

The Rise animations are converted to Wilds formats, then wired so that the host’s own actions (walk, flinch, trap, death) play the port’s motions instead of the host’s.

## Converting motlists

`rise2wilds_mot.py --templates <host motlists> --jmap <host jmap> --out <dir> <rise motlists>` turns Rise motlists (528 / mot 495, clip 43) into Wilds motlists (992 / mot 932, clip 85):

- **Bone animation** is kept as is; both games share the encodings (quaternion code 96 is byte-swapped).
- **Gameplay tracks with a Wilds equivalent are rebuilt** as `app.motion_track.*` nodes, cloned from the host’s own motlists so the field layouts match. For example, `EnemyHitAttackTrack` → `AttackCollision_Em` (attack windows), `EnemyTurnTargetRangeTrack` → `RotAdjustTargetRange` (turning), `EnemyDynamicHomingDistPosAddTrack` → `PosAdjustTargetDynamic` (homing), plus speed, look-at, eye-close and foot-IK tracks.
- **Everything else** (hellfire shells, grab windows, sounds, effects, variant-only tracks) goes to `rise_timing.json`, which the Lua runtime reads (Steps 6–8).

Attack collision keeps Rise’s request-set IDs, so `AttackCollision_Em._RequestSetID` equals Rise’s `_hitDataId` and matches the converted attack rcol in Step 5.

The motion bank (`em1089_00.motbank`) lists the converted motlists by bank number. Magnamalo uses Rise’s banks: 0 move, 2 attack, 3 damage, 4 normal, 5 ride, 22 extra hellfire, 50 the motion tree.

## Making the host’s actions play the port’s motions

Wilds actions don’t name motions. They ask for a **motion group** (`app.em0152_XX_MotGrp`), and the motion extend bank resolves the group to concrete motions.

- `motion_groups_map.py` maps each host group to the closest port motion: host group name → (left list, right list) of (bank, motion). For example the host’s `ParryDamage` → Rise 3,1 (Magnamalo’s short stagger) and `DyingDashLoop` → 0,35. This mapping is judgement work: go group by group with the host’s group list beside the Rise motion names.
- `build_motion_ext.py` writes `em1089_00_meb.user` (group → motions), the per-bank `_mex` files (motion → group, L/R), `em1089_00_mcb.user` and the per-bank `_mct` files (plain 10-frame blends), and patches `Em1089_00_CharacterParamPack.user` to load them.
- Some host actions request motions directly, not through a group. The runtime catches those in its motion guard and swaps them using `redirect.lua` (motion → replacement, plus `M.exists`, the motions present in the motbank). The log shows each one as `fixed stray motion 50,173 -> 2,214 in cSwingUpPunch`.

**Check:** with the runtime’s brain off, the host’s own reactions look right: walk and run cycles, flinches, trap struggles, death. Any `fixed stray motion` line is a group or direct request still unmapped; add it to the map and rebuild.

## Files in this folder

| File | What it is |
| --- | --- |
| `build_motion_ext.py` | Build em1089 MotionExtend/MotionConnect data so Doshaguma's native actions play Magnamalo motions. |
| `build_motion_folder.py` | Assemble Magnamalo's Wilds motion folder: motlists, tree list, uvar, motbank. |
| `gen_host_groups.py` | The host's own motion groups, named, for gen_redirect_lua.py. |
| `gen_motgrp_consts.py` | Motion-group constants from the il2cpp dump, for build_motion_ext.py and gen_host_groups.py. |
| `gen_redirect_lua.py` | Write reframework/autorun/magnamalo_port/redirect.lua: a safety net for Doshaguma motion IDs that reach |
| `mot_convert.py` | Rise (motlist 528 / mot 495) -> Wilds (motlist 992 / mot 932) bone-animation converter, built on REasy. |
| `motion_groups_map.py` | Doshaguma motion-group name -> Magnamalo (bank, motion) lists. |
| `motnames.py` | Shared module used by the scripts here |
| `rcol_wilds.py` | REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block. |
| `reasy_env.py` | Shared module used by the scripts here |
| `rise2wilds_mot.py` | Convert Rise motlists (528/495, clip 43) to Wilds motlists (992/932, clip 85). |
| `rise_fsm_motions.py` | Extract Rise motion-FSM state paths and the motions each state plays (bank, id). |
| `rsz_user.py` | REasy-backed .user file editing: load, clone instance subgraphs, set fields, rebuild. |
| `tree_convert.py` | Shared module used by the scripts here |

## Run

What the repo's `build_all.sh` runs for this step (variables and paths as set up in [Step 0](../Step%200%20-%20Setup/README.md)):

```sh
$PY -I "$S4/build_motion_folder.py"
$P3 -I "$S4/gen_motgrp_consts.py" "$DUMP" "$OUT/motgrp_consts.json"
$PY -I "$S4/build_motion_ext.py"
$PY -I "$S4/gen_host_groups.py" "$HOST/motion/enemy/em0152/00/em0152_00_meb.user.3" "$OUT/dosha_groups_named.json"
mkdir -p "$PORT/reframework/autorun/magnamalo_port"
$PY -I "$S4/gen_redirect_lua.py"
$PY -I "$S4/motnames.py" "$OUT/rise_motnames.json" "$RISE"/enemy/em089/00/mot/em089_00_*.motlist.528
```

---

[← Step 3 - Model, Materials & Parts](../Step%203%20-%20Model%2C%20Materials%20%26%20Parts/README.md) · [Step 5 - Collision →](../Step%205%20-%20Collision/README.md)
