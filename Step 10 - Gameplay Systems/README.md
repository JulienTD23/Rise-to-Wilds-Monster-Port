# Step 10: Gameplay systems

[← Back to the guide](../README.md)

Once he moves and attacks, each signature mechanic is its own small project. The pattern is the same every time: find the Wilds system that comes closest, let it run, and patch the gap from Lua, scoped to the ported monster only so vanilla monsters are untouched.

| System | How it works in the port | Where |
| --- | --- | --- |
| Hellfire coats, Fury | OnibiExpand clads face, arms or tail for 180 s; clad parts switch to their `Custom1` hitzone, glow and wear a flame shell; hellfire attacks spend a coat | `hellfire.lua` |
| Gas-break topple | Breaking the back’s gas sets off a topple; it waits for a trap, paralysis or mount to finish first | `hellfire.lua`, `moveset.lua` |
| Bite grab | Rise’s catch windows (HeatEndBite 2,209/210, the long bite 2,211/212, the rolling bite 2,598/599); a caught hunter is held at the `Tongue_02` joint each tick (transform + controller warp), and the finisher blast goes off at Rise’s toss frame; grab damage ×1.65 for the master player only; a warning sound when a grab attack starts | `grab.lua`, runtime |
| Guard rules | Guard-Up-only bites count as clean hits without Guard Up; roars and the dive’s explosions guarded with heavy knockback (`calcGuardReaction` raised to L) | `grab.lua` |
| Power clash | Uses the host’s `cDamageBlock`. The runtime holds a bite pose, lines his mouth up with the hunter and turns the hunter to face it; the hunter’s expected-position step is skipped (it crashed). A won clash ends in a growl, an opening | runtime `clash_tick` |
| Big offset | The host’s `cDamageParry`; once it ends, the same growl | runtime `offset_growl_check` |
| Wound flinch | A focus strike plays Magnamalo’s short stagger, not the host’s long flinch | runtime |
| Mount | The ride gauge is condition 13 of `cEmModuleConditions._Conditions`; the runtime watches it, starts the mount if the host doesn’t, holds other actions while ridden and extends the topple | `moveset.lua` |
| Anger | The brain switches anger on from the gauge (the host’s own switch lives in the AI the brain replaces); anger lasts twice as long | `moveset.lua` |
| Traps, capture | Traps pass through as host reactions; capture is blocked (IsEnableCapture off, `cCaptureTrap*` requests held) | `moveset.lua` |
| Heat-seeking dive | The dive steers onto the hunter within 45 m | `moveset.lua` `seek_tick` |
| Area leash | A hunter in another area (or past 80–100 m) ends the fight until they return; after a cart he searches instead of chasing | `moveset.lua` |

Two habits that paid off:

- **Gate every global hook on the monster.** Several early hooks (perfect guard, grab damage) affected every monster or every hunter. Check the attacker or victim against the bound monster and the master player first.
- **Log the first few events of each mechanic** (`grab: bite caught the hunter at motion 2,209 frame 26`), then go quiet. One test session’s log is then enough to see whether each mechanic fired and why.

## Files

This step has no build scripts: each system above is code in the Lua runtime, in [Step 6 - Lua Runtime & Rise AI](../Step%206%20-%20Lua%20Runtime%20%26%20Rise%20AI/runtime/reframework/autorun/). The file names in the table are its modules.

---

[← Step 9 - Quests](../Step%209%20-%20Quests/README.md)
