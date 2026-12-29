# Step 7: Shells, projectiles and VFX

[← Back to the guide](../README.md)

Anything that leaves the monster’s body (fireballs, mines, explosions, auras) is a **shell**. Rise’s shell classes don’t exist in Wilds, so the port gets one generic Wilds shell prefab with its own hit data, and the runtime spawns it, moves it and sets it off at the frames Rise’s motion tracks name.

## Shell data (`build_shells.py`)

Under `GameDesign/Enemy/Em1089/00/Shell/`:

- `Em1089_00_Shell.pfb`: kassent’s generic shell prefab (AppShell, HitController, ShellHitController, RequestSetCollider), its rcol path re-pointed.
- `Em1089_00_Shell_Attack.rcol.38`: Rise’s shell collider converted (Step 5). One request set per Rise hit set, so damage, knockback and Blastblight come from the converted Rise values. Hellfireblight doesn’t exist in Wilds; Blast replaces it.
- `*_MainParam.user` / `*_EffectParam.user`: kassent’s short-shell params with lifetimes patched, one effect param per look (blast, big blast, warning sign, orbs, coat flames, Teostra-style powder clouds, roar blur).
- `Em1089_00_ShellList.user` and `Em1089_00_ShellCreatorInfo.user`: the list the shooter reads. Each entry gets a UID that `shells_data.lua` names.

## Effects (`build_hellfire_vfx.py`)

The visuals are another Wilds monster’s effects, recoloured. Magnamalo’s hellfire is Ajarakan’s explosion, warning-sign and dig-up effects. The script copies the whole chain (shell OEM prefab → effect provider → `.efx` → materials, decals, textures), shifts every orange value to Magnamalo’s purple and pink, and re-points each copy at the copies. Every new path has the **same length** as the old, so references are patched in place without touching any size field. `efxwalk.py` walks `.efx.5571972` structures.

## Spawning at runtime (`shells.lua`)

`shells_data.lua` is generated from Rise’s shell tracks: motion → rows of {frame, Rise shell ID, joint, offset, placement, filter mask}. When the playing motion crosses a row’s frame, `shells.lua` fires it:

| Placement | What happens |
| --- | --- |
| `here` | Explodes at the joint plus offset |
| `ground` | Explodes under him |
| `thrown` | A fireball orb flies from the joint at the hunter and bursts on contact or the ground; one volley’s fireballs leave 0.12 s apart |
| `mine` | A gas mine slides out at Rise’s launch yaw and distance, then detonates when its fuse runs out |
| `at_target` | A warning on the hunter, then the blast |

Shells are made through the host’s `app.cAppShellShooter` (`prepShellShootingInfo` + `shootShell`); orbs are moved each frame by the script. Hellfire coats are long-lived shells parked on a joint, with their hit components disabled so they can’t hit anyone.

**Check:** each attack’s shells appear at the right joint and frame (the log prints `hellfire: <shell> uid N at (x, y, z) via shoot -> ok`). Shells that hit nothing at all usually mean a request-set ID that’s not in the shell rcol.

## Files in this folder

| File | What it is |
| --- | --- |
| `apply_late_overlay.py` | Last effect stage: the 0.12.59-0.12.65 effects, which were edited by hand and are re-applied from records. |
| `build_dust_vfx.py` | Hellfire gas clouds from the Insect Glaive kinsect's blast dust (0.12.16). |
| `build_hellfire_vfx.py` | Purple/pink hellfire: recoloured copies of Ajarakan's shell effects for Magnamalo. |
| `build_mizutsune_vfx.py` | Hellfire wisps from Mizutsune's Soulseer soulfire (0.12.2, reworked in 0.12.3). |
| `build_shells.py` | Magnamalo's hellfire shells for Wilds (first pass: explosions and warning signs). |
| `efx_wilds_types.json` | Shared module used by the scripts here |
| `efxwalk.py` | Minimal MH Wilds (.efx.5571972) structure walker. |
| `epvr_dump.py` | Shared module used by the scripts here |
| `gdeflate.py` | Pure-Python GDeflate decoder (DirectStorage tile streams, as used by MH Wilds .tex mips). |
| `gen_ajarakan_effects.py` | Ajarakan's shell effect tables -> out/ajarakan_effects.json (for build_shells.py's EffectParams). |
| `late_patches_0.12.6x.json` | Shared module used by the scripts here |
| `mdfpeek.py` | Minimal MH Wilds .mdf2.45 reader: materials, textures, float params (with file offsets). |
| `rcol_inspect.py` | Shared module used by the scripts here |
| `rcol_set_block.py` | Set an app.col_user_data.AttackParamEm field on chosen attack sets (by lookup ID), in place. |
| `rcol_shape_ids.py` | Give every shape in an rcol a unique per-shape ID (the int REasy calls ShapeInfo.status, v25+). |
| `rcol_wilds.py` | REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block. |
| `reasy_env.py` | Shared module used by the scripts here |
| `rise2wilds_rcol.py` | Convert a Rise enemy attack rcol (v20) to a Wilds attack rcol (v38). |
| `rise_mines.py` | Rise gas-mine and hellfire-bomb launch data (EmShell007 move params) -> M.mine / M.bomb in shells_data.lua. |
| `rise_motseq_filters.py` | Rise motion-sequence filter lists -> out/rise_motseq_filters.json (for build_shells.py's M.filters). |
| `rsz_user.py` | REasy-backed .user file editing: load, clone instance subgraphs, set fields, rebuild. |
| `rszparse.py` | Minimal RSZ parser: walks every instance's fields with a template and checks byte consumption. |
| `templates/` | Template files the scripts fill in (see each script) |
| `texio.py` | Decode / re-encode MH Wilds .tex.241106027 textures (BC1/BC3/BC4/BC5/BC7/RGBA8). |
| `texpeek.py` | Peek at MH Wilds .tex.241106027: header, mips, which mips are GDeflate (magic 0xFB04). |

## Run

What the repo's `build_all.sh` runs for this step (variables and paths as set up in [Step 0](../Step%200%20-%20Setup/README.md)):

```sh
$P3 -I "$S7/build_hellfire_vfx.py"
cp "$STM/Art/VFX/EffectProvider/Enemy/em1089/epvr_em1089.pfb.18" "$OUT/epvr_em1089_before_0122.pfb.18"
$P3 -I "$S7/build_mizutsune_vfx.py"
$P3 -I "$S7/build_dust_vfx.py"
$P3 -I "$S7/apply_late_overlay.py" "$REL" "$PORT"
$PY -I "$S7/gen_ajarakan_effects.py"
$PY -I "$S7/rise_motseq_filters.py"
rm -f "$PORT/host_shell_creator_backup.user.3"
$PY -I "$S7/build_shells.py"
```

---

[← Step 6 - Lua Runtime & Rise AI](../Step%206%20-%20Lua%20Runtime%20%26%20Rise%20AI/README.md) · [Step 8 - Sound & Music →](../Step%208%20-%20Sound%20%26%20Music/README.md)
