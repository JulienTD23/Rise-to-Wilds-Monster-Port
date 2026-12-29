# Step 1: Extract the Rise data

[← Back to the guide](../README.md)

Pull every file the Rise monster owns, plus the files that describe its behaviour, before converting anything. For Magnamalo that’s everything under `em089` in `mhrisePC.list`, plus its sound and music.

**Tools:** `re_extract.py` (lists paths from `mhrisePC.list`, handles Rise’s encrypted pak entry tables: header feature 8, RSA + XOR table cipher, per-resource cipher) and `rise_extract_bgm.py` / `rise_pull_wem.py` for music banks and single `.wem` tracks from the streaming `.pck` files. Grep the list for the monster ID and run the extractor with `--list`.

What to pull, and what each is for later:

| Rise data | Format | Used in |
| --- | --- | --- |
| Mesh, materials, textures | `.mesh`, `.mdf2.23`, `.tex` | Step 3 (model) |
| Motion lists, motion bank, motion tree (bank 50) | `.motlist.528` / `.mot.495` (clip 43) | Step 4 (motions) |
| Motion FSM | `em089.motfsm2` | Step 6 (attack programs: which motion follows which) |
| AI ThinkData | `ai_fsm_user_data`, `act_tbl_user_data` `.user` | Step 6 (the brain’s decision trees) |
| Collision | body, attack and shell `.rcol` (v20) | Steps 5 and 7 |
| Meat, parts, breaks | parts / meat `.user` | Step 3 (`Param_Parts`) |
| Shell data | EmShell001 / 007 / 008 / 301 prefabs and params | Step 7 (projectiles) |
| Catch data | `em089_no_mediation_catch_data.user` | Step 10 (grab) |
| Sound | em089 `.bnk` / `.pck`, WEL lists | Step 8 |
| Music | `bgm_qt_ev_str.bnk` + its `.wem` | Step 8 |

Keep a reference layout and never edit it in place: `ref/rise/` for Rise files, `ref/wilds/` for the host and template files, `work/` for intermediates and `out/<Mod>/` for what ships.

Also extract, from Wilds, with `wilds_extract.py --pattern` (it can follow references with `--follow N`):

- the host’s whole `gamedesign/enemy/em0152` folder, its prefab, motion folder and sound container / trigger lists;
- one monster with the effects you want to borrow (Magnamalo’s hellfire is recoloured Ajarakan, em0159);
- `bgm_resident_ev.sbnk` (the resident music bank).

**Check:** every Rise file the motion FSM and AI name is present. The AI references motions by bank and ID; a missing motlist shows up later as “stray motion” lines in the runtime log.

## Files in this folder

| File | What it is |
| --- | --- |
| `names.py` | Recover pak entry names by hashing candidate paths harvested from the pak's own files. |
| `pak.py` | Minimal RE Engine PAK (KPKA v4) reader: list entries, sniff magic, optionally extract. |
| `pak_extract_named.py` | Extract a mod's .pak (KPKA, unencrypted entry table) with real file names. |
| `pdump.py` | Dump a Wilds pfb/user/scn via REasy: every instance with its fields (objects shown as #index). |
| `rcol_wilds.py` | REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block. |
| `rdump.py` | Pretty-print a parsed RSZ file (Rise or Wilds) as an object tree. |
| `re_extract.py` | re_extract.py - extract only the files named in a .list from RE Engine .pak archives. |
| `reasy_env.py` | Shared module used by the scripts here |
| `rise_extract_bgm.py` | Extract Monster Hunter Rise music files (Wwise banks and packages) straight from the game's .pak files. |
| `rise_pull_wem.py` | Pull single Wwise tracks (.wem) out of Monster Hunter Rise's streamed music packages. |
| `rsz_user.py` | REasy-backed .user file editing: load, clone instance subgraphs, set fields, rebuild. |
| `rszparse.py` | Minimal RSZ parser: walks every instance's fields with a template and checks byte consumption. |
| `texpeek.py` | Peek at MH Wilds .tex.241106027: header, mips, which mips are GDeflate (magic 0xFB04). |
| `wilds_discover.py` | wilds_discover.py - find and extract monster (emXXXX) files from RE Engine paks that have NO file list |
| `wilds_extract.py` | wilds_extract.py - extract only the files named in a .list from RE Engine .pak archives. |

---

[← Step 0 - Setup](../Step%200%20-%20Setup/README.md) · [Step 2 - Host & Registration →](../Step%202%20-%20Host%20%26%20Registration/README.md)
