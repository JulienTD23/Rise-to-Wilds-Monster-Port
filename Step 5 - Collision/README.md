# Step 5: Collision: hitboxes, hurtboxes, press

[← Back to the guide](../README.md)

Three rcol files ship, all `.rcol.38`: attack (his hits), body (where he takes damage, and press so hunters can’t walk through him) and sensor (how he notices hunters). The shapes come from Rise; the file layout comes from Wilds.

| File | Script | Shapes from | Layout from |
| --- | --- | --- | --- |
| `Em1089_00_Attack.rcol.38` | `rise2wilds_rcol.py RISE_RCOL TEMPLATE_RCOL38 OUT PREFIX` | Rise attack rcol (v20) | The attack-rcol template: layer and mask GUIDs, `AttackParamEm` defaults |
| `Em1089_00_Body.rcol.38` | `rise2wilds_body.py` then `host_layout_rcol.py` | Rise body rcol | The **host’s** body request-set layout |
| `Em1089_00_Sensor.rcol.38` | `host_layout_rcol.py` | Rise sensor sets | The host’s sensor layout |
| `Em1089_00_Shell_Attack.rcol.38` | `rise2wilds_rcol.py` (from `build_shells.py`) | Rise shell collider | The shell-rcol template’s; Blast replaces Hellfireblight |

Rules that matter:

- **Attack request-set IDs stay equal to Rise’s hit-data IDs**, so the converted motion tracks (Step 4) switch the right hitbox on.
- **Body and sensor sets must use the host’s own request-set IDs and key names** (`Head`, `BodyPress`, `SensorReceiver`...). The host’s code switches collision on by those IDs. The first build used kassent’s layout and nothing switched on: no aggro, no collision, no damage taken.
- Each Rise damage set is split by hitzone: main-hitzone shapes link to the part, secondary-hitzone shapes link to the part’s weak point (`parts_map.json` from Step 3). Link weak points as parts (category 0); category 1 crashed.
- Rise’s hellfire bonus shapes are dropped: hellfire is handled by switching the part’s hitzone instead.
- Body sets ship off (status 0). The runtime turns them on every tick with `ColliderSwitcher.activateDamage(id, nil)` and `activatePress(id)`. The log prints the set list once: `hurtbox sets now on: [2,3,4,...]`.

**Check:** the runtime’s hurtbox viewer (dev panel) draws every active shape. Hit each part and confirm the hitzone value and part break in the log. Turn on hit diagnostics to see each attack window: `hitdebug: activateAttack(...) during cSwingUpPunch (2,223 f2)`.

## Files in this folder

| File | What it is |
| --- | --- |
| `build_attack_rcol.sh` | Magnamalo's body attack rcol (Em1089_00_Attack.rcol.38): Rise's em089_00_atk_colliders converted with a |
| `build_host_remap.py` | Give Magnamalo its own copies of the Doshaguma data files that refer to Doshaguma's body. |
| `host_layout_rcol.py` | Body and sensor rcols in Doshaguma's own request-set layout, filled with Magnamalo's shapes. |
| `merge_registry.py` | Registry for reading the host's rcol.28 collision files (host_layout_rcol.py's V28). |
| `mesh_skel.py` | Read a mesh's skeleton (names, world matrices) even when its streaming buffers are absent. |
| `rcol_body_priority.py` | 0.12.47: set a body request set's hit priority (_PriorityFixed._Value) in place. |
| `rcol_buff.py` | Scale the hit shapes of chosen attack request sets in a Wilds rcol (radius, plus capsule length). |
| `rcol_fix_field0.py` | Restore Rise's request-set lookup IDs (field0) where they differ from the set index: Rise em089_00 sets 65-67 |
| `rcol_inspect.py` | Shared module used by the scripts here |
| `rcol_set_block.py` | Set an app.col_user_data.AttackParamEm field on chosen attack sets (by lookup ID), in place. |
| `rcol_shape_ids.py` | Give every shape in an rcol a unique per-shape ID (the int REasy calls ShapeInfo.status, v25+). |
| `rcol_tailtip.py` | Lengthen the spear-tail tip capsule (Tail_05 -> Tail_05, along -Z = toward the tip) in chosen attack groups. |
| `rcol_weak_links.py` | 0.12.39: link the blade hurtboxes (arm blades 9/10, tail blade 8) to their weak points (category 1), as |
| `rcol_widen_set.py` | 0.12.32: give one attack request set its own copy of its shape group, every shape's radius grown by GROW m |
| `rcol_wilds.py` | REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block. |
| `reasy_env.py` | Shared module used by the scripts here |
| `rise2wilds_body.py` | Convert Rise em089 body rcol (hurtboxes/press) to Wilds v38, linked to the generated Param_Parts. |
| `rise2wilds_rcol.py` | Convert a Rise enemy attack rcol (v20) to a Wilds attack rcol (v38). |
| `rsz_user.py` | REasy-backed .user file editing: load, clone instance subgraphs, set fields, rebuild. |
| `templates/` | Template files the scripts fill in (see each script) |

## Run

What the repo's `build_all.sh` runs for this step (variables and paths as set up in [Step 0](../Step%200%20-%20Setup/README.md)):

```sh
sh "$S5/build_attack_rcol.sh"
$PY -I "$S5/rise2wilds_body.py" "$RISE/enemy/em089/00/collision/em089_00_colliders.rcol.20" \
    "$S5/templates/body_template.rcol.38" "$PORT/parts_map.json" "$OUT/work/Em1089_00_Body_rise.rcol.38" Em1089_00
$PY -I "$S5/host_layout_rcol.py"
```

---

[← Step 4 - Motions & Host Action Remap](../Step%204%20-%20Motions%20%26%20Host%20Action%20Remap/README.md) · [Step 6 - Lua Runtime & Rise AI →](../Step%206%20-%20Lua%20Runtime%20%26%20Rise%20AI/README.md)
