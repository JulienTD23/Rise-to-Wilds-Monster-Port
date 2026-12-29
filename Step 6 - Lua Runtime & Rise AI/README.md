# Step 6: The Lua runtime and the Rise AI brain

[← Back to the guide](../README.md)

The runtime makes the host behave like the Rise monster. It parks the host in one harmless action, blocks the host AI’s own attack requests, and plays the Rise monster’s AI and attack sequences itself through the host’s motion system. Hit reactions, traps, mounts and death still come from the host.

## Files

| File | Lines | Job |
| --- | --- | --- |
| `magnamalo_runtime.lua` | 2,079 | Finds and binds the monster, collision upkeep, mesh parts, motion guard, sounds, music, power clash, wound flinch, settings, panel, log |
| `magnamalo_port/moveset.lua` | 2,755 | The brain: target sensing, think trees, attack programs, homing, turning, host request guard, leash, capture block |
| `magnamalo_port/moveset_data.lua` | 1,942 | Generated: 177 attack programs, 143 Rise think trees, timers, ranges, homing windows |
| `magnamalo_port/hellfire.lua` | 468 | Hellfire coats, glow, Fury, the gas-break topple |
| `magnamalo_port/shells.lua` + `shells_data.lua` | 1,314 | Projectiles and blasts (Step 7) |
| `magnamalo_port/grab.lua` | 839 | Bite grab, guard rules, grab damage (Step 10) |
| `magnamalo_port/sounds.lua` | 788 | Generated: motion → sound cues (Step 8) |
| `magnamalo_port/redirect.lua` | 1,283 | Generated: direct motion requests → port motions (Step 4) |
| `hitdebug.lua`, `prof.lua`, `fast.lua` | 522 | Hit diagnostics, profiler, cached method calls |

## Compiling the Rise AI

`build_moveset.py` turns Rise’s AI into `moveset_data.lua`. Its inputs come from three exporters (`rise_ai_export.py`, `rise_fsm_export.py`, `rise_ai_reach.py`), plus `rise_actno.py` and `rise_tree_leaves.py`; what they produce:

- **Think trees**: every Rise ThinkData file (`ai_fsm_user_data` + `act_tbl_user_data`) as JSON, and the set reachable from the Master Rank hub (`em089_00_attack_stance_same_main_master`). Each tree is a small state machine whose states pick an action (“Attack 31”) when its conditions hold.
- **Attack programs**: the Rise motion FSM (`em089.motfsm2`) as JSON, and the map from category + action number to FSM state. Each program is a list of states; each state names its motion (direct, left/right pick, or a left/right pick by idle variant from the motion tree) and its transitions (`ME` = motion ended, `T` = always, plus timers and checks).
- Motion names and end frames, and the motion-tree leaves (bank 50).

The brain implements Rise’s condition types in Lua: think conditions `Dist`, `Ang`, `Hp`, `Lot`, `Rnd`, `Cnt`, `Timer`, `Feel`, `Fury`, `Parts`, `Range`, `Rank`, `Stance`, `LR`, `Not`; program conditions `ME`, `Dir`, `Ground`, `Timer`. When a new monster’s AI uses a type not listed, that’s where to add it.

## How the brain drives the host

1. **Bind:** a hook on `app.EnemyCharacter.doLateUpdateBegin` finds the monster by its fixed ID and ticks it every frame.
2. **Donor action:** the host is put in `cWait` with its loop timer paused. While a program runs, the host stays in that action.
3. **Request guard:** hooks on `EnemyCharacter.requestActionOnlyMaster` and `ace.cActionController.changeActionRequest` hold the host AI’s ordinary requests (its own attacks and walks) while the brain is on. Reactions (`cDamage*`, `cToDamage*`, `cDie*`, `cCapture*`, `cRide*`) pass. Leaving a reaction is the host’s job; the brain takes over from the next ordinary action.
4. **Play:** each program state plays its motion with `ace.cCharacterMotionSupporter.setMotionEx` (a cross-fade). Going through the motion supporter means the motion’s own tracks run: attack collision, turning, homing.
5. **Movement the tracks can’t do:** homing windows (Rise’s `PosAdjustTargetDynamic`, scaled to the monster’s size), turn assist during Rise’s turn windows, mirror checks for left/right clips, landing and fall handling for jumps, chase steering, and an early end that blends into the next attack instead of snapping through idle.
6. **Host moves:** the chase run (NaviDash) uses the host’s own `cDash`, steered straight at the hunter.

## Where to look in game

The log (`reframework/data/<Mod>/motion_log.txt`, written when “Write a log for bug reports” is on) records every decision: `moveset: Attack 31 HeatEndBite (dist 4.6, angle -7)`, every motion change, every host request let through or held, and every finish reason. Read it beside the video clip of the same moment.

**Check:** run `sim_moveset.py 3600 1` before every build (Step 13). In game, he should attack in Rise-like strings, never idle in combat for long, and never play a host attack.

## Files in this folder

| File | What it is |
| --- | --- |
| `build_moveset.py` | Compile Magnamalo's Rise Master Rank AI and attack programs into a Lua data module. |
| `rcol_wilds.py` | REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block. |
| `reasy_env.py` | Shared module used by the scripts here |
| `rise_actno.py` | Rise action numbers -> motion-FSM states, for build_moveset.py. |
| `rise_ai_export.py` | Export Magnamalo's Rise AI user files (ai_fsm_user_data + act_tbl_user_data) to nested JSON. |
| `rise_ai_reach.py` | Walk Rise ThinkData references from given roots; report files, ActionSet uses, condition/action types. |
| `rise_fsm_export.py` | Export a Rise motfsm2 completely: nodes, children, start states, transitions (+conditions), actions (+fields). |
| `rise_fsm_select.py` | Dump how Rise motfsm2 selects Attack sub-states: child conditions of a node. |
| `rise_homing.py` | Rise distance-homing windows (EnemyDynamicHomingDistPosAddTrack, unfiltered) with the clip's own root travel |
| `rise_root_trans.py` | Root-bone translation of every Rise Magnamalo motion: horizontal distance covered, peak height, key count. |
| `rise_root_yaw.py` | Root-bone yaw change (degrees) of every Rise Magnamalo motion; mirrored entries get the opposite sign. |
| `rise_tree_leaves.py` | Rise motion trees (bank 50, em089_00_tree.motlist) -> their leaf motions, for build_moveset.py. |
| `rszparse.py` | Minimal RSZ parser: walks every instance's fields with a template and checks byte consumption. |
| `runtime/` | The hand-written Lua runtime and `modinfo.ini` (the mod’s own code) |
| `sim_flights.lua` | Flight test for shells.lua (0.11.9): a bomb motion, the two-mine tail flick and the panel test bomb. |
| `sim_hitdebug.lua` | Mock test for hitdebug.lua: one attack set on for 3 ticks, then off; a held group released at program start. |
| `sim_moveset.lua` | Offline simulation of magnamalo_port/moveset.lua with a mocked Doshaguma host. |
| `sim_moveset.py` | Run scripts/sim_moveset.lua (or another sim file) under Lua 5.4 via lupa: sim_moveset.py [sim.lua] [args...] |
| `sim_shells.lua` | Shared module used by the scripts here |
| `tests/` | Focused offline Lua tests (run after a build) |
| `think_print.py` | Compact print of Rise EnemyThinkData files from out/rise_em089_ai.json. |

## Run

What the repo's `build_all.sh` runs for this step (variables and paths as set up in [Step 0](../Step%200%20-%20Setup/README.md)):

```sh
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
```

---

[← Step 5 - Collision](../Step%205%20-%20Collision/README.md) · [Step 7 - Shells, Projectiles & VFX →](../Step%207%20-%20Shells%2C%20Projectiles%20%26%20VFX/README.md)
