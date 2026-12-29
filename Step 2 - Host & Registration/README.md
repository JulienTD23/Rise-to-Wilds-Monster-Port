# Step 2: Choose a host and register the monster

[← Back to the guide](../README.md)

Pick the retail monster whose classes best fit the port, give the port its own identity, and copy the host’s prefab and data under that identity. After this step the game spawns “a host with a new name” in your quest; it still looks and moves like the host.

## Choosing the host

Compare the port’s needs with each candidate’s action classes (list them from the dump: `app.EmXXXX_00Action.c*`) and prefab components:

- **Movement:** ground-only (Magnamalo) or flight (Teostra needed a flyer: Rey Dau, Seregios, Rathalos scored best).
- **Reactions:** flinch, topple, trap, mount, death and capture actions the port can reuse as they are.
- **Body plan:** a similar size and leg count keeps the host’s IK, navigation and ride logic sane.
- **Few species gimmicks:** components tied to the host’s own mesh have to be switched off (Chatacabra’s rock-arm carry manager, model parts and material managers, stain mesh).

Magnamalo uses em0152 Chatacabra. Its tongue and rock-arm attacks never run, because the brain replaces them.

## Identity

| Field | Magnamalo value | Rule |
| --- | --- | --- |
| `fixedId` | 900089 | Pick an unused 9000xx; kassent’s Zinogre is 900057 |
| `enumName` | `EM0152_00_1` | The host’s ID with a new variant number; reuses `app.cEm0152_00Extend` |
| Asset folder | `Em1089` / `em1089` | Rise ID with a leading 1, kept apart from vanilla paths |
| Model path | `ch90/089/0000` | Rise’s character number |
| Quest IDs | 10189–10192 | One block per mod |

## Registration files

`gen_registration.py` writes them from generic templates and a monster config (fixed ID, enum, names, size, weakness, quest text):

- `reframework/data/EnemyRegistry/900089.enemy.json`: ID, names, icons, size (Rise base size 1820.89), stages.
- `reframework/data/UserDataExtension/30_<Mod>/*.userdata.json`: rows added to the game’s common tables (`EmParamBadCondition2` presets, `EmParamDifficulty2` rates, camera).
- The mod’s own GUIDs are listed in the monster config. Leave them out for a new port and new ones are made from the config’s name, so two ports never share one. Vanilla GUIDs (uuid4) stay as they are.

## Host files under the new identity

`build_host_files.py` copies the host prefab, package, resident and stage-resident files to `Em0152_00_1` names. It changes strings only by **same-length UTF-16 replacement** (`ch90_152` → `ch90_089`, `Em0152_00` → `Em1089_00` and so on), so no byte moves. Parsing and rewriting a whole prefab failed on newer native components; swapping in place never did.

`build_host_remap.py` then fixes every host data file the monster still loads that refers to the host’s body:

- **Part GUIDs** (16 bytes): Chatacabra’s part, meat, break and weak-point GUIDs → the port’s (from Step 3’s `Param_Parts`). A missing one crashes at quest load in `cEmModuleRide.clearOnUpdate`.
- **Joint hashes** (4 bytes): murmur3 of the UTF-16 joint name, seed `0xFFFFFFFF` → the hash of the closest joint on the port’s skeleton.
- Files: `Param_Constraint` (ride seats), `ControlGm`, `PartsEffect`, `PartsBreakReward`, `Basic`, `Visual`, `KeepOffsetFilter`, `EraseDie`, `ShellCreatorInfo`, `BTableList`, `BTable_Ride`, the bend filters, `TrapIvy`, `ShockAbsorberParameter`, `ParamPack`.
- `Param_Visual`: `IsUseZiva` off. The host’s Ziva soft-body data doesn’t fit a foreign mesh.

**Check:** boot with no `[Missing file]`; start the quest; the log line `enemy id resolved: fixed 900089 -> N` appears and the monster spawns. Crashes here are almost always a part GUID or joint hash the remap missed: search every host file for the host’s GUIDs.

## Files in this folder

| File | What it is |
| --- | --- |
| `build_host_files.py` | Generate Magnamalo's host files (identity EM0152_00_1) from Doshaguma's, by same-length UTF-16 |
| `build_host_remap.py` | Give Magnamalo its own copies of the Doshaguma data files that refer to Doshaguma's body. |
| `gen_registration.py` | EnemyRegistry declaration, User Data Extension patches and the main quest for a ported monster. |
| `make_icon.py` | Rise boss icon -> Wilds tex_emicon (512x512, same format/flags as kassent's working icon). |
| `mesh_skel.py` | Read a mesh's skeleton (names, world matrices) even when its streaming buffers are absent. |
| `outline_icon.py` | 0.12.35 (user): Wilds boss icons carry a dark outline around the artwork; add one to icon_source.png. |
| `rcol_wilds.py` | REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block. |
| `reasy_env.py` | Shared module used by the scripts here |
| `registration/` | Registration templates and this port’s monster config |
| `rsz_user.py` | REasy-backed .user file editing: load, clone instance subgraphs, set fields, rebuild. |
| `templates/` | Template files the scripts fill in (see each script) |

## Run

What the repo's `build_all.sh` runs for this step (variables and paths as set up in [Step 0](../Step%200%20-%20Setup/README.md)):

```sh
$P3 -I "$S2/build_host_files.py"
$P3 -I "$S2/build_host_remap.py"
$P3 -I "$S2/gen_registration.py" "$S2/registration/magnamalo.monster.json" "$PORT/reframework"
```

---

[← Step 1 - Extraction](../Step%201%20-%20Extraction/README.md) · [Step 3 - Model, Materials & Parts →](../Step%203%20-%20Model%2C%20Materials%20%26%20Parts/README.md)
