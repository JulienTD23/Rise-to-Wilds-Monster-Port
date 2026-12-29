# Porting a Monster from MH Rise to MH Wilds

A complete, scripted pipeline for bringing a Monster Hunter Rise monster into Monster Hunter Wilds, written up step by step, with every script it uses. The worked example is **Magnamalo Wilds** (v0.12.105).

## Repository layout

Each step of the guide has its own folder: its write-up (`README.md`) and every script, template and data file that step uses. Shared modules are copied into each folder that needs them, so a folder works on its own.

| Folder | What happens there |
| --- | --- |
| [Step 0 - Setup](Step%200%20-%20Setup/) | Prerequisites, tools, registries, input layout |
| [Step 1 - Extraction](Step%201%20-%20Extraction/) | Extract the Rise data |
| [Step 2 - Host & Registration](Step%202%20-%20Host%20%26%20Registration/) | Choose a host and register the monster |
| [Step 3 - Model, Materials & Parts](Step%203%20-%20Model%2C%20Materials%20%26%20Parts/) | Model, materials and parts |
| [Step 4 - Motions & Host Action Remap](Step%204%20-%20Motions%20%26%20Host%20Action%20Remap/) | Motions and the host action remap |
| [Step 5 - Collision](Step%205%20-%20Collision/) | Collision: hitboxes, hurtboxes, press |
| [Step 6 - Lua Runtime & Rise AI](Step%206%20-%20Lua%20Runtime%20%26%20Rise%20AI/) | The Lua runtime and the Rise AI brain |
| [Step 7 - Shells, Projectiles & VFX](Step%207%20-%20Shells%2C%20Projectiles%20%26%20VFX/) | Shells, projectiles and VFX |
| [Step 8 - Sound & Music](Step%208%20-%20Sound%20%26%20Music/) | Sound: SE bank, music bank, external SFX |
| [Step 9 - Quests](Step%209%20-%20Quests/) | Quests |
| [Step 10 - Gameplay Systems](Step%2010%20-%20Gameplay%20Systems/) | Gameplay systems |
| `build_all.sh` | Runs every step in order (see [Building](#building)) |
| `docs/` | Development notes and handoff documents |

## Overview

A Rise monster runs in Wilds as a new monster built on top of a retail one. The retail monster (the host) supplies the code. The ported monster supplies its own mesh, motions, collision, effects and sound. A Lua brain plays the Rise monster’s own AI on top. Magnamalo Wilds (v0.12.105) is built this way on **em0152 Chatacabra**, with about 12,000 lines of Lua, 80 `.user` files and 9 converted motlists.

Why a host: every Wilds monster’s behaviour is C# compiled into the game. A new monster can’t bring new classes, but it can borrow an existing monster’s classes (its action list, damage handling, traps, mount, death) and swap everything you see and hear.

The work splits into four layers:

1. **Registration**: the game learns a new monster ID, its name, quest and stats. This uses kassent’s plugins (EnemyRegistry, User Data Extension, RE Class Injector) and PermanentEventQuest, all configured with JSON.
2. **Assets**: Rise files converted to Wilds formats: mesh, materials, textures, motions, collision, shells and effects, sound and music.
3. **Host plumbing**: the host’s prefab and data files copied under the new identity, with every reference to the host’s body (parts, joints, motion groups, collision request sets) pointed at the new one.
4. **Runtime**: a REFramework Lua mod that holds the host’s AI back and plays the Rise AI instead. It also adds everything the host can’t do: hellfire, the grab, the power clash, music switching and many fixes.

```mermaid
flowchart LR
  A["<b>MH Rise files</b><br/>mesh, textures · motlists, motion FSM<br/>rcol, parts, shells · AI think trees<br/>sound, music"]
  B["<b>Python converters</b> (this repo)<br/>rise2wilds_mot, _rcol, _body · build_parts<br/>build_shells · build_motion_ext<br/>build_moveset · bank builders"]
  subgraph W["In game: MH Wilds"]
    D["<b>Registration</b><br/>EnemyRegistry, UDE, quests"]
    C["<b>Ported assets</b> (natives)<br/>mesh, motions, rcol, banks"]
    E["<b>Lua runtime</b><br/>Rise AI brain, shells, grab,<br/>music, fixes"]
    H["<b>Host: em0152 Chatacabra</b><br/>actions, reactions, physics"]
  end
  A --> B
  B --> C
  B --> D
  B --> E
  D -- "new identity" --> H
  C -- "plays the port's motions" --> H
  E -- "holds its AI, plays motions" --> H
```

Only the Lua runtime knows the monster is a port; everything else is ordinary game data the host loads under its new name.

### How to read this guide

The steps follow the order the mod was built in. Each step says what goes in, which tool does it, what comes out, and how to check it. Each step has its own folder in this repo, holding every script that step uses; script names refer to those folders. Where a step names Magnamalo values (IDs, motions, frames), treat them as worked examples.

Two things to know before starting:

- **The host is Chatacabra, not Doshaguma.** The mod’s code comments and notes say “Doshaguma” throughout. That was a naming mistake early on (only the material template came from Doshaguma, `ch90_150`). The identity, prefab, classes and actions are em0152’s.
- **The whole build is scripted.** The repo’s `build_all.sh` rebuilds the released mod from the game files and the Rise extraction. A few late edits are kept as recorded data; [How close the rebuild is](#how-close-the-rebuild-is) lists them.

## Building

1. Set up tools and inputs: [Step 0 - Setup](Step%200%20-%20Setup/README.md).
2. Run `PORT_ROOT=~/rise2wilds sh build_all.sh /path/to/MagnamaloWilds_install.zip`.
3. The mod is built in `$PORT_ROOT/out/MagnamaloPort`; zip that folder for Fluffy Mod Manager.

To port a different monster, work through the steps in order and replace the Magnamalo values each one names.

## Testing and debugging

Every change went through the same loop: build, check offline, package, test in game, read the log beside a clip, fix. The 0.12 series of Magnamalo alone went round it more than 100 times.

1. **Bump `VERSION`** in the runtime and add a changelog entry to `NOTES.md` (what the user saw, the cause found in the log, the fix, what to look for next time).
2. **Syntax and globals:** `luac -p` on every changed file, then compare the globals each file uses before and after. A new global is almost always a typo: `luac -l -l -p file.lua | grep -oE '_ENV "[A-Za-z_0-9]+"' | sort -u`.
3. **Simulator:** `python3 sim_moveset.py TICKS SEED [TDIST MODE]` runs the real `moveset.lua` under Lua 5.4 (lupa) against a mocked game. Modes: `locale`, `locale_noarea`, `arena_cart`, `ruins`, `ruins_packed`, `ruins_none`. Compare with the last build’s numbers (for Magnamalo, `3600 1` gives 20 programs ending normally and one flinch).
4. **Focused tests:** `python3 sim_moveset.py tests/<name>.lua`. Each test extracts one function from the shipped file and drives it with mocks: `dive.lua` (heat-seeking), `chase.lua` (straight chase), `capture.lua`, `offset.lua`, `stagger.lua` (fireball spacing), `launch.lua`, `face.lua`, `fast.lua`, `harness.lua`, `perf.lua`, `prof_gc.lua`.
5. **Package** with `modinfo.ini` at the root, as a Fluffy Mod Manager zip.
6. **In game:** turn on “Write a log for bug reports”, play, and send back `reframework/data/<Mod>/motion_log.txt` with a short clip of the moment.

### The log

One line per event, prefixed by the frame number. The lines that answer most questions:

| Line | Tells you |
| --- | --- |
| `action cWait -> cDamageMax (N frames)` | Every host action change and how long the last one ran |
| `motion 2,214 -> 2,222 in cWait` | Every motion change (bank, ID) |
| `moveset: Attack 31 HeatEndBite (dist 4.6, angle -7)` | Each brain decision and why it was in range |
| `... finished: end / interrupted by X / stalled after N s` | How each program ended |
| `moveset: host reaction X passes` / `held back the host's X` | The request guard at work |
| `perf: 600 frames, avg ms (fps) ...; mod ms/frame` | The profiler, every 600 frames: Magnamalo costs 0.3–0.55 ms a frame |

### Performance rules (REFramework)

- Cache method and field definitions once per type and call through them (`fast.lua`); `obj:call("name")` looks the name up every call.
- Don’t hook tiny getters and setters. Leave hot hooks early by comparing raw addresses before making objects.
- Keep everything local. Turning the log off is itself a noticeable gain.


## Packaging and release checklist

The mod ships as one Fluffy Mod Manager zip: a folder holding `modinfo.ini`, `natives/` and `reframework/`. Before a public release:

- [ ] `modinfo.ini`: real name, description, version matching the runtime’s `VERSION`, author
- [ ] Settings: every key in the runtime’s defaults table with its final value; only player-facing keys saved (Magnamalo saves two: battle theme and log)
- [ ] Panel: the developer panel off (`DEV_PANEL = false`); the release panel shows only player options
- [ ] Logging off by default; repeated errors throttled
- [ ] Every hook scoped to the ported monster or the master player
- [ ] No `[Missing file]` at boot; every path the registration names exists in the zip
- [ ] Quest text filled in, in every language you ship
- [ ] README: required plugins and versions (REFramework, RE Class Injector, User Data Extension, EnemyRegistry, PermanentEventQuest), the fixed ID and quest IDs so other authors can avoid them, “single player only” (attacks, shells and the brain run on the host’s master side only)
- [ ] Music caveat: the mod replaces `bgm_resident_ev.sbnk`; other music mods need merging (`merge_bgm_banks.py`)
- [ ] Credits for the plugins and mods your work builds on (see [Credits](#credits))
- [ ] A last full hunt on each quest with the release zip, logging on

## Pitfalls we hit, with fixes

Each of these cost at least one test round. `NOTES.md` has the full entry for each.

| Symptom | Cause | Fix |
| --- | --- | --- |
| Crash at quest load in `cEmModuleRide.clearOnUpdate` | Host data still named the host’s part GUIDs | Remap every part GUID and joint hash in every host file the monster loads (Step 2) |
| Crash when linking weak-point hurtboxes | Weak points linked as category 1 | Link them as parts (category 0) |
| No aggro, no collision, no damage taken | Body and sensor rcols used kassent’s request-set layout, which the host’s code never switches on | Rebuild them in the host’s own layout (`host_layout_rcol.py`) |
| Files load short, crash now and then | REasy without the inline-struct patch drops `Nullable` fields | Use the patched REasy; validate RSZ files by checking every byte is consumed |
| No title or hub music | One playlist placed under two switches | One node, one parent: build a copy per switch |
| All music silent | Rise RTPC block cut at a fixed offset, leaving half an entry | Walk the parameter block field by field (`rtpc_offset()`) |
| Settings reset after a restart | Keys missing from the defaults table aren’t reloaded | Put every key in the defaults table |
| Perfect guard broke on every monster | A guard hook didn’t check the attacker | Scope hooks to the ported monster |
| Idles mid-fight in big areas | Leash measured from his spawn point | Leash by area: the hunter’s area vs his |
| Spawned by a camp in Wyveria | The game ignores the quest area for a ported monster; first fix passed the wrong ID form | Warp with `getAreaMovePos(stage, area)` (Step 9) |
| Ran in circles after a cart in the arena | Chasing a hunter in camp, off the navigation mesh | Same area leash in the arena |
| Backflip slam hung in the air | Landing waited for a fall that a ledge had stopped | Land when he drops less than 0.1 m over 10 ticks |
| Chase ran sideways into walls | The host’s dash starts along his facing with a wide turn | Turn him straight at the hunter while dashing; end the run if it stalls |
| Three fireballs read as one | Rise fires them 2 frames apart | 0.12 s between launches in a volley |
| Mesh parts flicker or reset | The game rewrites the host’s mesh parts every frame | Set them every frame (and disable the host’s parts manager) |
| Capture did nothing | The quest was a slay quest | None needed; captures are now blocked on purpose |
| “Doshaguma” everywhere in the code | The host was misnamed early on | The host is em0152 Chatacabra; check IDs against the dump, not memory |

## How close the rebuild is

Run from an empty folder, `build_all.sh` reproduces the 0.12.105 release byte for byte in 189 of its 192 files. The
other three:

- The attack and shell collision files differ only in the GUIDs of copied shape groups, which the first build made at
  random. The scripts now derive them from the source GUID, so rebuilds repeat exactly. Nothing in the game refers
  to these GUIDs.
- The release's `redirect.lua` predates the 0.12.76 ride-motion change (11 lines). The rebuilt one names the
  Marionette motions the motion bank plays.

A few late edits were tuned by hand in game. They are kept as data and re-applied:

| What | Where it's kept |
| --- | --- |
| MeshConstraintData attach points (0.12.75) | `Step 3 - Model, Materials & Parts/mesh_constraints_0.12.75.json`, written by `mesh_constraints.py apply` |
| Small value edits in efx 340, 360, 959, 960 and `epvr_em1089` (0.12.6x) | `Step 7 - Shells, Projectiles & VFX/late_patches_0.12.6x.json`, applied only where the bytes are the expected ones |
| The Teostra effect layer (`epvr_em1089_ts`, efx 701–707, 799 and collision, 9 shared efx, `TeoOEM`) | Copied from the release zip by `apply_late_overlay.py` (game-derived, so not in this repo) |
| Quests 10190–10192 | `Step 9 - Quests/quest_variants.json`: overrides applied to quest 10189 |

The music bank and the two icons also come from the release zip: the music chain needs your own copies of Rise's
music packages and the remix audio (Step 8 has the scripts and the order).

For a new port, make these your own way: place attach points in the RE Engine editor or by ray-casting your mesh,
then record them with `mesh_constraints.py extract`; edit one quest by hand, then record it with
`gen_quest_variants.py --extract`.

## Credits

- **kassent**: EnemyRegistry, User Data Extension and RE Class Injector, which make a new monster possible at all,
  and the Wilds Thunderlord Zinogre mod, the first working Rise port. This port's registration, shell and collision
  files were first built on its structure; the templates in this repo are this port's own files with that
  structure.
- **The Tempered Furious Rajang mod**: the custom sound-bank and trigger-list layout the sound templates follow.
- **seifhassine**: [REasy](https://github.com/seifhassine/REasy), used to read and write every RSZ file.
- **alphazolam**: the [RE_RSZ](https://github.com/alphazolam/RE_RSZ) registries.
- **Ekey**: REE.PAK.Tool, whose pak cipher `rise_extract_bgm.py` ports.
- **The Ascendance Backport mod**: Teostra's shell sounds.
- **praydog**: REFramework.

Monster Hunter Rise and Monster Hunter Wilds are Capcom's. The template files and registries here describe the
games' data formats; no game assets are included, and every input comes from your own copies of the games.
