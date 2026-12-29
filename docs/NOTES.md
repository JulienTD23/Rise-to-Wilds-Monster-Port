# Magnamalo Wilds — development notes

One entry per build, from 0.12.66 on (0.12.66 to 0.12.82 in summary). Builds up to 0.12.58 are in
NOTES_to_0.12.58.md.

## 0.12.66 – 0.12.75 (summary)
- Fury burst removed; BGM bank merge with kassent's Zinogre / Teostra banks (`merge_bgm_banks.py`); mount ride preset
  `RidePriset` fix; clash_lead back to 1.0; Fluffy Mod Manager bundle grouping.
- 0.12.69: BackBite no longer inflicts blast (`bite_no_blast`); 0.12.71 mount point snapping + `ride_topple_extra`;
  0.12.73 hellfire fireballs as orbs (no fire trail); 0.12.74 ride hold; 0.12.75 two-seat MeshConstraintData.

## 0.12.76 — mount seat
- The rider's seat lives in `Em1089_00_Param_Constraint.user.3` category 0 (skeleton constraints with
  `EnemyConstraintExtendData_Ride`), not MeshConstraintData. Seats moved to Head_00 (0, 0.95, -0.2) and Spine_01
  (0, 1.45, -0.4) (`fix_ride_constraint.py`, value-only patch). Ride motions remapped from flinches to Rise's
  Marionette set (bank 5).

## 0.12.77 / 0.12.78 — release clean-up (two code reviews)
- Settings: one table of final values, only `music_remix` and `log` saved; `DEV_PANEL = false`; panel has only the
  battle-theme and log toggles. Hooks scoped to Magnamalo (perfect guard, grab target, grab damage, clash flag);
  nil-checked hooks; log trimming and error throttling; stale-record handling; pause-aware game clock; StartPos
  offset read from the type; stale-grab and NPC-ember fixes.

## 0.12.79 – 0.12.81 — mount, grab damage, get-up, idle snap, traps
- Ride hold runs before the brain's on/off check; grab damage found by name with the float argument from the real
  signature; get-up played by the brain after the mount topple; deferred idle (`idle_defer`, 3 ticks) so back-to-back
  attacks don't snap through idle; retail-style mount (host's ride picks pass, seat-based thrash, head ram after 6 s,
  dash cap 2 s, Marionette flinches); gas-break topple waits for traps / paralysis / heavy reactions.

## 0.12.82 — Iceshard Cliffs quest
- Quest 10190 "Barbarous Beast: Cliffs": copy of 10189 on st104, `AreaNo` 255 + `SetAreaNo` 16, the arena sub-boss
  layout (no other large monsters), 22:00 start, Inclemency (`ABNORMAL`), hunt. Runtime locale mode
  (`MS.in_locale`): calm hold all out-of-combat time plus traversal/ecology actions, 50 m chase leash.

## 0.12.83 — Rise's "Quest Complete" for both Magnamalo quests
- **How Wilds picks clear music:** the result switch 681592840 -> clear branches -> switches 84210930 (9 states) and
  746284189 (2 states) on state group 2478370159; each state is a 2-segment playlist (intro once, loop forever).
  The state comes from the quest's `_ClearBGM` (app.QuestDef.CLEAR_BGM_TYPE) through
  `SoundMusicQuestActionListData._QuestClearTypeStateList` (entries `_QuestClearType` -> `_State` {group, state}),
  reached as `app.MissionMusicManager.<Quest>k__BackingField.<QuestActionData>k__BackingField`
  (headers from `sdk_ida.zip`; the event is `Play_BGM_Result`).
- **Bank** (`scripts/build_clear_bank.py`): the track's loop is exactly 79.450 s (3,503,745 samples at 44.1 kHz,
  repetition from 0.15 s on). Intro 0–2.0 s, loop 2.0–81.45 s with a 20 ms crossfade into 2.0 s. PCM (no Vorbis
  encoder), +14 MB. Playlist cloned from vanilla clear playlist 105750905 (keeps the result music's routing);
  tracks/segments from Magnamalo's embedded templates. New state 1271938716 in both clear switches -> playlist
  1802323028. Verified: every other object byte-identical, all media intact.
- **Runtime:** both quests keep `_ClearBGM` 0. While a Magnamalo record exists, the type-0 entry's state is set to
  group 2478370159 / state 1271938716 and put back when he's gone or on a script reset. Logged once: the whole
  clear-type table ("quest clear theme: clear types ..."), then "set for this quest" / "put back". The plugin route
  (a new clear type through User Data Extension) was skipped: its target path casing and the game's lookup
  (by value vs by position) can't be checked without the original file.
- Unknown until tested: whether the game reads the entry at clear time (expected) or once at quest start, before
  he spawns. If it's at quest start, only a second Magnamalo quest in a row would play it, and the log will show it.

## 0.12.84 — title / hub music fix
- User: with 0.12.83 the title screen and hub music didn't play. Cause: 0.12.83's one Quest Complete playlist was a
  child of both clear switches (84210930 and 746284189). A Wwise node has exactly one parent, and nothing in the
  vanilla bank is shared like that; the second link most likely made the whole resident bank (title, hub, battle and
  result music) fail to load. `build_clear_bank.py` now builds one playlist + 2 segments + 2 tracks per switch
  (templates 105750905 and 321173316, so each playlist's parent field is its own switch), sharing the two media.
  New bank-wide check: no node may be in two containers unless it already was in the input bank (passes; it would
  have failed 0.12.83's bank). New playlists 502933002 / 2000980270; state 1271938716 unchanged (the runtime is
  the same). Size unchanged (52.7 MB).
- If music is still missing: the next suspect is the bank's size (38 MB worked; 52.7 MB is new), which would mean
  storing the clear track compressed or at a lower sample rate.

## 0.12.85 — locale quest: he lets a hunter who left his area go
- Report (0.12.84 log): after a cart, he tracked the hunter from camp on their way back, then leapt off the cliff. The
  0.12.82 leash only stopped his NaviDash chase. The game kept him in combat, and the brain kept choosing his ranged
  approaches (SeriousWalk_Onibi at 60–85 m, PredationJumpAttack's 29.8 m leap and others) toward a hunter well outside
  area 16.
- Now, in a locale quest, a hunter more than `locale_leash` (50 m) from his spawn point has left his area. The cause
  doesn't matter: cart, running off, or still on the way back from camp. He drops the fight:
  - The brain turns off and its program ends.
  - The out-of-combat hold keeps him idling and looking around where he stands.
  - Every host request other than idling, looking/searching, turning, roars, tired or reactions is held. The host AI
    still thinks it's in combat, so this stops its own attacks and leaps too. Log: "hunter out of his area; held the
    host's …" (first 5).
- He picks the fight up again when the hunter is back within 42 m (leash − 8 m). After more than 20 s away, he reopens
  with the discovery roar.
- Log lines: "hunter N m from his spawn point (leash 50 m): left his area; he drops the fight" and "hunter back in his
  area (N m from his spawn point)".
- Arena quest unchanged.
- Tools: `sim_moveset.py` recreated (lupa runner). `sim_moveset.lua` now reads the runtime's real settings table, has
  Vector3f/Quaternion stubs and no-op setters, plus a `locale` mode: `python3 scripts/sim_moveset.py 3600 1 10 locale`
  (hunter 10 m → 80 m → 12 m, host cBite/cWalk sent through the request guard).

## 0.12.86 — performance pass (no visual change) + profiler + coat-light test option
- User: frame drops in the Magnamalo fight on a mid-range PC. The analysis is in the conversation. Its main GPU
  suspects are the five scaled hellfire coats (each with Nu Udra's point light) and the scaled gas clouds; the user
  keeps coat and cloud sizes as they are.
- Script work cut:
  - Hitbox diagnostics (hitdebug's per-frame attack-window tracing) no longer run when the bug-report log is on; only
    `hit_diag` (dev) or drawn boxes turn them on. Hit-ID handling is unchanged (gameplay).
  - Log appended instead of rewritten every 5 s. A full write happens on the session's first write, after untracked
    trims, or past 15,000 lines. The append path is found by reading back the fs.write file through the io.open
    candidates; with no match it falls back to full writes.
  - Hurtbox / press upkeep: the switcher takes per-frame activation requests, and the 0.12.84 log had every set off
    on every frame, so the is-registered check is skipped (kept on the first pass and every 600 updates for the log).
    The GameObject check runs every 30 updates.
  - Mesh parts: read back every frame for the first 300 updates. If the game never changed one, they're set only on
    change and read back once a second, otherwise every frame (logged either way). Harness: 17 calls in 1,200
    updates instead of 19,200.
  - Enemy-update hook (every monster, every frame): address from the raw argument; the object is made only for new
    enemies, the 30-frame re-check, or binding. Magnamalo's own tick no longer wraps an object per frame.
  - Homing-track hook: per-controller answer cached (cleared every 5 s).
  - Action-request guard: receiver address from the raw argument (no object per hunter or monster action change).
  - Shell-effect hook: returns at once when none of his effects are up.
  - Joint lookups by name (a new game string each) cached per Magnamalo in shells.lua (coats, orbs, tail tip). A
    missing joint is retried after 2 s.
  - Body glow material writes every other frame.
- Profiler (`magnamalo_port/prof.lua`):
  - While logging is on, guarded sections and the busy hooks add their time.
  - Every 600 frames the log gets two lines: "perf: N frames, avg ms (fps), worst, frames over 25 ms; mod ms/frame;
    coats (lit) and other effects up; lights setting" and "perf: ms/frame by part: …". Sections inside the
    enemy-update hook (tick and its parts) are nested in the hook's own total.
- Test option, release panel: "Hellfire coat lights (test)" — All coats / Face coat only / Off (`coat_lights`, saved
  while it's a test option). It applies within a second (coats refresh once a second). To be removed once the user
  picks one.
- Checks: texluac; no new globals beyond the standard library; moveset sims (default and locale) unchanged; harness
  /tmp/rt/harness.lua (log append, mesh parts, hurtbox upkeep) and /tmp/rt/perf.lua (summary lines).

## 0.12.87 — clash spacing, Plenty season, coat lights settled
- 0.12.86 test results (user):
  - Coat lights off didn't look good, so all coats keep their light. The test option is gone (coat_lights stays 1,
    no longer saved).
  - Turning logging off gave a noticeable gain.
  - The mount works.
  - Profiler: in the fight the mod took 0.3–0.55 ms/frame with logging on, against 22–29 ms frames (35–46 fps on
    Iceshard). Iceshard itself ran 44–57 fps before he spawned. The 0.12.86 mesh-parts check found the game changes
    the parts every frame ("298 times in 300 updates"), so they stay set every frame.
  - No further performance changes for now: the user is testing alongside other mods.
- Power clash spacing (user: he was sometimes too far or too close, varying with where the hunter guarded from).
  - Cause: at the block he lined up sideways only; forward was a fixed −0.32 m shift. In vanilla the game moves the
    hunter to a fixed spot (adjustExpectPosition), a step the mod skips as its crash guard.
  - At the block, the forward line-up now uses the hunter's distance and the mouth's reach in the clash pose
    (`clash_mouth_fwd`, measured at each clash's check), so the bite lands `clash_gap` m short of them. Until one has
    been measured (first clash of a session) the old fixed shift is used.
  - At the check after the strike he also corrects the forward residual (`auto_f`, ±3 m, ignored under 0.1 m) the
    same way as sideways.
  - Log: "lined up at the block, … forward (hunter X m ahead, mouth reach Y m)" and "clash align: … X m ahead
    (want G) …; sliding him A m sideways, B m forward".
  - Test option on the release panel: "Power clash distance (test, m)", 0.5–3.5, default 1.6 (the 0.12.86 log's clash
    measured 1.66 m before correction). Saved while it's a test option; to be removed once the user picks one.
- Iceshard Cliffs quest 10190: season Plenty, still a 22:00 start. `_EnvType` FERTILITY 1272023808 (il2cpp dump
  app.EnvironmentType.ENVIRONMENT_Fixed: RUIN 1961958400, ABNORMAL 3183188224 = −1111779072, FERTILITY 1272023808).
- Wound you couldn't focus strike (head): not in the log (logging was off then). Reactions pass the request guard.
  Lead: a clad face switches the head to its hellfire hitzone (`hf_meat`). Next time it happens with logging on,
  check whether the face was coated.

## 0.12.88 — fireball launch sound, no contact blastblight, heavy guard on dive explosions, Oilwell Basin quest
- Fireball launch sound (user: SeriousWalk's thrown fireballs had a sound, others didn't).
  - Thrown fireballs come from five motions: PredationShortTriangleJump L/R 2,37/38, PredationTriangleJump(FromDash)
    2,51–54, SeriousWalk_Onibi 2,338–341, TailOnibiAttack 2,510/511.
  - Rise's shells carry no sound IDs (scanned em089 EmShell001/007/008/301 prefabs and user data against the em089
    WEL lists). The throw sound is on the motion: se 3178617629 on a tail joint (WEL joint 2691659872) in SeriousWalk
    and TailOnibiAttack. The wall-jump throws only have their jump se (1670751290) and voice.
  - `launch_sound` (runtime): a thrown fireball whose motion has no 3178617629 cue at all plays it at launch, once per
    volley (8 frames). Harness scripts/tests/launch.lua: one cue on 2,37 and 2,51, none on SeriousWalk or TailOnibi.
- Contact blastblight from clad parts (user).
  - Every shell is Em1089_00_Shell.pfb (AppShell, HitController, ShellHitController, RequestSetCollider with
    Em1089_00_Shell_Attack.rcol), and the coat MainParam has a cShellminiParamColHit block, so the coat shells
    sitting on him could hit.
  - Coat shells now get ShellHitController / HitController / RequestSetCollider `set_Enabled(false)` when made
    (`coat_no_hit`, logged "coat shell hits disarmed: …").
  - A second layer: their GameObjects are listed in `SH.coat_go`, and hitdebug's checkHitSuccess turns down any hit
    whose AttackOwner is one of them ("a coat shell's hit … turned down"). Entries are cleared when a coat ends or is
    found gone.
- Heavy guard knockback on the hellfire dive's explosions (user).
  - The dive (Burst_Phase3 / TurnFallAttackDblJump_*_Burst, motions 2,542–2,544) makes AirKickExplosion at 2,542 and
    OnibiExplosionB on landing (turned into the large gas blast by `dive_gas`, using the gas mines' hit shells), plus
    the dive-hit ember.
  - Shells queued for these are tagged (`heavy_mark` around fire / blast_at "dive hit ember"); their GameObjects are
    kept 6 s in `SH.heavy_go`.
  - cHunterStockDamage.calcGuardReaction (returns app.HunterDef.GUARD_REACTION: S 1, M 2, L 3, guard point 8/9/10,
    WP06 power guard 11/12/13) is raised to L for a hit whose AttackOwner / ActualAttackOwner is a tagged shell
    (`dive_heavy_guard`, logged "dive explosion guarded, reaction X -> Y"). Gas mines elsewhere keep their own
    knockback. Not verified in game whether AttackOwner is the shell's GameObject; the log line will show it.
- Oilwell Basin quest 10191 "Barbarous Beast: Basin": 10190 with the area and time of the 10-star pack's Gravios hunt
  "Mountain's Wrath" (65900).
  - The 6 stage refs st104 → st103 (−1251081216): boss and small-monster FieldID, _DataList stage, endemic-life
    FieldID, EmSet stage, environment stage.
  - _SetAreaNo 16 → 15, 14:00 start, season Inclemency (ABNORMAL −1111779072). The description says Oilwell Basin;
    message IDs and GUIDs are 10191xxxx.
  - The 64800 → 65900 diff (Gore Magala Iceshard → Gravios Oilwell) showed these are the only map-specific fields. No
    script changes: the locale logic works on any non-arena stage.
- Checks: texluac; no new globals beyond the standard library; moveset sims (default, locale) unchanged; launch-cue
  harness.

## 0.12.89 — clash: hunter squared up to his mouth
- User (0.12.87 clip, Video_Project_194): the clash's height is fine and consistent now, but a guard against a hit
  from the side left the hunter side-on to his mouth for the whole clash. Vanilla squares the hunter up in
  acGuardBlock.adjustExpectPosition, which the mod skips for Magnamalo (crash guard). The user suggested turning the
  hunter, only in Magnamalo's clashes.
- `GR.hunter_face(yaw, k)` (grab.lua): turns the master hunter's transform to a world yaw (yaw-only quaternion,
  Quaternion.new(w, x, y, z)), eased by k, the short way round. Harness scripts/tests/face.lua.
- `clash_face` (runtime, `clash_face` cfg, on): from the first tick of his cDamageBlock, the hunter faces straight back
  along his facing (they stand on his mouth line after the line-up). Eased (0.35/tick) for 0.3 s, then held every tick
  until the clash ends. Only inside Magnamalo's clash_tick, so other monsters' clashes are untouched.
- Log: "clash face: hunter turned N deg to face his mouth", and once "… N deg off again … (game turned them back)" if
  the game keeps rotating them between ticks (the hold still corrects each tick).

## 0.12.90 — cached method and field definitions (REFramework best practices)
- User sent REFramework's best-practices notes (reframework-book api/general/best-practices).
  - Hooks themselves are cheap if engine calls are cached and the right things are hooked.
  - object:call and get/set_field look the method or field up by name (hashmap) on every call; cache the
    definitions once and use method:call / field:get_data.
  - Don't hook tiny get_/set_ methods (they can be merged with unrelated ones).
  - Keep everything local.
  - Already true: no hooks on get_/set_ methods (checked); no new globals in any build; busy hooks fast-pathed
    since 0.12.86.
- `magnamalo_port/fast.lua`:
  - `F.bind(obj)`: a handle with call/get/set through method/field definitions looked up once per type, on the
    object's own type, so overrides are found first. An unresolved name falls back to the by-name call; an object
    that can't report its type gets a plain by-name handle.
  - `F.of(s, key)`: s[key]'s handle, rebound if s[key] is replaced (rawequal).
  - `F.xf(s)`: his transform, fetched once.
  - `F.layer(s)`: layer 0, refetched once a second; the runtime refetches it at once if a read fails.
- Hot paths moved onto them:
  - Runtime:
    - Current action through the character handle; its short name kept per action object (it named the type
      every frame).
    - Motion layer kept, with its 4 reads through the handle.
    - Scale: MeshScale kept (1 s), transform handle.
    - Mesh parts set/read (16 a frame: the game resets them every frame).
    - Hurtbox/press requests (16 a frame) through the switcher handle.
  - Moveset:
    - Delta time, context holder (IsMaster / IsHealthZero), AI state manager (IsCombatPl), anger flag and health
      kept and cached.
    - Target module kept (1 s) and cached.
    - Transform in sense; layer0 uses the runtime's kept layer.
    - The donor hold's loop timers found once per action object (it walked every action component and named its
      type every tick).
  - All 31 `s.go:call("get_Transform")` sites (runtime, moveset, shells) use the kept transform (`XF(s)`).
  - Shells: kept joints are cached handles.
  - Hellfire: health and the body glow's material writes through handles.
  - Grab: master hunter and their GameObject / transform / controller looked up once per frame.
- Simulator: mock type definitions now have get_method/get_field that forward to the by-name call, so sims run
  fast.lua's cached path. Moveset calls per tick: ~40 → 25, most now through cached definitions. Results unchanged
  (22/41, 23/40, locale holds 40/40).
- Tests: scripts/tests/fast.lua (one lookup per type, fallback, rebind, layer refetch), harness.lua (with an F stub),
  launch.lua, face.lua.

## 0.12.91 — Ruins of Wyveria quest (10192)
- User: a last locale quest for now, "Barbarous Beast: Dragon Capital", in the Ruins of Wyveria, with the area, season
  and time of the 10-star pack's Seregios hunt "Deadly Detour" (63800); otherwise as the other locale quests.
- 10192 = 10191 with:
  - The 6 stage refs → 327401792: boss and small-monster FieldID, _DataList stage, endemic-life FieldID, EmSet stage,
    environment stage.
  - 18:00 start. Area 15 and Inclemency (ABNORMAL) are the same as 63800 and 10191.
  - Description says Ruins of Wyveria; message IDs and GUIDs are 10192xxxx.
  - The 65900 → 63800 diff showed no other map fields (text, monster, size, HR points and clear BGM aside).
- 327401792 is ST105 in app.FieldDef.STAGE_Fixed (Ruins of Wyveria; ST405 is 13836). The pack labels it "st405";
  ours is labelled st105 (the game reads the value).
- No script changes: locale = any stage other than ST401.

## 0.12.92 — Ascendance Backport cross-check; shared-Lua diagnostics in the profiler
- User: much bigger frame drops vs Magnamalo with the Ascendance Backport core installed (github JulienTD23 fork of
  LumineBot/Ascendance-Backport, core package only).
- Analysis of the fork (shallow clone f9a2119f):
  - Core = ascendance.lua plus its require closure without quest / eyrie / fashion: 182 modules, ~340k lines, ~440
    sdk.hook lines. Their hooks are on hunter, weapon, GUI, facility and Seikret types.
  - Ones that can also fire for Magnamalo are event-based and leave early with an address lookup: app.mcShellColHit
    receive / app.mcShellCallChildShell create (wp11), cEmModuleScar.cScarParts changeState (boost), weapon-hit post
    (boost gauge), HunterCharacter hit / damage_pre (wp03 / wp04).
  - No hooks on enemy update methods in the core (the shared_pre enemy hooks are in the Araketa quest add-on). fx and
    sound don't hook; sound.update only reloads banks on a weapon change.
  - Overlaps with ours (ace.cActionController.changeActionRequest is hooked only by us; HunterCharacter hit-info
    methods are hooked by both) are additive, not conflicting.
  - Their per-frame work: UpdateBehavior and LateUpdateBehavior callbacks with ~25 guarded sections (input, command
    masks, Boost, HUD and gauges, sounds, weapon late updates, bracer, effects, Seikret).
  - `core.api` returns the signature string, not a method, so their calls are `obj:call(API.x)`: by-name lookups
    on every call, the pattern the REFramework best-practices page advises against.
  - Conclusion: no conflict found. The two mods' costs add up in one shared Lua state; a busy fight feeds both.
- Profiler (prof.lua): while logging is on, callbacks wrapped by PF.wrap also add up the memory they allocate (a
  floor: readings where a collector step ran are skipped), and a __gc sentinel counts collector cycles. A third
  summary line every 10 s: "perf: Lua heap N MB (all scripts), C collector cycles; mod allocated K KB/frame". Sim:
  the moveset allocates ~1.5–1.8 KB/tick. scripts/tests/prof_gc.lua.
- For the user's A/B: Ascendance's REFramework panel "Enabled" makes its per-frame update return early (core.cfg.enabled).

## 0.12.93 — locale quests: he starts in the quest's area
- User: the Ruins of Wyveria quest (10192, _SetAreaNo 15) spawned him in area 6 by the Remnant Grove camp.
  - The 10-star pack's area-15 quests there (Seregios 63800, Arkveld 61600) differ from 10192 only in the monster:
    same _SetAreaNo / _AreaNo 255 / _InitPos / arena _RouteID.
  - So the game places the monster from its own spawn data, and to the game he is the host Doshaguma (no spot in Ruins
    area 15). EmParamAreaMove / EnemyStageResident are the per-monster area data in the dump.
- moveset `area_fix`: in a locale quest, before the first fight (from tick 20, every 15 ticks):
  - Reads his area: em `Area` (app.cEmModuleArea) get_CurrentAreaNo.
  - Compares it with QUEST_AREA by stage: ST103 → 15, ST104 → 16, ST105 → 15. `ms.stage` is kept by in_locale.
  - If they differ and the hunter is 40 m or more away, warps him (character warp, as set_body_pos "warp") to
    app.EnemyManager → get_FieldInfoManager → getAreaMovePos(System.Int32), the game's monster move point for that
    area. ms.home moves with him.
  - Then checks the area once more.
- Log: "spawned in area N, the quest asks for M: warped to its move point (x, y, z)" / "in area M, the quest's area
  (after the warp)" / waiting / no point / can't read.
- The out-of-combat locale hold keeps the host from walking him back.
- Sim: MODE "ruins" (`python3 scripts/sim_moveset.py 1800 1 80 ruins`): one warp, area 15. Other sims unchanged.

## 0.12.94 — Oilwell Basin plays Rise's Lava Caverns battle theme
- User: only for the Oilwell Basin quest (10191), the battle theme is Rise's Lava Caverns theme, "Cold Blues and
  Flaming Reds" (玉水と灼熱が彩る、蒼紅の巌窟), stored compressed from Rise's own files.
- **Getting Rise's files:** `out/rise_extract_bgm.py` (Rise's pak entry tables are encrypted, header feature 8; the
  RSA key + XOR table cipher and the per-resource cipher are ported from Ekey's REE.PAK.Tool) pulls the music banks,
  and `out/rise_pull_wem.py` pulls single tracks from the big streaming .pck files on the user's PC. Kept in
  `ref/rise/bgm/` (bgm_qt_ev_str.bnk + the four .wem) and `ref/rise/Rise_Sound_nonstreaming.zip`.
- **Finding the track:** bgm_qt's battle switch 68883220 is keyed `map01`–`map05`, `map31`, `map32` (FNV names);
  the battle branch for map05 (Lava Caverns) has two variants. Playlist 422893167 -> wem 395926582 (136.8 s; intro
  0–25.6 s once, loop 25.6–115.2 s, 89.6 s). Its 10-s windows match the user's OST mp3 at 0.70–0.80 throughout (OST
  0.5 s later; second pass at +89.6 s); the other variant (532961572) doesn't match. Monster themes are keyed `em_089`
  etc.: Magnamalo's battle playlist 376302768 -> wem 982684053, byte-identical to our bank's 3548034999, so the
  mod already plays Rise's original compressed Magnamalo theme (nothing to shrink there).
- **Bank:** `build_music_bank.py` now takes `--playlist/--wem/--tag` (defaults reproduce the em_089 build) and a .wem
  in place of the .pck. `--playlist 422893167 --wem 395926582 --tag lava/` adds state 593074138 -> playlist
  3981359235 (2 segments, 2 tracks, media 229424378: Rise's Wwise Vorbis stored as-is, 5.7 MB) under Wilds' battle
  switch 224923306, cloning Zinogre's branch like the em_089 state. `wwtree.locate` tried up to 7 switch arguments;
  that switch has 16 (it now tries up to 32 and returns `tree_end`, which the builders read). Verified: every other
  object and media byte-identical; all 1154 old switch paths kept; the 32 new paths mirror Zinogre's with only the
  playlist swapped; the playlist's item tree equals Rise's (intro x1, loop forever); intro segment holds the 0–25.6 s
  slice. Bank 52.7 -> 58.3 MB.
- **Runtime:** a third battle-theme state, MUSIC_LAVA. `music_want()` returns it while `MasterFieldManager
  .get_CurrentStage()` (read at most once a second) is ST103, whatever the remix toggle says; anywhere else the
  toggle decides as before. The define is rewritten back when the stage changes. Log: "battle theme: state A -> B
  (Lava Caverns theme)".
- To check in game: Oilwell quest -> Lava Caverns theme with its intro, looping at 1:55 back to 0:25.6; arena and the
  other two locale quests -> Rise theme / Dance Remix per the toggle; title/hub music still plays (bank size).

## 0.12.95 — heat-seeking divebombs
- User: both divebombs (the hellfire dive TurnFallAttackDblJump_*_Burst and the Fury ultimate's Burst_Phase3 dive)
  should be heat-seeking: track the hunter so precisely that sprinting or rolling aside for position doesn't avoid
  them. I-frames, guards and counters work as before (only his position and facing change, no hit rules).
- Before: the dive 2,542 homed to 12 m short of the hunter (`dive_space`, Rise's spacing window), the fall 2,543
  didn't track at all, and the landing slide 2,544 ran 15 m along his facing at landing. A late sidestep beat it.
- Now (`moveset.lua` `seek_tick`, `cfg.dive_seek`): armed on the dive's first tick when the hunter is within
  `dive_seek_range` (45 m) horizontally and 40 m vertically. From then until the landing explosion (OnibiExplosionB at
  Spine_00, landing frame 3), every tick moves him so that Spine_00 closes `dive_seek_gain` (0.3) of its gap to the
  hunter per 60 Hz tick, at up to `dive_seek_speed` (70 m/s), and turns him to face them at up to `dive_seek_turn`
  (540 deg/s). Rise's dive spacing window and turn window stand down on these three clips meanwhile. The jump's
  8 m swoop back is kept, so the dive still comes in at an angle. After the explosion, the slide starts from where he
  landed and bends toward the hunter (540 deg/s) through landing frame 20, while the hunter is ahead and over 3 m away.
  Out of range, the dive is the 0.12.94 one.
- Test `scripts/tests/dive.lua` (runs the real body_fwd..seek_tick block on a mocked 15 m dive from 28 m out):
  explosion 0.04 m from a standing hunter; 0.24–0.25 m when sprinting sideways / toward / away at 6.5 m/s; 0.04 m
  after a roll 0.5 s before impact; 0.13 m when rolling at impact; 0.04 m from behind him (turns 154 deg); 60 m away
  and `dive_seek = false` leave the old dive. Sim baselines unchanged.
- Log: "dive seek in <attack>: hunter N m away … -> seeking / out of range", then "landing explosion N m from the
  hunter (script steered N m, turned N deg)", and the dive slide line ends with "(seeking slide, turned N deg)".
- Also carries 0.12.94 (Lava Caverns theme on Oilwell Basin).

## 0.12.96 — title / hub music fix (again): malformed Lava Caverns playlist
- User: with 0.12.95 the menu, camp and other music were silent again, as in 0.12.83.
- Cause: `build_music_bank.py` dropped Rise's RTPC block by cutting the playlist body at a
  fixed offset 41. That offset was never right: the RTPC count sits at 36 in em_089's playlist (it has a volume
  property) and at 31 in the Lava playlist (none). The Lava playlist kept half of its RTPC entry (count 1, id, type,
  accum, one byte of the curve id) before the children list. Wwise rejects the whole resident bank over one malformed
  object, and that bank holds the title, hub, battle and result music.
- Fix: `rtpc_offset()` walks the node's base params (FX, metadata, attachment, bus, parent, props, ranged props,
  positioning, aux, reflections, advanced settings, state props/groups) to the RTPC count, and the build asserts the
  walk lands on the children list. Unsupported fields (positioning bits, state groups) stop the build instead of
  being guessed.
- Checks: the walk gives 36 for em_089 (what the original conversion did) and 31 for Lava; it reads all 488 handled
  music containers in Rise's bgm_qt bank and all 1,649 handled segments/playlists in the 0.12.93 Wilds bank correctly
  (7 and 116 are refused as unhandled, none misread). In the shipped 0.12.95 bank the one bad container was the Lava
  playlist; in the rebuilt bank there are none. Rebuilt from the 0.12.93 bank: old objects and media byte-identical,
  1154 old switch paths kept, each new node in exactly one container, playlist = Rise's minus its 76-byte RTPC block.
- Same bank size (58.3 MB), so size wasn't the problem. Runtime unchanged apart from the version.

## 0.12.97 — locale quests: he no longer quits a fight in a big area
- User (Basin quest, 0.12.96): mid-fight he stopped attacking and only idled / looked around, however much he was
  hit. Log: "moveset: hunter out of his area; held the host's cTongueAttack", i.e. the 0.12.85 leash was on.
- Cause: the leash called the hunter gone when they were more than `locale_leash` (50 m) from his spawn point (or
  the 0.12.93 warp point), and only let go under 42 m of it. Wounded Hollow's arena never drifts that far; Oilwell's
  area 15 (and likely Wyveria's 15 and Iceshard's 16) does, so a fight that moved across the area turned him off
  while the hunter was next to him, and hitting him didn't help.
- Now: the hunter has left only when the game puts them in a different area AND they're more than 50 m from him.
  Areas: his `cEmModuleArea.get_CurrentAreaNo()` and `app.EnemyManager.getAreaNoNearPoint(hunter position, stage)`
  (found in the il2cpp dump), re-read every 30 ticks. He's back as soon as the hunter is in his area again or within
  42 m of him (so attacking him always brings him back). If either area can't be read, distance from him alone
  decides, at `locale_leash_far` (80 m). The no-chase rule uses the same area test: he chases a hunter anywhere in
  his area, not into another. Logs: "areas readable (his A, hunter's B)" once; "hunter N m from him, in area B (his
  A): left his area; he drops the fight"; "hunter back (...)"; "hunter in area B, his A (...): no chase".
- Sim `locale` mode: the mock answers area lookups; a new "drift" phase puts his spawn point 70 m off while the hunter
  fights him 10 m away. Leash on: 0.12.96 20/40 samples in drift (the bug), now 0/40; carted hunter (85 m, area 14)
  39/40, back 1/20 (first sample after returning). `locale_noarea` (areas unreadable) gives the same. Other baselines
  unchanged. (Ruins mode's warp count, 36, counts the mock's fallback for every ordinary move, the same since 0.12.93;
  the area fix itself warps once.)

## 0.12.98 — Wyveria quest: he spawns in area 15
- User: the Wyveria spawn bug persists (Lava Caverns theme confirmed working). Log: "spawned at (0, -0, 0)",
  "spawned in area 255, the quest asks for 15: warped to its move point (-1, -1, -1)", "still in area 255 after the
  warp to area 15; left there".
- Our quest settings match the pack's own Wyveria quests (Arkveld 61600 and Seregios 63800 also use AreaNo 255 /
  SetAreaNo 15 / the arena InitPos and route), but for him the game resolves no position and leaves him at the
  world origin in no area (255).
- Bug in 0.12.93's area_fix: `cEnemyFieldInfoManager.getAreaMovePos(Int32)` takes an area ID (app.FieldDef.AREA_ID,
  numbered across all maps: st103_15 = 54, st104_16 = 75, st105_15 = 95), not the area number; given 15 it returned
  (-1, -1, -1), and the validity check (not the origin) let that through.
- Now: the ID comes from the enum literal "st10<stage+1>_<area>" (read from the type, so a renumbering in an update
  follows), and (-1, -1, -1) and the origin count as "no point". After the warp, his area gets 12 checks (3 s) to
  update before the fix gives up (it used to give up on the next check). Log: "warped to its move point st105_15
  (ID 95) (x, y, z)". Also, the 0.12.97 area leash treats area 255 (no area) as unknown, so the distance-only
  fallback applies there.
- Sim `ruins` mode now behaves like the log: spawn in area 255, move point by ID only (-1s for anything else), area
  updates 1 s after the warp. 0.12.97 code: asks for "15", warps to (-1, -1, -1), stays in 255 (the user's log);
  0.12.98: asks for ID 95, one warp to the area-15 point, in area 15. Other baselines unchanged.

## 0.12.99 — Wyveria spawn, take 3: the field-info manager's own area IDs
- User log (0.12.98): "in area 255, not 15, and the game gave no point for it (st105_15 (ID 95): no point (-1, -1,
  -1))". The FieldDef.AREA_ID enum value isn't what `cEnemyFieldInfoManager` uses either.
- The manager has AREAID_SHIFT_NUM_FIELD = 8 and AREAID_SHIFT_NUM_AREA = 0 (il2cpp dump): its area ID is
  (field << 8) | area with field = FieldDef.STAGE (cAreaMovePoint.FieldID is a STAGE), so Ruins area 15 = 1039.
  `area_pos` now tries getAreaMovePos(field, area), getAreaMovePos(1039), getAreaMovePos(getAreaID(field, area)),
  and accepts a point only if it isn't (-1, -1, -1) / the origin and getAreaNoNearPoint puts it in the wanted area.
  If none works it logs every attempt and the areas registered for the field in `_AreaMovePointDict`.
- Fallback data: in locale quests the log now records "hunter entered area N at (x, y, z)" (area check every 30
  ticks, now also outside combat), so a spawn point can be hardcoded if the game has none for area 15.
- Sim: `ruins` (two-argument call works), `ruins_packed` (only the packed ID works), `ruins_none` (no point: the
  diagnostic line) - one warp to area 15 in the first two, none in the third. Other baselines unchanged.

## 0.12.100 — roars: heavy guard knockback
- User: the Wyveria fix works (0.12.99: getAreaMovePos(4, 15) -> (31, -281, 51), in area 15; fight normal). Next:
  guarding his roars should be a heavy guard reaction; no guard break, no bypassing Guard Up.
- `grab.lua` calcGuardReaction post-hook (the 0.12.88 dive-explosion mapping) now also applies when the attack's
  owner is Magnamalo and his current motion is one of the roar motions in shells_data `M.roar` (4,52/4,53
  DetectionThreat, 4,61/4,62 Angry_Normal, 4,71/4,72 Fury roar): S/M -> L (1/2 -> 3), guard point 8/9 -> 10,
  power guard 11/12 -> 13. Technical/perfect guards, the clash and unguarded hits are left alone; the roar's guard
  type is unchanged, so Guard Up rules and guard break behave as before. `cfg.roar_heavy` (default on). The owner is
  only looked up when one of his roar motions is playing. Log: "guard check: roar (4,53) guarded, reaction 11 -> 13".

## 0.12.101 — arena cart: no circling; backflip slam no longer hangs in the air
- User (full hunt, Wounded Hollow, clip + log): the roar change works ("guard check: roar (4,71) guarded, reaction
  1 -> 3"). Two fixes:
- **Cart in the arena:** after the cart he ran in circles (log: NaviDash at 128, 142, 149, 99, 56 m). The 0.12.85 /
  0.12.97 leave-and-return rule was locale-only; the arena's camp is off its navigation, so the chase could never
  arrive. Now it applies in the arena too: gone when the game's areas differ and the hunter is past `arena_leash`
  (70 m), or, areas unreadable, past `arena_leash_far` (100 m; Wounded Hollow's camp is 130-150 m off); back as soon
  as the hunter is in his area or within 42 m. The no-chase rule uses the same thresholds. While gone, the host's own
  attacks and moves are held (only idling, looking around, turning, roars and reactions) - `calm_hold` now checks the
  leash before the calm-start rule, which returned early in the arena once he had fought.
  Sim `arena_cart` (hunter 140 m off at camp, areas unreadable): leash on 39/40 samples, host attacks held 40/40,
  back 1/20; 0.12.100 code: 0/40 (the bug). Locale modes unchanged.
- **Backflip hung in the air:** "BackflipTailAttack fall blocked 0.85 m up; falling through the controller", then
  ~2 s before the landing clip. He had come down on the hunter, whose collision pushed him back up every other tick,
  so the 0.12.48 guard (18 motionless ticks in a row) never fired and the fall ran to its 150-frame cap. The Ground
  check now also lands him where he is when he has come down less than 0.1 m over the last 10 ticks, or after 30
  ticks of falling through the controller. Log: "fall stalled N m up (...); landing where he is". (Also covers
  landing on ground higher than where the attack started, which the start-height reference can't see.)

## 0.12.102 — straight-line chase run
- User clip/log: on NaviDash (Move 11) he set off the way he was facing (hunter at 89–94° to his side in the log),
  ran along the arena wall and curved toward the hunter late, and got stuck on the wall for 1–2 s.
- The host cDash follows the game's navigation with a wide turning circle. While the chase run plays, `chase_steer`
  now turns him straight at the hunter (`cfg.chase_turn`, 360°/s), so he lines up in ~0.25 s and runs in a straight
  line. Log: `chase run: hunter at N deg, turning onto them`; the finish line reports the turn.
- `chase_stalled`: if the run moves < 0.75 m in 0.75 s (after the first second), it ends as "stalled" and the next
  move is picked, instead of running into a wall.
- cfg defaults (not on the panel): `chase_steer = true`, `chase_turn = 360`.
- Test `scripts/tests/chase.lua` (mock host dash with a 60°/s turn, 14 m/s): hunter 90° to the side at 30 m — 1.8 m
  off the straight line with the steer, 13.3 m without; 135° at 45 m — 3.2 m; wall ahead — ends "stalled" at 1.0 s.

## 0.12.103 — capture watch/assist, offset growl
- User: trapped him and used two tranq bombs, nothing happened (log: cDamageTrapParalyse ran out, he got up; HP not
  in the log). Quest data checked: hunt quest (`_TargetType` 1 = EM_BOSS_HUNTING), difficulty dying 15 % / capture
  2.0 — the 2.0 matches nearly every base-game entry in EmCommonDifficulty2, so it isn't the cause.
- New `capture_tick` (moveset.lua): reads his Dying module (cEmModuleDying: IsDying, IsEnableCapture,
  CaptureVitalRate, DyingVitalRate) and the tranq gauge (Conditions._Conditions[17], cEnemyBadConditionCapture).
  Logs `capture: ...` lines when anything changes, and every tranq hit (hook on
  cEnemyBadConditionCapture.addValue).
- `capture_assist`: in a shock or pitfall trap, with the tranq gauge gone off and him weak enough (limping, or HP at
  or under the dying rate), if the host hasn't started its capture 1 s later, it is asked for (cCaptureTrapParalyse /
  cCaptureTrapFall). Not weak enough → logged as such and nothing is forced.
- Offset growl (runtime `offset_growl_check`): the big offset (host cDamageParry / cDamageParryFallDown) is followed,
  once it and its get-up are over, by the ShortThreat growl — same as after a won power clash. Another reaction
  (trap, topple, death, capture, mount) cancels it.
- Target sensing: a target position without coordinates is skipped for the tick (log showed one "arithmetic on a nil
  value (field 'x')" error that switched the brain off).
- cfg defaults (not on the panel): `capture_watch`, `capture_assist`, `offset_growl` = true.
- Tests: `scripts/tests/capture.lua`, `scripts/tests/offset.lua`.

## 0.12.104 — fireball stagger, grab warning sound
- Fireball stagger (shells.lua, user clip: the wall jump's three fireballs — Rise frames 14/16/18 on 2,51-54 and
  2,37-38 — came out together and read as one blob): fireballs of one volley now leave at least `cfg.bomb_stagger`
  (0.12 s) apart, each from wherever the tail is at its launch; the volley keeps its one launch cue. Also spaces the
  tail onibi's A/B pair (2,510/511). SeriousWalk_Onibi (2,338-341) keeps Rise's timing. Test `tests/stagger.lua`:
  wall jump 0.467 / 0.600 / 0.717 s (was 0.467 / 0.533 / 0.600).
- Grab warning sound (user's Sekiro perilous-attack mp3): `scripts/add_sfx.py` trims it (0.6 s of leading silence
  and the silent tail; 3.63 s left), wraps it as a 48 kHz stereo PCM .wem, and adds media + Sound + Play action +
  Event to MagnamaloPort.sbnk (cloned from the 4,2 roar's sound: same bus, parent and attenuation; volume -11 dB —
  the mp3 is -6.8 LUFS against the roar's -20 LUFS at -9 dB) and a SoundTriggerInfo (trigger 2103995283, event
  1865169493) to Em1089_00_0_SoundTriggerInfoListData. Bank 3.42 → 4.12 MB.
  `python3 add_sfx.py perilous.mp3 BANK_IN BANK_OUT TRIG_IN TRIG_OUT --name magnamalo_perilous --volume -11`
- The runtime plays it when the brain starts any program whose motions carry a grab window (GR.CATCH): HeatEndBite,
  HeatEndBiteLong, RotationHeatEndBite_Phase1, TurnFallAttackHeatEnd(Long)_Phase2_L/R. On top of the attack's own
  sounds. Log: `sound: grab warning for <attack> -> <request>`. cfg `grab_sfx` (default on, not on the panel).

## 0.12.105 — no capture, all quests slay
- User: Magnamalo can't be captured (traps still work); every quest a slay quest.
- Quests: 10189 (Elegy of the Barbarous Beast, arena) was a hunt quest (`_QuestType` 0 HUNTING, `_TargetType` 1
  EM_BOSS_HUNTING); now `_QuestType` 1 KILL / `_TargetType` 2 EM_BOSS_KILL like 10190-10192 (Cliffs, Basin, Dragon
  Capital), which already were.
- Capture (moveset.lua, cfg `capture_block`, default on): the 0.12.103 capture assist is removed. His Dying module's
  IsEnableCapture is switched off whenever the game turns it on, and the action-request guard holds back the host's
  cCaptureTrapParalyse / cCaptureTrapFall. A tranquilised trap runs out like any other trap. The capture watch logs
  stay (`capture: switched capture off`, `capture: held back the host's cCapture...`). `tests/capture.lua` updated.
- Correction to 0.12.103: the failed capture was in the Basin quest (10191), already a slay quest, so the game
  refused it by design. The 0.12.103 note checked 10189's quest type, not the quest that was played.
