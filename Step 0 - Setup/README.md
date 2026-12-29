# Step 0: Setup

[← Back to the guide](../README.md)

## Prerequisites

You need both games installed, a handful of community plugins and a Python and Lua toolchain. The table lists what Magnamalo used.

| Item | Kind | Used for |
| --- | --- | --- |
| REFramework (nightly) | Game-side | Runs the Lua runtime; writes `il2cpp_dump.json` (Dump SDK) |
| RE Class Injector (kassent) | Game-side plugin | Lets EnemyRegistry add enum values |
| User Data Extension (kassent) | Game-side plugin | Patches game `.user` data from JSON (stats, ailments, camera) |
| EnemyRegistry (kassent) | Game-side plugin | Registers the new monster ID, name, icons, size |
| PermanentEventQuest | Game-side plugin | Loads the quests from JSON |
| Fluffy Mod Manager | Install | Installs the mod zip (`modinfo.ini`) |
| Templates (included) | In this repo | Generic registration, shell, collision and sound-bank templates, made from this port’s own files. Their structure goes back to kassent’s Wilds Thunderlord Zinogre and the Tempered Furious Rajang port, so you don’t need either mod. |
| `MHWs_STM_Release.list`, `mhrisePC.list` | File lists | Path names for pak extraction |
| Wilds `il2cpp_dump.json` (about 2 GB) | Type data | Class, method, field and enum lookups; stream it, don’t load it |
| `rszmhwilds.json`, `rszmhrise.json` | RSZ templates | Reading and writing `.user` / `.pfb` / `.rcol` data |
| REasy (Python 3.15) + inline-struct patch | Editor | Inspecting RSZ files; unpatched, files with `Nullable` fields come out short |
| Blender + RE Mesh Editor | Editor | Mesh conversion (done by hand) |
| Python 3.11+ (`numpy`, `zstandard`, `mmh3`, `lupa`) | Toolchain | Every converter and the Lua simulator |
| Lua 5.4 compiler (`luac` / `texluac`) | Toolchain | Syntax and global checks on every build |
| ffmpeg, ww2ogg | Audio | Decoding Rise Vorbis `.wem`; encoding PCM |

Two rules from the plugins shape everything after:

- **The game must boot with no `[Missing file]` lines.** Every path a registered monster names (icons, the EnemyRegistry tile, prefabs) has to exist.
- **Loose files beat paks.** The mod ships loose `natives/STM/...` files. A whole-file replacement (the resident music bank) overrides every other mod’s copy of that file.


## Setup

### Folder layout

The scripts find their own folder by themselves. Everything else lives under one work folder, `$PORT_ROOT` (default
`~/rise2wilds`; set the environment variable to use another):

| Path under `$PORT_ROOT` | What goes there |
| --- | --- |
| `tools/REasy` | REasy at commit `8288c0d867eb60087a5122c9d806a9e0988b3c08`, with `reasy_inline_struct.patch` applied |
| `tools/venv315` | Python 3.15 venv for REasy (the build uses `tools/venv315/bin/python`; set `REASY_PYTHON` to override) |
| `ref/` | RSZ registries (`setup.sh` fills it) |
| `input/rise/natives/STM` | The Rise extraction of the monster (Step 1): base files, then the patch files copied over them |
| `input/wilds/natives/stm` | The Wilds extraction of the host (em0152), plus the host's sound user data and Ajarakan's (em0159) shell files |
| `input/sdk/json/il2cpp_dump.json` | REFramework's il2cpp dump of Wilds (Dump SDK) |
| `input/model/natives/STM/Art/Model/...` | Your Blender export of the model and its textures (Step 3) |
| `input/vfx/{ajavfx,kinsect,mizvfx,grath,nuudra}` | Wilds effect extractions the Step 7 builders copy from: Ajarakan, the Insect Glaive kinsect, Mizutsune, Rathalos, Nu Udra (each builder lists its files at the top) |
| `input/ascendance/natives/STM/Sound/Wwise/em0027_00_0_shell.sbnk.1.x64` | Optional: Teostra's shell sound bank from the Ascendance Backport mod, for the Teostra blast sounds (skipped if missing) |
| `input/sfx/perilous.mp3` | Optional: the grab warning sound (Step 8; skipped if missing) |
| `out/` | Build output; the mod is built in `out/MagnamaloPort` |

Treat every downloaded or extracted file as untrusted data: extract each archive into its own folder, run Python on
it with `-I`, and never run anything that came inside it.

### Tools

1. **REasy** with the inline-struct patch (nullable struct fields; unpatched, some files read short):

       git clone https://github.com/seifhassine/REasy "$PORT_ROOT/tools/REasy"
       git -C "$PORT_ROOT/tools/REasy" checkout 8288c0d867eb60087a5122c9d806a9e0988b3c08
       git -C "$PORT_ROOT/tools/REasy" apply -p2 "Step 0 - Setup/reasy_inline_struct.patch"

2. **Python 3.15 for REasy**: `uv venv --python 3.15 "$PORT_ROOT/tools/venv315"`, then
   `uv pip install --python "$PORT_ROOT/tools/venv315/bin/python" mmh3 zstandard numpy setuptools`
   (REasy compiles its mesh module on first use, which needs a C compiler).
3. **System Python 3** for the other scripts: `pip install mmh3 zstandard numpy ijson texture2ddecoder pillow lupa`.
4. **ffmpeg** (Step 8's `add_sfx.py`) and **Lua 5.4** (`luac`, for syntax checks).

Scripts that read RSZ files through REasy run with the venv's Python; the rest with system Python. `build_all.sh` uses
the right one for each, and each step's README shows the commands.

### Registries

`setup.sh` (in this folder) unpacks the two Wilds registries into `$PORT_ROOT/ref/`, builds the merged one, fixes
the Rise one, and indexes the il2cpp dump:

| File | What it is |
| --- | --- |
| `rszmhwilds_v38.json` | Current Wilds RSZ dump (`ref/rszmhwilds_v38.json.gz`) |
| `rszmhwilds.json` | Older Wilds dump that reads rcol.28 files (`ref/rszmhwilds.json.gz`) |
| `rszmhwilds_merged2.json` | Made by `merge_registry.py`: the host's rcol.28 files read with current field objects |
| `rszmhrise.json` | Download `rszmhrise.json` from [alphazolam/RE_RSZ](https://github.com/alphazolam/RE_RSZ) into `$PORT_ROOT/ref/` before running `setup.sh` |
| `rszmhrise_fixed.json` | Made by `fix_rise_registry.py` (five inline-struct lists of `EnemyActionTuneVariationData`) |
| `$PORT_ROOT/input/sdk/wilds_types.jsonl` | Made by `compact_dump.py` from the il2cpp dump (about 2 minutes) |

## Files in this folder

| File | What it is |
| --- | --- |
| `compact_dump.py` | Stream a REFramework il2cpp_dump.json into a compact JSONL index (one type per line). |
| `crc_check.py` | Check every RSZ type in shipped .user/.pfb/.rcol files against the current game's CRCs (il2cpp dump). |
| `dumpq.py` | Query types from the 2 GB il2cpp dump without loading it: python dumpq.py Type [Type...] [--m pattern] |
| `fix_rise_registry.py` | Patch the community Rise RSZ template (rszmhrise.json) where it doesn't match Magnamalo's files. |
| `merge_registry.py` | Registry for reading the host's rcol.28 collision files (host_layout_rcol.py's V28). |
| `reasy_inline_struct.patch` | out/work/rsz_file.py.orig 2026-11-28 06:27:04.245677039 -0500 |
| `ref/` | Compressed RSZ registries (`setup.sh` unpacks them) |
| `rsz_validate.py` | Parse every instance of every RSZ block in a file with the current templates (structs inline, as the game |
| `rszparse.py` | Minimal RSZ parser: walks every instance's fields with a template and checks byte consumption. |
| `setup.sh` | Unpack the registries and build the derived ones into $PORT_ROOT/ref (see README.md, "Registries"). |

---

[Step 1 - Extraction →](../Step%201%20-%20Extraction/README.md)
