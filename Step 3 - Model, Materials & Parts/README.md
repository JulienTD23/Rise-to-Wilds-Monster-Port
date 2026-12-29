# Step 3: Model, materials and parts

[← Back to the guide](../README.md)

The port keeps its **own Rise skeleton**: the motions in Step 4 are Rise’s, so joint names and rest pose must stay Rise’s. Only the file formats change. This is the one step done by hand rather than by script.

## Mesh (by hand, Blender)

1. Import the Rise mesh with RE Mesh Editor (game set to Rise).
2. Keep the armature, joint names and weights as they are. Don’t retarget to the host’s skeleton.
3. Split anything that must disappear on its own: Magnamalo’s tail is a second mesh, `ch90_089_0000_tail.mesh`, for the tail sever.
4. Switch the active game to Wilds and export `.mesh.241111606` into `natives/STM/Art/Model/Character/ch90/089/0000/`.

## Materials and textures

- `.mdf2.45`: start from a Wilds monster material (Magnamalo used Doshaguma’s `ch90_150`), rename the materials to the mesh’s material names, and point the texture slots at the converted Rise textures. `fix_mdf.py` checks the names match and neutralises textures left over from the template (they belong to another monster’s UVs).
- `.tex.241106027`: `texio.py` reads and writes Wilds textures (BC1/3/4/5/7, RGBA8). GDeflate-compressed mips decode through `gdeflate.py`; written mips are stored uncompressed, which the engine accepts.
- `mdfpeek.py` lists a material file’s materials, textures and float parameters with their offsets, for value-only patches.

## Parts, hitzones, breaks

`build_parts.py` builds `Em1089_00_Param_Parts.user` from the Rise meat, part and break data, using the host’s `EmParamParts` as the template and the conversion rules from kassent’s Zinogre:

- Hitzones copied 1:1; Rise Elect becomes Wilds Thunder.
- Part vitals ×1.5.
- One multi-part pool per breakable part; wounds per main part.
- Secondary hitzones inside a Rise part group (blades, horn, shell) become **weak points** linked to their part, the way the host handles its tongue.
- It also writes `parts_map.json` (Rise group/meat → Wilds part or weak-point GUID), which the body rcol builder in Step 5 and the host remap in Step 2 read.

State-dependent hitzones (Magnamalo’s hellfire-clad face, arms, tail) use the part’s alternative hitzone slot (`Custom1`). The runtime switches it when a coat goes on or off.

## Mount seats

The rider’s seat lives in `Param_Constraint.user` category 0 (skeleton constraints with `EnemyConstraintExtendData_Ride`), not in `MeshConstraintData`. Magnamalo’s seats are on `Head_00` (0, 0.95, -0.2) and `Spine_01` (0, 1.45, -0.4), written as a value-only patch.

**Check:** the monster spawns with its own body. If it’s invisible, the mesh path in the prefab or the mdf2 material names are wrong. If it’s stretched, a joint was renamed or the skeleton was retargeted. Pink means a texture path is wrong.

## Files in this folder

| File | What it is |
| --- | --- |
| `build_parts.py` | Build Magnamalo's Wilds Em0089_00_Param_Parts.user from Rise meat/part/break data. |
| `fix_mdf.py` | Clean Magnamalo's mdf2: match mesh material names and neutralise textures left from the |
| `fix_ride_constraint.py` | 0.12.76: move the two mount seats in Em1089_00_Param_Constraint.user.3 (value-only patch, in place). |
| `gdeflate.py` | Pure-Python GDeflate decoder (DirectStorage tile streams, as used by MH Wilds .tex mips). |
| `mdfpeek.py` | Minimal MH Wilds .mdf2.45 reader: materials, textures, float params (with file offsets). |
| `mesh_constraints.py` | Magnamalo's MeshConstraintData attach points (0.12.75 two-seat layout), kept as data. |
| `mesh_constraints_0.12.75.json` | Shared module used by the scripts here |
| `mesh_skel.py` | Read a mesh's skeleton (names, world matrices) even when its streaming buffers are absent. |
| `rcol_inspect.py` | Shared module used by the scripts here |
| `rcol_wilds.py` | REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block. |
| `rdump.py` | Pretty-print a parsed RSZ file (Rise or Wilds) as an object tree. |
| `reasy_env.py` | Shared module used by the scripts here |
| `rsz_user.py` | REasy-backed .user file editing: load, clone instance subgraphs, set fields, rebuild. |
| `rszparse.py` | Minimal RSZ parser: walks every instance's fields with a template and checks byte consumption. |
| `texio.py` | Decode / re-encode MH Wilds .tex.241106027 textures (BC1/BC3/BC4/BC5/BC7/RGBA8). |
| `texpeek.py` | Peek at MH Wilds .tex.241106027: header, mips, which mips are GDeflate (magic 0xFB04). |

## Run

What the repo's `build_all.sh` runs for this step (variables and paths as set up in [Step 0](../Step%200%20-%20Setup/README.md)):

```sh
mkdir -p "$STM/Art/Model/Character/ch90/089/0000"
cp -r "$MESH/." "$STM/Art/Model/Character/ch90/089/0000/"
$PY -I "$S3/fix_mdf.py" "$MESH" "$STM/Art/Model/Character/ch90/089/0000"
$PY -I "$S3/build_parts.py" "$STM/GameDesign/Enemy/Em1089/00/Data/Em1089_00_Param_Parts.user.3" "$PORT/parts_map.json"
$P3 -I "$S3/fix_ride_constraint.py" "$STM/GameDesign/Enemy/Em1089/00/Data/Em1089_00_Param_Constraint.user.3"
$PY -I "$S3/mesh_constraints.py" apply "$STM/GameDesign/Enemy/Em1089/00/Data/Em1089_00_MeshConstraintData.user.3" "$S3/mesh_constraints_0.12.75.json"
```

---

[← Step 2 - Host & Registration](../Step%202%20-%20Host%20%26%20Registration/README.md) · [Step 4 - Motions & Host Action Remap →](../Step%204%20-%20Motions%20%26%20Host%20Action%20Remap/README.md)
