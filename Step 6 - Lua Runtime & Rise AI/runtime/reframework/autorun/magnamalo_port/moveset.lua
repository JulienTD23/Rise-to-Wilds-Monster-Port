-- Magnamalo port: Rise Master Rank moveset on the Doshaguma host.
--
-- Two parts, both driven from moveset_data.lua (compiled from Magnamalo's Rise files by
-- scripts/build_moveset.py):
--   * BRAIN: an interpreter for Rise's ThinkData state machines (the act/combo/routine tables), started from the
--     Master Rank hub. It evaluates Rise's own conditions (range bands, anger, timers, weighted lots...) and
--     asks for one Attack/Move/Normal action at a time.
--   * PROGRAM PLAYER: plays that action's Rise motion-FSM program (its phases, left/right and stance variants,
--     angle blends) on the host. The host is held in a "donor" action (cWait by default) whose loop timer is
--     paused while Magnamalo is fighting; every motion change goes through the host's own motion supporter, so
--     the converted attack-collision tracks and sounds run natively.
-- While the brain is active it holds the host AI's own combat requests. Damage, death, traps and terrain
-- moves (climb, step jumps, detours) still pass; they interrupt the current program and the brain restarts.

local D = require("magnamalo_port.moveset_data")
local HF = require("magnamalo_port.hellfire")
local MS = {}

local ACTION_ID = sdk.find_type_definition("ace.ACTION_ID")
local SUPPORTER = sdk.find_type_definition("ace.cCharacterMotionSupporter")
local ACCESS = sdk.find_type_definition("app.TargetAccessKeyUtil")
local OBJECT_FOR_KEY = ACCESS and ACCESS:get_method("getGameObject(app.TARGET_ACCESS_KEY)")
local SET_MOTION = "setMotion(System.UInt32, System.Int32)"
local SET_MOTION_EX = "setMotionEx(System.UInt32, ace.MOTION_SET_DETAIL, System.Int32)"
local CHANGE = "changeMotion(System.UInt32, System.UInt32, System.Single, System.Single, via.motion.InterpolationMode, via.motion.InterpolationCurve)"
local IDLE = (0 << 12) | 3              -- Magnamalo combat idle (Rise 00003 loop)

-- Host actions that always pass the request guard.
local ALLOW = { cClimbWall = true, cStepJumpUp = true, cStepJumpDown = true, cGimmickDetour = true,
                cPipeHoleJumpDown = true, cSysIdle = true }
-- Rise Move actions that the host performs itself (navigation).
local HOST_MOVE = { [11] = "cDash" }     -- NaviDash
-- Host actions that are left to finish on their own when the brain takes over (the discovery roar).
local LET_FINISH = { cRoarDiscover = true }
-- Host reactions. Doshaguma keeps them in the same action category as its walks and attacks (category 0), so up to
-- 0.12.4 the request guard held every one of them while the brain was on: no flinch, wound or focus-strike
-- reaction, part-break flinch, trap, paralysis or mount in a fight. They are told apart by name.
-- host moves held before the first fight (calm start) and the on-the-spot look-arounds played instead
local CALM_BLOCK = { cWalk = true, cDash = true, cSideWalk = true, cToDashStop = true, cWalkDying = true, cDashDying = true }
local CALM_LOOK = { "cSearch", "cSmellSearchMax", "cSearch", "cSmellSearchMin" }
-- 0.12.82 (user: an Iceshard Cliffs quest, 10190, that plays like the arena: he idles in area 16 until the hunter
-- engages and stays in that area until he dies; no field behaviour): outside the arena stage the calm hold covers all
-- out-of-combat time (not only before the first fight) and also holds the host's traversal and ecology actions, and
-- the chase stops at a leash around his spawn point
local LOCALE_BLOCK = { cClimbWall = true, cStepJumpUp = true, cStepJumpDown = true, cGimmickDetour = true,
    cPipeHoleJumpDown = true, cSleep = true, cBathing = true, cDrink = true, cSunbathing = true, cSunbathingLick = true,
    cMeatEat = true, cMarking = true, cPredationFirstStart = true, cPredationSecondStart = true, cPredationRush = true,
    cToPredationRushLoop = true }
local REACTION_PREFIX = { "^cDamage", "^cToDamage", "^cDie", "^cToDie", "^cCapture", "^cRide" }
local function is_reaction(name)
    if not name then return false end
    for _, p in ipairs(REACTION_PREFIX) do if name:find(p) then return true end end
    return false
end
MS.is_reaction = is_reaction
-- Hit reactions that the gas-break topple shrugs off (a downed monster does not flinch).
local function light_reaction(name)
    return name ~= nil and (name:find("^cDamageM[ai][xn]$") or name:find("^cDamageCriticalHit") or name:find("PrePointHit")
        or name:find("^cDamageParry") or name:find("^cDamageBlock") or name:find("^cDamageScar")) and true or false
end

local env                                  -- set by MS.install: cfg, log, guarded, actors
local function log(fmt, ...) env.log(string.format(fmt, ...)) end
local PF = require("magnamalo_port.prof")
local F = require("magnamalo_port.fast")
local function XF(s) local h = F.xf(s); return h and h.obj end   -- 0.12.90: his kept transform

-- ------------------------------------------------------------------ helpers
local function short_name(o)
    return o and o:get_type_definition():get_full_name():match("([^%.+]+)$") or nil
end
local LEASH_ALLOW = { "^cWait", "^cSysIdle", "^cSearch", "^cSmellSearch", "^cRoar", "^cBarkPetit", "^cRefresh",
    "^cTurn", "^cQuickTurn", "^cTired" }
local function LEASH_OK(name)
    if is_reaction(name) then return true end
    for _, p in ipairs(LEASH_ALLOW) do if name:find(p) then return true end end
    return false
end
local arena_stage
local function in_locale(s)
    local ms = s.ms
    if ms.locale ~= nil then return ms.locale end
    ms.locale_tries = (ms.locale_tries or 0) + 1
    local ok, st = pcall(function()
        local mfm = sdk.get_managed_singleton("app.MasterFieldManager")
        return mfm and mfm:call("get_CurrentStage")
    end)
    if arena_stage == nil then
        local ok2, v = pcall(function()
            return sdk.find_type_definition("app.FieldDef.STAGE"):get_field("ST401"):get_data(nil)
        end)
        arena_stage = ok2 and v or false
    end
    if ok and type(st) == "number" and st >= 0 and arena_stage then
        ms.locale = (st ~= arena_stage)
        ms.stage = st
        log("moveset: stage %d (arena %d): %s", st, arena_stage, ms.locale and "locale quest - he stays in his area" or "arena")
        return ms.locale
    end
    if ms.locale_tries >= 300 then
        ms.locale = false
        log("moveset: stage not readable (%s); treated as the arena", tostring(st))
    end
    return false
end
MS.in_locale = in_locale

-- 0.12.97 (user: on the Basin quest he stopped attacking mid-fight and only idled and looked around, however much he
-- was hit; log: "hunter out of his area; held the host's cTongueAttack"): the 0.12.85 leash measured the hunter's
-- distance from his spawn point, and a long fight in Oilwell's large area 15 drifts past 50 m of it while the hunter
-- is right next to him. Now the hunter has left only when the game puts them in a different area from his
-- (app.EnemyManager.getAreaNoNearPoint(hunter position, stage) vs his cEmModuleArea.get_CurrentAreaNo) AND they are
-- more than locale_leash (50 m) from HIM. Back as soon as they're in his area again or within leash - 8 m of him
-- (so hitting him always brings him back). Areas re-read every 30 ticks; if either can't be read, distance from him
-- alone decides, at locale_leash_far (80 m).
local function hunter_area_check(s)
    local ms, t = s.ms, s.ms.t
    if (ms.tickn or 0) - (ms.area_tick or -100) < 30 then return end
    ms.area_tick = ms.tickn or 0
    local okm, mine = pcall(function() return s.em:get_field("Area"):call("get_CurrentAreaNo") end)
    local okh, theirs = pcall(function()
        local em = sdk.get_managed_singleton("app.EnemyManager")
        return em:call("getAreaNoNearPoint(via.vec3, app.FieldDef.STAGE)", Vector3f.new(t.px, t.py or 0, t.pz), ms.stage)
    end)
    mine = okm and type(mine) == "number" and mine > 0 and mine < 255 and mine or nil          -- 255: no area
    theirs = okh and type(theirs) == "number" and theirs > 0 and theirs < 255 and theirs or nil
    if not ms.area_said then
        ms.area_said = true
        log("moveset: areas %s (his %s, hunter's %s)", (mine and theirs) and "readable" or "not readable - distance only",
            tostring(mine), tostring(theirs))
    end
    if theirs and theirs ~= ms.area_theirs and t.px then         -- 0.12.99: where the hunter enters each area
        log("moveset: hunter entered area %d at (%.1f, %.1f, %.1f)", theirs, t.px, t.py or 0, t.pz)
    end
    ms.area_mine, ms.area_theirs, ms.area_ok = mine, theirs, (mine and theirs) and true or nil
end
-- true when the hunter is in another area (areas readable), nil when unknown
local function hunter_other_area(s)
    local ms = s.ms
    if not ms.area_ok then return nil end
    return ms.area_mine ~= ms.area_theirs
end

local function now(s) return s.ms.clock end

-- class short name -> {category, index} in the host's action controller
local function action_table(s)
    if s.ms.ids then return s.ms.ids end
    local ids = {}
    local ctrl = s.character:call("get_BaseActionController")
    local groups = ctrl and ctrl:get_field("_ActionList")
    if groups then
        for cat = 0, groups:call("get_Count") - 1 do
            local list = groups:call("get_Item", cat)
            for i = 0, (list and list:call("get_Length") or 0) - 1 do
                local n = short_name(list:get_element(i))
                if n and not ids[n] then ids[n] = { cat, i } end
            end
        end
        s.ms.ids = ids
    end
    return ids
end

local function find_action(s, name)
    local hit = action_table(s)[name]
    if not hit then return nil end
    local id = ValueType.new(ACTION_ID)
    id:set_field("_Category", hit[1]); id:set_field("_Index", hit[2])
    return id, hit
end

local function request(s, name)
    local id = find_action(s, name)
    if not id then log("moveset: host action %s not found", name); return false end
    s.ms.requesting = true
    local ok, accepted = pcall(s.character.call, s.character, "requestActionOnlyMaster(ace.ACTION_ID, System.Int32)", id, 0)
    s.ms.requesting = false
    if not ok then log("moveset: request %s failed: %s", name, tostring(accepted)); return false end
    s.ms.requested = name
    return accepted
end

local function layer0(s)
    local h = F.layer(s)       -- 0.12.90: the runtime's kept layer
    return h and h.obj
end

-- Play a motion through the host's own supporter (so its motion sequence - attack collision, sounds - runs).
local function play(s, id, start, interp)
    s.ms.ours = true
    local ok = false
    if s.ms.detail_ok ~= false then
        ok = pcall(function()
            local d = ValueType.new(sdk.find_type_definition("ace.MOTION_SET_DETAIL"))
            -- Nullable<float> StartFrame @0, Nullable<int> InterpolationFrame @8, Nullable<Mode> @0x10, Nullable<Curve> @0x18
            if start and start > 0 then d:write_byte(0x0, 1); d:write_float(0x4, start) end
            d:write_byte(0x8, 1); d:write_dword(0xC, math.floor(interp or env.cfg.blend))
            d:write_byte(0x10, 1); d:write_dword(0x14, 2)       -- CrossFade
            d:write_byte(0x18, 1); d:write_dword(0x1C, 1)       -- Smooth
            s.supporter:call(SET_MOTION_EX, id, d, 0)
        end)
        if not ok and s.ms.detail_ok == nil then s.ms.detail_ok = false; log("moveset: setMotionEx unavailable, using setMotion") end
        if ok then s.ms.detail_ok = true end
    end
    if not ok then ok = pcall(s.supporter.call, s.supporter, SET_MOTION, id, 0) end
    s.ms.ours = false
    s.ms.cur, s.ms.cur_start, s.ms.cur_interp = id, start, interp
    s.ms.play_tick, s.ms.play_id = s.ms.tickn or 0, id
    return ok
end

-- 0.12.80 (user: he snaps to his idle pose for a split second after some attacks; 0.12.78 log: 5 of 16 attack-to-
-- attack changes went attack -> idle -> next attack within 0-2 frames): an attack's end started a cross-fade to idle
-- at once, and the next attack (picked the same or the next tick) started a second cross-fade into it, which drops
-- the attack's pose (a cross-fade starting during another one fades from the layer's current motion, idle). The idle
-- is now asked for here and played only if no program has started idle_defer ticks later; back-to-back attacks blend
-- straight from the last one's pose, as chained phases already do. The gap between attack rounds (0.4 s) and waits
-- still get the idle, 3 ticks later.
local function want_idle(s, interp)
    local n = env.cfg.idle_defer or 3
    if n <= 0 then play(s, IDLE, 0, interp); return end
    s.ms.idle_defer = { n = 0, interp = interp }
end
local idle_logs = 0
local function idle_defer_tick(s)
    local ms = s.ms
    local d = ms.idle_defer
    if not d then return end
    if ms.prog or s.action ~= env.cfg.donor then ms.idle_defer = nil; return end     -- an attack or reaction took over
    d.n = d.n + 1
    if d.n >= (env.cfg.idle_defer or 3) then
        ms.idle_defer = nil
        play(s, IDLE, 0, d.interp)
        if idle_logs < 6 then idle_logs = idle_logs + 1; log("blend: nothing followed for %d ticks; cross-fading to idle over %d frames", d.n, d.interp or -1) end
    end
end

-- The supporter may apply a motion a frame later. If it still is not on the layer after 3 frames (refused or
-- remapped by a filter), put it on the layer directly.
local function verify_play(s, prog)
    if not prog.mot or prog.seen_mot then return end
    local layer = layer0(s)
    if not layer then return end
    local id = (layer:call("get_MotionBankID") << 12) | layer:call("get_MotionID")
    if id == prog.mot then prog.seen_mot = true; return end
    if prog.age_state >= 3 and not prog.forced then
        prog.forced = true
        layer:call(CHANGE, prog.mot >> 12, prog.mot & 0xfff, s.ms.cur_start or 0.0, s.ms.cur_interp or env.cfg.blend, 2, 1)
        s.ms.direct_plays = (s.ms.direct_plays or 0) + 1
    end
end

-- ------------------------------------------------------------------ target sensing
-- 0.12.45 (user: with a Palico he went after the cat far too often): when the game's target is a Palico, roll once
-- per otomo_hold seconds; only cfg.otomo_focus of the time is it kept, otherwise he goes for the hunter instead.
local OTOMO_T, GR_mod
local function pet_redirect(s, go)
    if env.cfg.otomo_focus == nil or env.cfg.otomo_focus >= 1 then return nil end
    OTOMO_T = OTOMO_T or sdk.typeof("app.OtomoCharacter")
    if not OTOMO_T then return nil end
    local okc, comp = pcall(go.call, go, "getComponent(System.Type)", OTOMO_T)
    if not okc or not comp then s.ms.pet = nil; return nil end
    local ms, t = s.ms, now(s)
    if not ms.pet or t >= ms.pet.till then
        local keep = math.random() < env.cfg.otomo_focus
        ms.pet = { keep = keep, till = t + (env.cfg.otomo_hold or 8) }
        ms.pet_logs = (ms.pet_logs or 0) + 1
        if ms.pet_logs <= 8 then log("target: game picked the Palico; %s", keep and "going for it" or "going for the hunter instead") end
    end
    if ms.pet.keep then return nil end
    GR_mod = GR_mod or require("magnamalo_port.grab")
    local h = GR_mod.hunter_pos and GR_mod.hunter_pos()
    return h and Vector3f.new(h.x, h.y, h.z) or nil
end

local function sense(s)
    local t = s.ms.t
    t.valid = false
    local em = s.em
    -- 0.12.90: his target module is kept (fetched again once a second) and called through cached methods
    if em and (not s._tgtm or (s.ticks or 0) - (s._tgtm_t or -999) >= 60) then
        s._tgtm, s._tgtm_t = F.of(s, "em").get("Target"), s.ticks or 0
    end
    local TG = s._tgtm and F.of(s, "_tgtm")
    local tgt = TG and TG.obj
    if not tgt or not TG.call("get_IsCharacterTarget") then return t end
    local p
    if s.ms.key_path ~= false then
        local ok, res = pcall(function()
            local key = TG.call("getTarget(System.Boolean, app.cEmModuleTarget.TARGET_ORDER)", true, 0)
            if key and OBJECT_FOR_KEY then
                local go = OBJECT_FOR_KEY:call(nil, key)
                local tr = go and go:call("get_Valid") and go:call("get_Transform")
                local pos = tr and tr:call("get_Position")
                if pos then
                    local okp, pal = pcall(pet_redirect, s, go)
                    if okp and pal then return pal end
                end
                return pos
            end
        end)
        if ok then p = res else s.ms.key_path = false; log("moveset: target key path failed (%s); using the target module's position", tostring(res)) end
    end
    p = p or TG.call("get_TargetPosition")
    local tr = F.xf(s)
    -- 0.12.103 (log: "target sensing failed: attempt to perform arithmetic on a nil value (field 'x')" once, and the
    -- brain switched off for it): a target position without coordinates is skipped for this tick
    if not p or not tr or type(p.x) ~= "number" then return t end
    local o, q = tr.call("get_Position"), tr.call("get_Rotation")
    local fx, fz = 2 * (q.x * q.z + q.w * q.y), 1 - 2 * (q.x * q.x + q.y * q.y)
    local fl = math.sqrt(fx * fx + fz * fz); if fl > 1e-6 then fx, fz = fx / fl, fz / fl end
    local dx, dy, dz = p.x - o.x, p.y - o.y, p.z - o.z
    -- Rise measures combat range from a point 2 m in front of the body centre
    local ox, oz = dx - fx * 2.0 * env.cfg.scale, dz - fz * 2.0 * env.cfg.scale
    t.valid = true
    t.px, t.py, t.pz = p.x, p.y, p.z
    t.dist = math.sqrt(ox * ox + oz * oz)
    t.raw_dist = math.sqrt(dx * dx + dz * dz)
    t.height = dy
    -- yaw convention: +yaw turns left (Rise's GroundNormalTurn_L clips rotate the root to +90).
    -- t.yaw_err is the yaw (radians) that would face the target; t.angle is degrees with + = target on the right.
    local yaw = math.atan(fx, fz)
    t.yaw_err = (math.atan(dx, dz) - yaw + math.pi) % (2 * math.pi) - math.pi
    t.angle = -math.deg(t.yaw_err)
    return t
end

-- ------------------------------------------------------------------ brain (Rise ThinkData)
local B = {}
local function feel(s)
    if F.of(s, "em").call("get_IsAngry") then return 1 end
    if s.em:call("get_IsTired") then return 2 end
    return 0
end
-- ------------------------------------------------------------------ anger
-- Wilds fills the anger gauge from damage (app.cEnemyAngryCondition), but switches anger on only when the
-- monster's own BTable plays its anger roar. Our brain replaces that BTable, so we do the switch ourselves.
local function anger_cond(s)
    local c = s.em:get_field("Conditions")
    return c and c:call("get_Angry")
end
local function anger_info(s)
    local ok, a = pcall(anger_cond, s)
    if not ok or not a then return nil end
    return a, a:call("get_IsActive"), a:call("get_IsReadyActivate"), a:call("get_ValueRate") or 0
end
local function force_anger(s, why)
    local a, active = anger_info(s)
    if not a then log("anger: no anger condition on this monster"); return false end
    if active then return true end
    local tried = {}
    for _, f in ipairs({
        function() a:call("activate") end,
        function() a:call("forceActivate(System.Boolean, System.Boolean)", false, false) end,
        function() a:call("toLimit"); a:call("activate") end,
    }) do
        local ok, err = pcall(f)
        tried[#tried + 1] = ok and "ok" or tostring(err)
        if a:call("get_IsActive") then break end
    end
    local on = a:call("get_IsActive")
    log("anger: %s -> %s (%s)", why, on and "enraged" or "still calm", table.concat(tried, " / "))
    return on
end
-- ------------------------------------------------------------------ mount (0.12.66)
-- User: a hunt's worth of aerial attacks never mounted him; the host never asked for cDamageRideStart. Wilds keeps
-- mounting as an enemy condition (EmParamBadConditionPreset.cRide: limit / accumulation / decay), like anger;
-- and like anger, the switch-over may be the monster's own BTable's job, which our brain replaces. This finds the
-- ride condition next to Angry on em.Conditions, logs its fill, and (cfg.ride_assist) when it is full and
-- nothing happens, activates it and then asks the host for cDamageRideStart.
-- 0.12.68: the 0.12.67 log listed Conditions' getters and none is the ride: in Wilds the mount gauge is entry
-- RIDE (13) of cEmModuleConditions._Conditions (app.EnemyDef.CONDITION), a cEnemyActivateValueBase like anger.
local RIDE_INDEX = 13
local function ride_cond(s, ms)
    if ms.ride_c ~= nil then return ms.ride_c or nil end
    local c = s.em:get_field("Conditions")
    local arr = c and c:get_field("_Conditions")
    local v
    if arr then
        local ok, e = pcall(arr.get_element, arr, RIDE_INDEX)
        if ok then v = e end
        if not v then ok, e = pcall(arr.call, arr, "Get", RIDE_INDEX); if ok then v = e end end
    end
    if not v then
        log("mount: no ride condition at Conditions._Conditions[%d] (%s)", RIDE_INDEX, arr and "array found" or "no array")
        ms.ride_c = false
        return nil
    end
    local function get(m) local ok, x = pcall(v.call, v, m); return ok and x end
    local function fld(n) local ok, x = pcall(v.get_field, v, n); return ok and x end
    log("mount: ride condition %s: value %s / limit %s, valid %s, disable-activate %s, ready %s, active %s",
        v:get_type_definition():get_full_name(), tostring(get("get_Value")), tostring(get("get_LimitValue")),
        tostring(get("get_IsValid")), tostring(fld("_DisableActivate")), tostring(get("get_IsReadyActivate")),
        tostring(get("get_IsActive")))
    ms.ride_c = v
    return v
end
local function ride_tick(s, ms)
    if env.cfg.ride_watch == false then return end
    local c = ride_cond(s, ms)
    if not c then return end
    local function get(m) local ok, v = pcall(c.call, c, m); return ok and v or nil end
    local rate, ready, active = tonumber(get("get_ValueRate")) or 0, get("get_IsReadyActivate"), get("get_IsActive")
    local key = string.format("%.0f%s%s", rate * 20, tostring(ready), tostring(active))
    if key ~= ms.ride_key then
        ms.ride_key = key
        log("mount: ride gauge %.0f %% (value %s / %s, ready %s, active %s) during %s", rate * 100, tostring(get("get_Value")),
            tostring(get("get_LimitValue")), tostring(ready), tostring(active), tostring(s.action))
    end
    local riding = s.action and (s.action:find("Ride") ~= nil)
    if riding then ms.ride_wait = nil; return end
    if env.cfg.ride_assist == false then return end
    local t = now(s)
    if ready and not active then
        ms.ride_wait = ms.ride_wait or t
        if t - ms.ride_wait > 0.3 and not ms.ride_activated then
            ms.ride_activated = t
            local ok, err = pcall(c.call, c, "activate")
            log("mount: gauge full and nothing happened: activate() %s", ok and "ok" or tostring(err))
        end
    elseif active and ms.ride_activated and t - ms.ride_activated > 0.3 and not ms.ride_requested then
        ms.ride_requested = true
        log("mount: condition active but no ride reaction: asking the host for cDamageRideStart -> %s", tostring(request(s, "cDamageRideStart")))
    elseif not ready and not active then
        ms.ride_wait, ms.ride_activated, ms.ride_requested = nil, nil, nil
    end
end
MS.ride_tick = ride_tick

-- 0.12.74 (user: still doesn't follow him well on the mount; log: one cRideRampageHead, then the host left the ride
-- with cRoarShort and the brain took over with ForwardStep / FlyGas / tail swings while the hunter was still on):
-- the game's own "a hunter is riding" flag (cEnemyContext.Ride, cEmModuleRide.get_IsRiding). While it is set the
-- brain runs no programs and lets no ordinary host action through; he keeps thrashing with the host's ride actions
-- until the mount ends (finisher, fall-off, topple: all reactions or ride actions, which pass).
local RIDE_LOOP = { "cRideRampageHead", "cRideRampageHead", "cRideRampageHip" }
-- 0.12.81 (user: the mount should play like Doshaguma / retail Wilds, not a fixed thrash loop): what the host's own
-- ride AI picks while ridden goes through, as in retail - the ride thrashes, the wall bump, and the attacks it mixes
-- in (in the logs: cRoarShort, cBite, cSwingUpPunch, cDash toward a wall); they play as Magnamalo's motions.
local RIDE_HOST_OK = { "^cRoar", "^cBarkPetit", "^cBite", "^cSwingUpPunch", "^cTongueAttack", "^cDash", "^cToDashStop",
    "^cQuickTurn", "^cTurn", "^cWait" }
local function ride_host_ok(name)
    if not name then return false end
    for _, p in ipairs(RIDE_HOST_OK) do if name:find(p) then return true end end
    return false
end
-- a flinch while ridden plays Rise's Marionette flinches (MarioHirumiS / MarioHirumiM) instead of his ground ones
local RIDE_FLINCH_S, RIDE_FLINCH_M = (5 << 12) | 14, (5 << 12) | 15
local function is_ride_action(name)
    return name ~= nil and (name:find("^cRide") ~= nil or is_reaction(name))
end
local function riding_now(s, ms)
    if env.cfg.ride_hold == false then return false end
    if ms.ride_mod == nil then
        local ok, m = pcall(s.em.get_field, s.em, "Ride")
        ms.ride_mod = (ok and m) or false
        if not ms.ride_mod then log("mount: no ride module on the enemy context; the mount hold is off") end
    end
    if not ms.ride_mod then return false end
    local ok, r = pcall(ms.ride_mod.call, ms.ride_mod, "get_IsRiding")
    local riding = ok and r == true
    if riding ~= (ms.riding or false) then
        local function g(m) local ok2, v = pcall(ms.ride_mod.call, ms.ride_mod, m); return ok2 and v or nil end
        log("mount: hunter %s (action %s, cycles %s, finisher vital %s, riders %s)", riding and "on his back" or "off",
            tostring(s.action), tostring(g("get_RideCycleCount")), tostring(g("get_SuccessVitalRate")),
            tostring(g("get_RidersCount")))
        ms.riding = riding
        ms.ride_loop_i, ms.ride_req = 0, nil
    end
    return riding
end
MS.riding_now = riding_now

local function anger_tick(s, ms)
    if not env.cfg.anger_assist then return end
    local a, active, ready, rate = anger_info(s)
    if not a then return end
    local t = now(s)
    if not ms.anger_log or t - ms.anger_log > 30 then
        ms.anger_log = t
        log("anger gauge %.0f%% (ready %s, active %s)", rate * 100, tostring(ready), tostring(active))
    end
    if active then
        ms.anger_hp = nil
        -- 0.12.45 (user: enraged much longer): the anger timer runs at 1 / anger_time_x speed
        local x = env.cfg.anger_time_x or 2.0
        if x > 0 and x ~= 1 then
            local okr, err = pcall(a.call, a, "setTimerRate", 1.0 / x)
            if not ms.anger_rate_logged then
                ms.anger_rate_logged = true
                local okt, at = pcall(a.call, a, "get_ActivateTime")
                log("anger: timer slowed to 1/%.1f (%s); base anger time %s", x, okr and "ok" or tostring(err), okt and tostring(at) or "?")
            end
        end
        return
    end
    -- fallback when the gauge never moves: Rise-like anger after losing `anger_hp_step` % of max HP
    s._hpm = s._hpm or s.character:call("get_HealthMgr")
    local hp = F.of(s, "_hpm")
    hp = hp and hp.call("get_HealthNormalized") * 100 or 100
    ms.anger_hp = ms.anger_hp or hp
    local by_hp = rate <= 0.001 and (ms.anger_hp - hp) >= (env.cfg.anger_hp_step or 15)
    if (ready or rate >= 0.999 or by_hp) and not ms.prog then
        force_anger(s, ready and "gauge ready" or rate >= 0.999 and "gauge full" or "HP fallback")
        ms.anger_hp = nil
    end
end

local function hp_percent(s)
    s._hpm = s._hpm or s.character:call("get_HealthMgr")
    local h = F.of(s, "_hpm")
    return h and h.call("get_HealthNormalized") * 100 or 100
end

-- ------------------------------------------------------------------ capture (0.12.103)
-- User: trapped and two tranq bombs, nothing happened (log: cDamageTrapParalyse ran its 272 frames and he got up).
-- Wilds keeps capture in two places: the Dying module on his context (cEmModuleDying: IsDying = limping, below
-- DyingVitalRate; IsEnableCapture; CaptureVitalRate) and the tranq gauge, entry CAPTURE (17) of
-- cEmModuleConditions._Conditions (cEnemyBadConditionCapture, filled by cEnemyBadConditionCapture.addValue). The
-- quest data is fine (dying 15 % / capture 2.0, the same 2.0 as nearly every base-game monster). This logs all of it
-- when it changes and every tranq hit.
-- 0.12.105 (user: Magnamalo should not be capturable; traps still work; all quests slay quests): the 0.12.103 capture
-- assist is gone. Instead (cfg.capture_block) his Dying module's IsEnableCapture is kept off, and the host's capture
-- actions (cCaptureTrapParalyse / cCaptureTrapFall) are held back by the action-request guard, so a tranquilised
-- trap simply runs out like any other trap.
local CAPTURE_INDEX = 17
local CAPTURE_ACTIONS = { "cCaptureTrapParalyse", "cCaptureTrapFall" }
local CAP_TRAP = { cDamageTrapParalyse = "cCaptureTrapParalyse", cDamageTrapFall = "cCaptureTrapFall",
    cDamageTrapFallSleep = "cCaptureTrapFall", cDamageTrapFallStun = "cCaptureTrapFall",
    cDamageTrapFallParalyse = "cCaptureTrapFall" }
local function cap_get(o, m)
    if not o then return nil end
    local ok, v = pcall(o.call, o, m)
    if ok then return v end
    return nil
end
local function capture_parts(s, ms)
    if ms.cap_dy == nil then
        local ok, d = pcall(s.em.get_field, s.em, "Dying")
        ms.cap_dy = (ok and d) or false
        local c = s.em:get_field("Conditions")
        local arr = c and c:get_field("_Conditions")
        local v
        if arr then
            local ok2, e = pcall(arr.get_element, arr, CAPTURE_INDEX)
            if ok2 then v = e end
        end
        ms.cap_c = v or false
        local okp, pre = pcall(function() return v and v:get_field("_PresetParam") end)
        log("capture: dying module %s, tranq gauge %s (%s), preset %s", ms.cap_dy and "found" or "missing",
            v and v:get_type_definition():get_full_name() or "missing", arr and "array found" or "no array",
            okp and (pre and "set" or "none") or "?")
    end
    return ms.cap_dy or nil, ms.cap_c or nil
end
local function capture_state(s, ms)
    local dy, c = capture_parts(s, ms)
    return {
        hp = hp_percent(s), dying = cap_get(dy, "get_IsDying"), enable = cap_get(dy, "get_IsEnableCapture"),
        cap_rate = cap_get(dy, "get_CaptureVitalRate"), dying_rate = cap_get(dy, "get_DyingVitalRate"),
        value = cap_get(c, "get_Value"), limit = cap_get(c, "get_LimitValue"),
        ready = cap_get(c, "get_IsReadyActivate"), active = cap_get(c, "get_IsActive"),
    }
end
local function capture_line(st, action)
    local function n(x) return type(x) == "number" and string.format("%.1f", x) or tostring(x) end
    return string.format("HP %.1f %%, limping %s (dying rate %s), capture allowed %s (capture rate %s), tranq gauge %s / %s (ready %s, active %s) during %s",
        st.hp, tostring(st.dying), n(st.dying_rate), tostring(st.enable), n(st.cap_rate), n(st.value), n(st.limit),
        tostring(st.ready), tostring(st.active), tostring(action))
end
local cap_hooked = false
local function hook_tranq()
    if cap_hooked then return end
    cap_hooked = true
    local td = sdk.find_type_definition("app.cEnemyBadConditionCapture")
    local m = td and td:get_method("addValue(System.Single)")
    if not m then log("capture: cEnemyBadConditionCapture.addValue not found; tranq hits are not logged"); return end
    sdk.hook(m, function(args)
        pcall(function()
            local a = sdk.to_int64(args[2]) or 0
            for _, s in pairs(env.actors or {}) do
                local ms = s and s.ms
                if ms and ms.cap_c and ms.cap_c:get_address() == a then
                    ms.cap_hits = (ms.cap_hits or 0) + 1
                    if ms.cap_hits <= 12 then
                        local st = capture_state(s, ms)
                        log("capture: tranq hit +%.1f: %s", sdk.to_float(args[3]) or -1, capture_line(st, s.action))
                    end
                end
            end
        end)
    end, nil)
    log("capture: hooked cEnemyBadConditionCapture.addValue (tranq hits)")
end
local function capture_tick(s, ms)
    if env.cfg.capture_watch == false then return end
    pcall(hook_tranq)
    local t = now(s)
    local trap = s.action and CAP_TRAP[s.action]
    if not trap and ms.cap_t and t - ms.cap_t < 0.5 then return end
    ms.cap_t = t
    local st = capture_state(s, ms)
    -- (with capture blocked, the game turning IsEnableCapture back on is not news: left out of the change key)
    local en = env.cfg.capture_block == false and tostring(st.enable) or "-"
    local key = string.format("%s|%s|%d|%s|%s|%s", tostring(st.dying), en, math.floor(st.hp / 5),
        tostring(st.ready), tostring(st.active), tostring(trap ~= nil))
    if key ~= ms.cap_key then
        ms.cap_key = key
        log("capture: %s", capture_line(st, s.action))
    end
    if env.cfg.capture_block ~= false and st.enable then
        local dy = capture_parts(s, ms)
        local ok = dy and pcall(dy.call, dy, "set_IsEnableCapture(System.Boolean)", false)
        if not ms.cap_off_said then
            ms.cap_off_said = true
            log("capture: switched capture off (%s) - he can be trapped but not captured", ok and "ok" or "failed")
        end
    end
    if env.cfg.capture_block ~= false and trap and (st.active or st.ready) and not ms.cap_tranq_said then
        ms.cap_tranq_said = true
        log("capture: tranquilised in a trap; capture is blocked, the trap runs out (%s)", capture_line(st, s.action))
    end
end

local COND = {}
COND.T = function() return true end
COND.AE = function(s, f) return f.act_done ~= false end
COND.Lot = function(s, f, c) return s.ms.lot == c[2] end
COND.Dist = function(s, f, c)
    local t = s.ms.t
    if c[3] == 1 then return t.dist >= c[2] end
    return t.dist <= c[2]
end
-- Hellfire-clad parts. Rise names them; OnibiExpand (Normal 12/13) turns them on, an attack chosen because a
-- part was clad uses it up, and they fade after a while.
local PART_NAMES = { ["鬼火まとい（顔）"] = "face", ["鬼火まとい（腕）"] = "arm", ["鬼火まとい（尻尾）"] = "tail",
                     ["ガス溜まり（背中）"] = "back" }
COND.Parts = function(s, f, c)
    local k = PART_NAMES[c[2]]
    local until_t = k and s.ms.parts[k]
    local on = until_t ~= nil and now(s) < until_t
    if on then f.part_hit = f.part_hit or {}; f.part_hit[k] = true end
    return on
end
COND.Range = function(s, f, c)
    local r, d = D.ranges, s.ms.t.dist
    local k = c[2]
    if k < 4 then return d < r[k + 1] * env.cfg.range_scale end
    return true
end
COND.Timer = function(s, f, c)
    local id = c[2]
    local at = s.ms.timers[id]
    return at == nil or now(s) - at >= (D.timers[id] or 0)
end
COND.Rnd = function(s, f, c) return (s.ms.rnd or 0) < c[2] end
COND.LR = function(s, f, c)
    local left = s.ms.t.angle < 0
    if c[2] == 0 then return left end
    return not left
end
COND.Ang = function(s, f, c) return math.abs(s.ms.t.angle) <= c[2] * 0.5 end
COND.Rank = function(s, f, c) return c[2] == 3 end   -- this quest is Master Rank
COND.Feel = function(s, f, c) return feel(s) == c[2] end
COND.Stance = function(s, f, c) return (s.ms.stance or 0) == c[2] end
COND.Fury = function(s) return s.hf ~= nil and s.hf.fury == true end     -- 0.12.0: hellfire.lua
COND.F = function() return false end
-- Counters Rise never clears in this data (only #10, "hunter kept out of sight") would stay past the check value
-- forever, so once the look-around fired it would keep firing whenever its 5-minute timer allowed. Using the
-- count up when the check passes keeps it to "after the hunter stayed behind it again".
local NEVER_CLEARED = nil
COND.Cnt = function(s, f, c)
    if NEVER_CLEARED == nil then
        local cleared = {}
        NEVER_CLEARED = {}
        for _, st in pairs(D.think) do for _, x in pairs(st) do for _, a in ipairs(x.a or {}) do
            if a[1] == "CntClr" then cleared[a[2]] = true end end end end
        for _, st in pairs(D.think) do for _, x in pairs(st) do for _, a in ipairs(x.a or {}) do
            if a[1] == "CntAdd" and not cleared[a[2]] then NEVER_CLEARED[a[2]] = true end end end end
    end
    local ok = (s.ms.counters[c[2]] or 0) >= c[4]
    if ok and NEVER_CLEARED[c[2]] then s.ms.counters[c[2]] = 0 end
    return ok
end
COND.Hp = function(s, f, c) return hp_percent(s) >= c[2] end      -- Rise: "HP still above x%"
COND["?"] = function() return false end
COND.Not = function(s, f, c) return not B.cond(s, f, c[2]) end
function B.cond(s, f, c)
    local fn = COND[c[1]]
    if not fn then return false end
    return fn(s, f, c)
end

local function hist_top(s) return s.ms.hist[#s.ms.hist] end
local function lot(s, opts)
    local top = hist_top(s)
    local w, total = {}, 0
    for i, o in ipairs(opts) do
        local skip = false
        if top then
            for _, chk in ipairs(o[3]) do
                if chk[1] == top[1] and chk[2] == top[2] then skip = true end
            end
        end
        w[i] = (not skip) and math.max(o[1], 0) or 0
        total = total + w[i]
    end
    if total <= 0 then                         -- everything excluded: fall back to the plain weights
        total = 0
        for i, o in ipairs(opts) do w[i] = math.max(o[1], 1); total = total + w[i] end
    end
    local r = math.random() * total
    for i = 1, #opts do
        r = r - w[i]
        if r <= 0 and w[i] > 0 then return i - 1 end
    end
    for i = #opts, 1, -1 do if w[i] > 0 then return i - 1 end end
    return 0
end

local ACT = {}
ACT.Reg = function(s, f, a)
    local h = s.ms.hist
    h[#h + 1] = { a[2], a[3] }
    if #h > 16 then table.remove(h, 1) end
end
ACT.Unreg = function(s, f, a)
    local h = s.ms.hist
    for i = #h, 1, -1 do
        if h[i][1] == a[2] and h[i][2] == a[3] then table.remove(h, i); return end
    end
end
ACT.LotSet = function(s, f, a) s.ms.lot = lot(s, a[2]) end
ACT.RndSet = function(s, f, a) s.ms.rnd = math.random(0, (a[2] or 100) - 1) end
ACT.CntClr = function(s, f, a) s.ms.counters[a[2]] = 0 end
ACT.CntAdd = function(s, f, a) s.ms.counters[a[2]] = (s.ms.counters[a[2]] or 0) + (a[3] or 1) end
ACT.TmrRst = function(s, f, a) s.ms.timers[a[2]] = now(s) end
ACT.Act = function(s, f, a)
    f.act_done = false
    -- a clad part that steered the choice (tested by a table still on the stack) is used up by this action
    local consume = {}
    for _, fr in ipairs(s.ms.stack) do for k in pairs(fr.part_hit or {}) do consume[k] = true end end
    s.ms.want = { cat = a[2], no = a[3], frame = f, parts = a[5], consume = consume, var = a[6], fh = a[4] }
end
-- Em089_05ActionSetAttack: the Sunbreak (MR) action numbers 10000+. Up to 0.12.21 this was taken for Scorned-only
-- and skipped, but em089_act_108 (MR, in Fury) uses it for base Magnamalo's double hellfire tail thrust
-- (GigaDrillBreak3_*: wind-up, thrust, retarget, second thrust, end; motions 2,572-577 and em089_00_22016-22033),
-- so in MR the thrust never came out unless the "Feel 2" single-thrust branch was taken (user). Played like Act.
-- Only the thrust chain (10002-10014) is played: the other Act05 users (combo_251's crown tail stab, 5004/5005 and
-- 10025/10026) are Scorned Magnamalo's, on its bank-9 motions, and stay skipped.
ACT.Act05 = function(s, f, a)
    local no = a[2] or 0
    if env.cfg.mr_double_thrust == false or no < 10002 or no > 10014 then f.act_done = true; return end
    ACT.Act(s, f, { "Act", "Attack", a[2], 0 })
end

local function push(s, name)
    local data = D.think[name]
    if not data then log("moveset: missing think table %s", name); return false end
    local st = s.ms.stack
    if #st >= 24 then log("moveset: think stack overflow at %s", name); return false end
    st[#st + 1] = { name = name, data = data, sid = 0, entered = false }
    return true
end

local function pop(s)
    local st = s.ms.stack
    st[#st] = nil
    local p = st[#st]
    if p then p.child_done = true; return true end
    -- the hub finished: a short breather after a hub pass that attacked (Rise re-thinks every frame otherwise)
    if s.ms.hub_acted then
        s.ms.hub_acted = false
        s.ms.gap = env.cfg.gap
        s.ms.idle_pending = true
        return false
    end
    return true
end

-- One brain step. Returns true to keep stepping this tick.
local function think_step(s)
    local st = s.ms.stack
    local f = st[#st]
    if not f then
        s.ms.hub_runs = (s.ms.hub_runs or 0) + 1
        return push(s, D.hub)
    end
    local state = f.data[f.sid]
    if not state then return pop(s) end
    if not f.entered then
        f.entered, f.child_done, f.act_done = true, false, nil
        for _, a in ipairs(state.a or {}) do
            local fn = ACT[a[1]]
            if fn then fn(s, f, a) end
        end
        if s.ms.want then return false end          -- an action was asked for: the player runs it
        if state.ref and push(s, state.ref) then return true end
        f.child_done = true
    end
    if f.act_done == false then return false end     -- still performing
    if not state.t then return pop(s) end
    for _, tr in ipairs(state.t) do
        if (not tr.u or f.child_done) and B.cond(s, f, tr.c) then
            f.sid, f.entered = tr.to, false
            return true
        end
    end
    return false
end

local function brain_reset(s, why)
    s.ms.stack, s.ms.want = {}, nil
    s.ms.lot, s.ms.rnd, s.ms.hub_acted = nil, nil, false
    if why then log("moveset: brain reset (%s)", why) end
end

local function brain_tick(s)
    local steps = 0
    while steps < 300 and not s.ms.want and think_step(s) do steps = steps + 1 end
    if s.ms.want then s.ms.idle_ticks = 0; return end
    s.ms.idle_ticks = (s.ms.idle_ticks or 0) + 1
    if s.ms.idle_ticks == 600 then
        log("moveset: no action chosen for 10 s (stack %d); restarting the hub", #s.ms.stack)
        brain_reset(s)
    end
end

-- ------------------------------------------------------------------ program player
local P = {}
local LETTERS = { [0] = { "C", "D", "A", "B", "E", "F" }, [1] = { "E", "F", "C", "D", "A", "B" } }
local function pick_leaf(s, st, m)
    if type(m) ~= "table" then return m end
    local ids = m.leaf
    s.ms.picked_blend = st.ba ~= nil
    if #ids == 1 then return ids[1] end
    local ratio = 0
    local t = s.ms.t
    if st.ba then
        local lim = (t.angle < 0) and st.ba[1] or st.ba[2]
        ratio = math.min(1, math.abs(t.angle) / math.max(lim, 1))
    elseif st.bd then
        ratio = math.max(0, math.min(1, (t.dist - st.bd[1]) / math.max(st.bd[2] - st.bd[1], 0.1)))
    end
    return ids[math.floor(ratio * (#ids - 1) + 0.5) + 1]
end
local function pick_multi(s, v)
    for _, k in ipairs(LETTERS[s.ms.stance or 0]) do
        if v[k] then return v[k] end
    end
end
-- Rise remembers which side (left/right) it last chose. A phase marked UseOld (_LrSelectType 1; LastFoot 2 too)
-- plays that side again instead of looking at where the hunter is now, and Em089CheckMotionDirection tests it.
-- Up to 0.12.0 every phase re-picked by the hunter's side, so an attack could wind up on one side and strike from
-- the other (the dashing tail stab: tail cocked left, thrust from the right, through the hunter).
local function pick_side(s, p)
    local lrs = p.lrs or 0
    if (lrs == 1 or lrs == 2) and s.ms.lr_left ~= nil then return s.ms.lr_left end
    local left = s.ms.t.angle < 0
    s.ms.lr_left = left
    return left
end
local function resolve(s, st, step)
    local p = st.p
    s.ms.picked_blend = false
    -- 0.12.7: was `lr and pick_side(s, p) or angle < 0`. A remembered RIGHT side is `false`, so the `or` threw it
    -- away and re-picked by where the hunter stood now: an attack started on the right could finish from the left
    -- (backflip tail slam: start 2,1 right, flip 2,13 left, landing beside the hunter). Left memory was unaffected.
    local left
    if p.k == "lr" or p.k == "lrm" then left = pick_side(s, p) else left = s.ms.t.angle < 0 end
    local m
    if p.k == "d" then m = p.m
    elseif p.k == "m" then m = pick_multi(s, p.v)
    elseif p.k == "lr" then m = left and p.l or p.r
    elseif p.k == "lrm" then m = pick_multi(s, left and p.l or p.r)
    elseif p.k == "seq" then m = p.v[step or 1]
    end
    return pick_leaf(s, st, m)
end

local function motion_done(s, prog, lead)
    local layer = layer0(s)
    if not layer or not prog.mot then return true end
    local id = (layer:call("get_MotionBankID") << 12) | layer:call("get_MotionID")
    if id ~= prog.mot then return prog.seen_mot or prog.age_state > 20 end      -- replaced, or never took: move on
    local fr = layer:call("get_Frame")
    local endf = D.mot_end[prog.mot] or (prog.ef ~= nil and prog.ef > 0 and prog.ef) or layer:call("get_EndFrame")
    if not endf or endf <= 0 then endf = D.end_frame[prog.mot] or 60 end
    if fr + 0.5 < (prog.last_frame or 0) then prog.looped = true end      -- loop wrapped
    prog.last_frame = fr
    -- 0.12.58 (user: the turning tail thrust overshot in recent hunts): the early end (cfg.end_lead, 0.12.45) cut
    -- TurnQuickTailAttack_Turn (9,6/7/8, ~20 frames) 8 frames short, in the middle of its Rise homing window
    -- (frames 1-22: take up 18 m spacing before the 18 m jump), so the jump started from the wrong distance. Never
    -- end before a clip's homing windows have run.
    -- 0.12.59 (review): the same goes for Rise's turn-to-target windows (TurnQuickTailAttack's 9,4/9,5 turn runs to
    -- the clip's last frame 67, so 8 frames of its aim were cut: another reason the turning tail thrust went wide),
    -- and the lead is at most a quarter of the clip (PredationSearchFromTriangle's 5- and 10-frame clips ended on
    -- their first tick: "finished after 0.0 s").
    lead = lead or 1.0
    if lead > 1.0 then
        local wend = 0
        for _, tbl in ipairs({ D.homing, D.turn }) do
            for _, w in ipairs((tbl and tbl[prog.mot]) or {}) do if w[2] > wend then wend = w[2] end end
        end
        if wend > 0 then lead = math.min(lead, endf - wend) end
        lead = math.max(1.0, math.min(lead, endf * 0.25))
    end
    return prog.looped or fr >= endf - lead
end

-- Turn toward the target during Rise's turn windows. The converted RotAdjustTargetRange tracks should do this
-- natively; this only closes whatever error is left, within the window's own angle budget.
local function rotate_yaw(s, d)
    local function rot(tr)
        if not tr then return end
        local q = tr:call("get_Rotation")
        local c, sn = math.cos(d * 0.5), math.sin(d * 0.5)
        tr:call("set_Rotation(via.Quaternion)", Quaternion.new(c * q.w - sn * q.y, c * q.x + sn * q.z, c * q.y + sn * q.w, c * q.z - sn * q.x))
    end
    rot(XF(s))
    local holder = s.character:call("get_GameContextHolder")
    local ok, ct = pcall(holder.call, holder, "get_Transform")
    if ok then rot(ct) end
end
local function turn_assist(s, prog, dt)
    if not env.cfg.turn_assist or not prog.mot or not s.ms.t.valid then return end
    -- 0.12.47 (user: the first hellfire tail thrust often missed, the second never did): the first thrust's wind-up
    -- (GigaDrillBreak*_1Start, ~1.5 s) aimed once, at its start, so a hunter who moved during it was missed (log:
    -- 5 deg at the wind-up, 42 deg when the thrust came out). The second thrust re-aims from where the hunter is.
    -- The wind-up now keeps turning toward the hunter, up to cfg.thrust_track deg a frame.
    -- Only over the last 45 % of the wind-up, after its own (blend-leaf) turn is done, so the two don't add up.
    local late = false
    if prog.p and prog.p.name and prog.p.name:match("^GigaDrillBreak%d_[LR]_1Start$") and (env.cfg.thrust_track or 3) > 0 then
        local layer = layer0(s)
        local ef = D.end_frame[prog.mot] or 0
        late = layer ~= nil and ef > 0 and layer:call("get_Frame") >= ef * 0.55
    end
    if late then
        prog.bturn = nil
        local budget = math.rad(env.cfg.thrust_track or 3) * dt * 60
        local err = s.ms.t.yaw_err
        local step = math.max(-budget, math.min(budget, err))
        if math.abs(step) > 1e-4 then
            rotate_yaw(s, step)
            s.ms.tick_turn = (s.ms.tick_turn or 0) + math.abs(math.deg(step))
            s.ms.t.yaw_err = err - step
            prog.turned = (prog.turned or 0) + math.abs(math.deg(step))
            prog.assist_signed = (prog.assist_signed or 0) + math.deg(step)
        end
        return
    end
    local b = prog.bturn
    if b and math.abs(b.left) > 1e-4 then
        local step = b.rate * dt * 60
        if math.abs(step) > math.abs(b.left) then step = b.left end
        rotate_yaw(s, step)
        s.ms.tick_turn = (s.ms.tick_turn or 0) + math.abs(math.deg(step))
        b.left = b.left - step
        prog.turned = (prog.turned or 0) + math.abs(math.deg(step))
        prog.assist_signed = (prog.assist_signed or 0) + math.deg(step)
        s.ms.t.yaw_err = s.ms.t.yaw_err - step
    end
    local wins = D.turn[prog.mot]
    if not wins then return end
    if prog.seek and prog.seek.on and MS.SEEK_MOTS[prog.mot] then return end     -- 0.12.95: dive_seek faces him
    local layer = layer0(s)
    if not layer or ((layer:call("get_MotionBankID") << 12) | layer:call("get_MotionID")) ~= prog.mot then return end
    local fr = layer:call("get_Frame")
    for _, w in ipairs(wins) do
        if fr >= w[1] and fr <= w[2] then
            local err = s.ms.t.yaw_err + math.rad(w[4] or 0)
            local budget = math.rad(w[3]) / (w[2] - w[1]) * dt * 60
            local step = math.max(-budget, math.min(budget, err))
            if math.abs(step) > 1e-4 then
                rotate_yaw(s, step)
                s.ms.tick_turn = (s.ms.tick_turn or 0) + math.abs(math.deg(step))
                s.ms.t.yaw_err = err - step
                prog.turned = (prog.turned or 0) + math.abs(math.deg(step))
                prog.assist_signed = (prog.assist_signed or 0) + math.deg(step)
            end
            return
        end
    end
end

local set_body_pos          -- defined with the body-move helpers below
local wander_fix
local PCOND = {}
PCOND.T = function() return true end
-- 0.12.45 (user clip: after an attack he snapped to the standing pose): when a clip ran to its last frame the host's
-- cWait motion took over at once with no blend, before our idle crossfade. The last transition of a program (into a
-- finishing state) now fires cfg.end_lead frames early and the idle crossfades in while the attack is still moving.
-- 0.12.59 (review): ...but not when the brain is certain to start another attack straight after this one (a chained
-- phase: RotationHeatEndBite_Phase1 -> Phase2 -> HandPunch, TurnQuickTailAttack -> _Turn -> _Attack, RapidTailThrust
-- Phase1 -> Phase2, the dash -> triangle jump -> search -> approach chain...). There the early end cut 8 frames out of
-- every link and blended the next one in from idle; a chained phase now runs to its end and the next one blends
-- straight from its last pose. "Certain" = from the think state that asked for this attack, only always-true /
-- action-ended transitions lead to a state that asks for another attack (no lot, roll or other condition between).
local function next_is_chain(s)
    local st = s.ms.stack
    local f = st and st[#st]
    if not f or not f.data then return false end
    local state = f.data[f.sid]
    for _ = 1, 8 do
        if not state or not state.t then return false end
        local nxt
        for _, tr in ipairs(state.t) do
            local c = tr.c and tr.c[1]
            if c == "T" or c == "AE" then nxt = tr.to end
            break                                   -- only the first transition counts: a real condition comes first
        end
        if not nxt then return false end
        state = f.data[nxt]
        if not state or state.ref then return false end
        for _, a in ipairs(state.a or {}) do
            if a[1] == "Act" or a[1] == "Act05" then return true end
            if a[1] == "LotSet" or a[1] == "RndSet" then return false end
        end
    end
    return false
end
-- 0.12.60 (user: in the Fury ultimate he never jumped before the dive): Burst_Phase3's Init has "motion ended" ->
-- Phase01 (the dive) ahead of "true" -> Phase00 (the 11.9 m jump, 2,539-2,541). Init plays nothing, so motion_done
-- saw no motion and said "ended": every Burst_Phase3 went 2,538 -> 2,542 and dived from the ground (log). In these
-- programs that Init check waits for a motion of the program's own, so the jump plays.
local INIT_OWN_ME = { Burst_Phase3 = true }
PCOND.ME = function(s, prog)
    if not prog.mot and INIT_OWN_ME[prog.p.name] then
        local st = prog.p.st[prog.si]
        if st and st.n == "Init" then return false end
    end
    if prog.ending and prog.chain == nil then
        local ok, c = pcall(next_is_chain, s)
        prog.chain = ok and c or false
    end
    return motion_done(s, prog, (prog.ending and not prog.chain) and (env.cfg.end_lead or 8) or nil)
end
PCOND.No = function() return false end
-- EnemyMotionFsmTimerCheck (GasBreakDown's down loop): stay in the state for the action-tune time (8 s in Rise),
-- replaying the loop clip whenever it runs out. Up to 0.12.4 this read as "motion ended", so the topple got up after
-- one loop (about 3.8 s).
PCOND.Timer = function(s, prog, c)
    local secs = env.cfg.hf_topple_time or c[2] or 8.0
    -- timed on the program clock: a phase replayed after an interruption keeps its time
    if prog.timer_si ~= prog.si then prog.timer_si, prog.timer_t = prog.si, prog.age end
    if prog.age - prog.timer_t >= secs then return true end
    if prog.mot and prog.age_state - (prog.replayed or -99) > 6 and motion_done(s, prog) then
        prog.replayed = prog.age_state
        play(s, prog.mot, 0, 4)
        prog.looped, prog.last_frame, prog.seen_mot, prog.forced = false, 0, false, false
    end
    return false
end
-- Rise's EnemyGroundCheck (down line 1 m): the fall phase waits for the ground, not for its (short) clip.
-- Height above ground = body Y - CharacterBase.get_GroundHeight(). If that reading is unusable, fall back to
-- motion end. A fall pose is held at most 2.5 s.
local function ground_height(s)
    local ok, h = pcall(function()
        local gy = s.character:call("get_GroundHeight")
        local y = XF(s):call("get_Position").y
        return y - gy
    end)
    if ok and type(h) == "number" and h == h and h > -5 and h < 60 then return h end
end
PCOND.Ground = function(s, prog)
    local m = prog.mv
    if m and m.k == "spline" then return m.f >= m.n or prog.age_state > 150 end   -- our leap arc lands it
    -- Rise holds its 20-frame fall loop (2,382 / 2,441 / 2,62) until the ground check passes, and the check passes at
    -- once when the body is already low. get_GroundHeight gives nothing usable here, so the ground is taken as the
    -- height the body stood at when the attack started (prog.y0). Up to 0.11.7 the loop was held to its clip end,
    -- which froze the hanging pose in the air for 20 frames and then cut to the landing clip.
    local h = ground_height(s)
    local src = "game"
    local y = XF(s):call("get_Position").y
    if h == nil and prog.y0 then h, src = y - prog.y0, "start height" end
    if s.ms.ground_logs == nil then s.ms.ground_logs = 0 end
    if prog.age_state <= 1 and s.ms.ground_logs < 12 then
        s.ms.ground_logs = s.ms.ground_logs + 1
        log("moveset: landing check %s: %s above ground (%s)", prog.p.name, h and string.format("%.2f m", h) or "unknown", src)
    end
    if h == nil then return motion_done(s, prog) end
    local land = 0.6 * (env.cfg.scale or 1)
    if h <= land then return true end
    -- 0.12.48 (user clip: the backflip tail slam hung in the air for ~2 s beside a pillar): next to level geometry
    -- the game's character controller pushes the body back out of the wall every frame, which undid the transform
    -- fall below and left him hanging until the 150-frame cap. If the body hasn't come down since last tick, the
    -- fall goes through the controller (warp) instead; if even that doesn't move him for ~0.3 s he is resting on
    -- something, so he lands there.
    if prog.fall_y and y > prog.fall_y - 0.02 then prog.fall_stuck = (prog.fall_stuck or 0) + 1 else prog.fall_stuck = 0 end
    prog.fall_y = y
    local stuck = prog.fall_stuck or 0
    if stuck >= 3 and not prog.fall_warp then
        prog.fall_warp = true
        log("moveset: %s fall blocked %.2f m up (geometry?); falling through the controller", prog.p.name, h)
    end
    if prog.fall_warp and stuck >= 18 then
        log("moveset: %s still held %.2f m up after warping; landing where he is", prog.p.name, h)
        return true
    end
    -- 0.12.101 (user clip: the backflip slam hung ~2 s above the hunter; log "fall blocked 0.85 m up"): pushed back up
    -- every other tick (he was resting on the hunter's collision), so "stuck" never counted 18 in a row and the fall
    -- ran to the 150-frame cap. Now: if he has come down less than 0.1 m over the last 10 ticks, or 30 ticks have gone
    -- by since the fall had to go through the controller, he is resting on something and lands there.
    prog.fall_ys = prog.fall_ys or {}
    local ys = prog.fall_ys
    ys[#ys + 1] = y
    if prog.fall_warp then prog.fall_warp_n = (prog.fall_warp_n or 0) + 1 end
    if (#ys >= 10 and ys[#ys - 9] - y < 0.1) or (prog.fall_warp_n or 0) >= 30 then
        log("moveset: %s fall stalled %.2f m up (%s); landing where he is", prog.p.name, h,
            (#ys >= 10 and ys[#ys - 9] - y < 0.1) and string.format("%.2f m down in 10 ticks", ys[#ys - 9] - y) or "30 ticks through the controller")
        return true
    end
    -- still in the air: bring the body down (gravity, capped at the loop's own fall speed of ~0.6 m per frame)
    prog.fall_v = math.min(0.6, (prog.fall_v or 0.05) + 0.04)
    local o = XF(s):call("get_Position")
    local ny = math.max(y - prog.fall_v, y - (h - land * 0.5))
    pcall(set_body_pos, s, o.x, ny, o.z, prog.fall_warp and "warp" or "transform")
    return prog.age_state > 150
end
PCOND.Dir = function(s, prog, c)            -- Em089CheckMotionDirection: the side last chosen (0 left, 1 right)
    local left = s.ms.lr_left
    if left == nil then left = s.ms.t.angle < 0 end
    if c[2] == 0 then return left end
    return not left
end

-- Mirror check: for turning motions with no turn-to-target window, compare the body's measured yaw change with
-- the clip's own root yaw. A mirrored entry that turns the same way as its source means mirroring is not working.
local function body_yaw(s)
    local q = XF(s):call("get_Rotation")
    return math.deg(math.atan(2 * (q.w * q.y + q.x * q.z), 1 - 2 * (q.x * q.x + q.y * q.y)))
end
local function mirror_begin(s, prog)
    prog.mc = nil
    if not prog.mot or not D.root_yaw[prog.mot] or D.turn[prog.mot] then return end
    local y = body_yaw(s)
    prog.mc = { id = prog.mot, last = y, acc = 0, assist = prog.assist_signed or 0 }
end
local function mirror_track(s, prog)
    local mc = prog.mc
    if not mc then return end
    local y = body_yaw(s)
    mc.acc = mc.acc + ((y - mc.last + 180) % 360 - 180)
    mc.last = y
end
local function mirror_end(s, prog, completed)
    local mc = prog.mc
    prog.mc = nil
    if not mc or not completed then return end
    local got = mc.acc - ((prog.assist_signed or 0) - mc.assist)
    local want = D.root_yaw[mc.id]
    if math.abs(got) < 15 then return end
    local same = (got > 0) == (want > 0)
    local k = (D.mirrored[mc.id] and "mirrored" or "plain") .. (same and "_ok" or "_bad")
    local mcnt = s.ms.mirror
    mcnt[k] = (mcnt[k] or 0) + 1
    mcnt.n = (mcnt.n or 0) + 1
    if mcnt.n <= 12 or (k == "mirrored_bad" and mcnt[k] <= 3) then
        log("moveset: mirror check %d,%d%s: clip turns %+.0f deg, body turned %+.0f -> %s", mc.id >> 12, mc.id & 0xfff,
            D.mirrored[mc.id] and " (mirrored entry)" or "", want, got, same and "matches" or "OPPOSITE")
    end
end

-- ------------------------------------------------------------------ body moves
-- Rise moves the body in code during pounces and jump-cancels (EnemyDynDistMovToTgtAlongSpline,
-- EnemyDynamicDistPosAddToTarget): toward (hunter + offset), distance clamped, over N frames. Those clips carry
-- almost no root travel of their own, so without this Magnamalo hopped in place. Values: Rise action tune data.
local NULL_QUAT
function set_body_pos(s, x, y, z, mode)
    local cur = XF(s):call("get_Position")
    if cur and s.ms then
        s.ms.tick_move = (s.ms.tick_move or 0) + math.sqrt((x - cur.x) ^ 2 + (y - cur.y) ^ 2 + (z - cur.z) ^ 2)
    end
    if mode == "warp" then
        NULL_QUAT = NULL_QUAT or ValueType.new(sdk.find_type_definition("System.Nullable`1<via.Quaternion>"))
        s.character:call("warp(via.vec3, System.Nullable`1<via.Quaternion>, System.Boolean)", Vector3f.new(x, y, z), NULL_QUAT, false)
        return
    end
    local v = Vector3f.new(x, y, z)
    XF(s):call("set_Position(via.vec3)", v)
end

-- 0.12.93 (user: the Ruins of Wyveria quest asks for area 15, but he spawned in area 6 by the Remnant Grove camp):
-- the game places a monster from its own spawn data, and to the game he is the host (Doshaguma), which has no spot in
-- that area. Before the first fight, a locale quest's area is checked; if he isn't in it, he is warped to the game's
-- own monster move point for that area (app.cEnemyFieldInfoManager.getAreaMovePos) once the hunter is over 40 m
-- away. The out-of-combat hold keeps the host from walking him back.
local QUEST_AREA = { [2] = 15, [3] = 16, [4] = 15 }    -- FieldDef.STAGE: ST103 Oilwell, ST104 Iceshard, ST105 Ruins
-- 0.12.98 (user log, Ruins: "spawned in area 255 ... warped to its move point (-1, -1, -1)"): area_fix asked
-- getAreaMovePos(Int32) for 15, then 0.12.98 for the FieldDef.AREA_ID enum value (st105_15 = 95); both came back
-- (-1, -1, -1). 0.12.99: cEnemyFieldInfoManager keys its move points by its own area ID, (field << 8) | area
-- (AREAID_SHIFT_NUM_FIELD = 8, AREAID_SHIFT_NUM_AREA = 0, field = FieldDef.STAGE: Ruins area 15 = 1039). Tried in
-- order: getAreaMovePos(field, area), getAreaMovePos((field << 8) | area), getAreaMovePos(getAreaID(field, area)).
-- A point counts only if it isn't (-1, -1, -1) or the origin, and (when readable) getAreaNoNearPoint puts it in the
-- wanted area. If none works, the registered move points for the field are logged.
local function valid_pt(p)
    if not (p and p.x) then return false end
    if math.abs(p.x + 1) < 0.01 and math.abs(p.y + 1) < 0.01 and math.abs(p.z + 1) < 0.01 then return false end
    return (math.abs(p.x) + math.abs(p.y) + math.abs(p.z)) > 0.01
end
local function area_pos(stage, area)
    local em_mgr = sdk.get_managed_singleton("app.EnemyManager")
    local fim = em_mgr and em_mgr:call("get_FieldInfoManager")
    if not fim then return nil, "no field info manager" end
    local packed = (stage << 8) | area
    local tries = {
        { "getAreaMovePos(%d, %d)", function() return fim:call("getAreaMovePos(System.Int32, System.Int32)", stage, area) end, stage, area },
        { "getAreaMovePos(%d)", function() return fim:call("getAreaMovePos(System.Int32)", packed) end, packed },
        { "getAreaMovePos(getAreaID = %s)", function()
            local id = fim:call("getAreaID(System.Int32, System.Int32)", stage, area)
            return fim:call("getAreaMovePos(System.Int32)", id), id end },
    }
    local said = {}
    for _, t in ipairs(tries) do
        local ok, p, extra = pcall(t[2])
        local label = string.format(t[1], extra ~= nil and tostring(extra) or t[3], t[4])
        if ok and valid_pt(p) then
            local oka, an = pcall(function()
                return em_mgr:call("getAreaNoNearPoint(via.vec3, app.FieldDef.STAGE)", p, stage)
            end)
            if not (oka and type(an) == "number") or an == area then
                return p, label .. (oka and type(an) == "number" and string.format(", in area %d", an) or "")
            end
            said[#said + 1] = string.format("%s -> (%.0f, %.0f, %.0f) but that's area %s", label, p.x, p.y, p.z, tostring(an))
        else
            said[#said + 1] = string.format("%s -> %s", label, ok and (p and p.x and string.format("(%.0f, %.0f, %.0f)", p.x, p.y, p.z) or tostring(p)) or "error")
        end
    end
    -- nothing: list what the manager has for this field
    pcall(function()
        local d = fim:get_field("_AreaMovePointDict")
        local n = d and d:call("get_Count") or -1
        local keys = {}
        local en = d and d:call("GetEnumerator")
        while en and en:call("MoveNext") and #keys < 40 do
            local kv = en:call("get_Current")
            local k = kv and kv:get_field("key")
            if type(k) == "number" and (k >> 8) == stage then keys[#keys + 1] = tostring(k & 0xFF) end
        end
        said[#said + 1] = string.format("registered move points: %s in all; field %d has areas [%s]", tostring(n), stage,
            table.concat(keys, " "))
    end)
    return nil, table.concat(said, "; ")
end
local function area_fix(s)
    local ms = s.ms
    if ms.area_done or ms.fought or not ms.locale or not ms.stage then return end
    local want = QUEST_AREA[ms.stage]
    if not want then ms.area_done = true; return end
    local n = ms.tickn or 0
    if n < 20 or n % 15 ~= 0 then return end
    local okc, cur = pcall(function() return s.em:get_field("Area"):call("get_CurrentAreaNo") end)
    if not okc or type(cur) ~= "number" then
        ms.area_fails = (ms.area_fails or 0) + 1
        if ms.area_fails >= 20 then ms.area_done = true; log("moveset: his area can't be read (%s); left where he spawned", tostring(cur)) end
        return
    end
    if cur == want then
        ms.area_done = true
        log("moveset: in area %d, the quest's area%s", cur, ms.area_warped and " (after the warp)" or "")
        return
    end
    if ms.area_warped then
        -- the area module can take a moment to notice the warp: up to 12 checks (3 s) before giving up
        ms.area_after = (ms.area_after or 0) + 1
        if ms.area_after < 12 then return end
        ms.area_done = true
        log("moveset: still in area %d 3 s after the warp to area %d; left there", cur, want)
        return
    end
    if ms.t and ms.t.valid and (ms.t.dist or 0) < 40 then
        if not ms.area_wait_logged then ms.area_wait_logged = true; log("moveset: in area %d, not %d; waiting until the hunter is further away to move him", cur, want) end
        return
    end
    local p, why = area_pos(ms.stage, want)
    if not p then
        ms.area_done = true
        log("moveset: in area %d, not %d, and the game gave no point for it (%s); left where he spawned", cur, want, why)
        return
    end
    set_body_pos(s, p.x, p.y + 0.2, p.z, "warp")
    ms.area_warped = true
    ms.home = { x = p.x, z = p.z }
    log("moveset: spawned in area %d, the quest asks for %d: warped to its move point %s (%.0f, %.0f, %.0f)", cur, want, why, p.x, p.y, p.z)
end

-- 0.12.8: the overshoot fix. With the hunter standing right under him, the attack landed behind them (user clip).
-- During the wind-up he turns toward the hunter and slides back until they are cfg.bite_space metres from his
-- centre, in front. 0.12.18: the clip was BackBiteExplosion (the backstep, then the lunging bite that blows up at
-- frame 15 of the lunge), not the Large Breath, so the fix moved there (user). Wind-up = its backstep, the first clip.
-- BackBiteExplosion's backstep already has a Rise homing window (frames 1-42, keep 7 m, move up to 5 m); the
-- spacing is applied there (homing_tick) so the two don't pull against each other, and this only turns him.
local TURNFALL_MOTS = { [8553] = true, [8555] = true }   -- TurnFallAttack landing (2,361 / 2,363)
local STAB_MOTS = { [8330] = true, [8335] = true }      -- RapidTailThrust_Phase2 lunges (2,138 / 2,143)
local SPACED = { BackBiteExplosion = { upto = 42, cfg = "bite_space", def = 10.0, homing = true } }
local function breath_space(s, prog)
    local sp = SPACED[prog.p.name]
    if not sp or env.cfg.bite_spacing == false or (prog.played or 0) ~= 1 then return end
    if prog.age_state > sp.upto then
        if (prog.spaced or 0) > 0 and not prog.space_logged and not sp.homing then
            prog.space_logged = true
            log("moveset: %s backed off %.1f m to put the hunter %.1f m in front", prog.p.name, prog.spaced, s.ms.t.raw_dist or -1)
        end
        return
    end
    local t = s.ms.t
    local want = (env.cfg[sp.cfg] or sp.def) * (env.cfg.scale or 1)
    if not t.valid or not t.px or not t.raw_dist then return end
    -- face the hunter (up to 6 deg a frame), unless the backstep's own turn assist is already doing it
    if not prog.bturn then
        local turn = math.max(-math.rad(6), math.min(math.rad(6), t.yaw_err))
        if math.abs(turn) > 1e-3 then rotate_yaw(s, turn); t.yaw_err = t.yaw_err - turn end
    end
    if sp.homing then return end
    local need = want - t.raw_dist
    prog.spaced = prog.spaced or 0
    if need <= 0.05 or prog.spaced >= 6.0 then return end
    local step = math.min(0.25, need, 6.0 - prog.spaced)
    local o = XF(s):call("get_Position")
    local dx, dz = o.x - t.px, o.z - t.pz
    local l = math.sqrt(dx * dx + dz * dz)
    if l < 0.05 then return end
    pcall(set_body_pos, s, o.x + dx / l * step, o.y, o.z + dz / l * step, "transform")
    t.raw_dist = t.raw_dist + step
    prog.spaced = prog.spaced + step
end

local function plan_move(s, prog, st)
    local t = s.ms.t
    if not env.cfg.body_moves or not t.valid or not t.px then return end
    local tunes = prog.p.cat == "Attack" and D.tune and D.tune[prog.p.no]
    local tune = tunes and (tunes[prog.var or 1] or tunes[1])
    if not tune then return end
    local o = XF(s):call("get_Position")
    local sc = env.cfg.scale or 1
    local dx, dz = t.px - o.x, t.pz - o.z
    local dl = math.sqrt(dx * dx + dz * dz)
    if dl < 1e-3 then return end
    local fx, fz = dx / dl, dz / dl                       -- toward the hunter
    local lx, lz = fz, -fx                                -- its left (+x in Rise's offsets)
    local ofs = tune.ofs or { 0, 0, 0 }
    local gx = t.px + (lx * ofs[1] + fx * ofs[3]) * sc
    local gz = t.pz + (lz * ofs[1] + fz * ofs[3]) * sc
    local vx, vz = gx - o.x, gz - o.z
    local d = math.sqrt(vx * vx + vz * vz)
    if d > 1e-3 then vx, vz = vx / d, vz / d else vx, vz = fx, fz end
    local lo, hi = tune.min or 0, tune.max or d
    local want = math.max(lo, math.min(hi, d)) * (env.cfg.leap_reach or 1)
    local frames, h, ey = tune.frames or 50, 0, nil
    if st.mv.k == "spline" then
        local r = hi > lo and (math.max(lo, math.min(hi, d)) - lo) / (hi - lo) or 0
        frames = (tune.fmin or 50) + ((tune.fmax or 80) - (tune.fmin or 50)) * r
        h = math.max(2.5, math.min(10, want * 0.33)) * sc * (env.cfg.leap_height or 1)
        ey = (math.abs(t.py - o.y) < 6) and t.py or o.y
    end
    prog.mv = { k = st.mv.k, sx = o.x, sy = o.y, sz = o.z, ux = vx, uz = vz, d = want, n = frames, f = 0, h = h, ey = ey,
                mode = s.ms.move_mode or "transform", fails = 0, peak = 0 }
    log("moveset: %s %s %.1f m over %.0f frames%s", prog.p.name, st.mv.k == "spline" and "leap" or "jump",
        want, frames, h > 0 and string.format(", arc %.1f m", h) or "")
end

local function move_tick(s, prog, dt)
    local m = prog.mv
    if not m or m.f >= m.n then return end
    local st = prog.p.st[prog.si]
    -- advance by the motion's own frames when the same clip keeps playing, else by time
    local layer = layer0(s)
    local fr = layer and layer:call("get_Frame") or 0
    local adv = dt * 60
    if m.lmot == prog.mot and m.lfr and fr >= m.lfr and fr - m.lfr < 10 then adv = fr - m.lfr end
    m.lmot, m.lfr = prog.mot, fr
    if not (st and st.mv) then adv = math.max(adv, (m.n - m.f) / 6) end   -- landed early: finish quickly
    local tr = XF(s)
    local p = tr:call("get_Position")
    if m.lx and math.abs(p.x - m.lx) + math.abs(p.z - m.lz) > 1.5 then
        m.fails = m.fails + 1
        if m.fails == 3 and m.mode == "transform" then
            m.mode, s.ms.move_mode = "warp", "warp"
            log("moveset: body move was overridden by the game; switching to warp")
        end
    end
    m.f = math.min(m.n, m.f + adv)
    local u = m.f / m.n
    local x, z = m.sx + m.ux * m.d * u, m.sz + m.uz * m.d * u
    local y = p.y
    if m.ey then y = m.sy + (m.ey - m.sy) * u + m.h * 4 * u * (1 - u); m.peak = math.max(m.peak, y - m.sy) end
    pcall(set_body_pos, s, x, y, z, m.mode)
    m.lx, m.lz = x, z
    if m.f >= m.n then
        local q = tr:call("get_Position")
        log("moveset: %s move done: %.1f m planned, %.1f m covered, peak %.1f m (%s)", prog.p.name, m.d,
            math.sqrt((q.x - m.sx) ^ 2 + (q.z - m.sz) ^ 2), m.peak, m.mode)
    end
end

-- ------------------------------------------------------------------ attack homing (Rise distance homing)
-- Rise's EnemyDynamicHomingDistPosAddTrack moves the body during a window of the clip so that it ends the window
-- at a set spacing from the hunter (TargetPosOfsZ: 8 m for the paw punch, 11 m for the dash tail stab, 13 m for
-- the oval tail sweep, 18 m for the turn-jump before the turning tail thrust). That can mean backing off when the
-- hunter is closer than that. min/max bound the distance moved. The clip's own root travel inside the window is
-- part of the move, so only the rest is added. The tracks were converted to Wilds' native
-- PosAdjustTargetDynamic, but in play that did not move Magnamalo, so the window is run here.
-- 0.11.7: until 0.11.6 this only ever moved toward the hunter and pushed at least `min` toward them, so attacks
-- meant to keep spacing (tail stabs, oval sweep) arrived too close and overshot.
local homing_logs = 0
local function body_fwd(s)
    local q = XF(s):call("get_Rotation")
    local fx, fz = 2 * (q.x * q.z + q.w * q.y), 1 - 2 * (q.x * q.x + q.y * q.y)
    local l = math.sqrt(fx * fx + fz * fz)
    if l < 1e-6 then return 0, 1 end
    return fx / l, fz / l
end
-- The hellfire dive (TurnFallAttackDblJump_*_Burst): Rise's dive clip 2,542 drops ~12 m in 21 frames with no
-- forward travel of its own; its homing holds ~18 m spacing and the landing clip 2,544 then lunges 8 m in 10 frames
-- and slides to ~15 m. From where the double jump leaves him that dive is near vertical (0.11.11 clip). "Dive swoop"
-- adds a window to the rising second jump (2,545 / its mirror 2,546) that drifts him back by that many metres, so
-- the dive window has to close the gap on the way down: a diagonal swoop. 0 = Rise as is.
-- 0.12.60: Burst_Phase3's jump (2,539 start + 2,540 / 2,541 L/R leaves, root up 11.9 m) gets the same swoop window
local DIVE_PREP = { [(2 << 12) | 545] = true, [(2 << 12) | 546] = true,
                    [(2 << 12) | 539] = true, [(2 << 12) | 540] = true, [(2 << 12) | 541] = true }
local DIVE_CLIP, SLIDE_CLIP = (2 << 12) | 542, (2 << 12) | 544
local SEEK_BOOM, SEEK_SLIDE_STEER = 3, 20      -- 0.12.95 dive_seek: landing explosion frame; slide steering ends
-- 0.12.13: the landing clip 2,544's root runs ~10 m forward in its first 15 frames and on to 15 m by frame 60 (it
-- spins as it goes, so the root swings; this is the forward envelope, clip metres at clip frames). The user saw him
-- land, explode and stop, so the body is checked against it each tick and whatever the game did not move is added.
local SLIDE_CURVE = { { 0, 0 }, { 1, 0.69 }, { 2, 1.38 }, { 3, 2.06 }, { 4, 2.63 }, { 5, 3.23 }, { 6, 4.18 }, { 7, 5.26 },
    { 8, 6.2 }, { 9, 7.24 }, { 10, 8.14 }, { 11, 8.81 }, { 12, 9.34 }, { 13, 9.7 }, { 15, 9.96 }, { 30, 10.23 },
    { 35, 11.4 }, { 40, 12.68 }, { 44, 13.69 }, { 47, 14.03 }, { 56, 14.46 }, { 70, 14.86 }, { 90, 15.0 } }
local function slide_at(f)
    if f <= 0 then return 0 end
    for i = 2, #SLIDE_CURVE do
        local a, b = SLIDE_CURVE[i - 1], SLIDE_CURVE[i]
        if f <= b[1] then return a[2] + (b[2] - a[2]) * (f - a[1]) / (b[1] - a[1]) end
    end
    return SLIDE_CURVE[#SLIDE_CURVE][2]
end
local slide_logs = 0
local function slide_tick(s, prog, dt)
    if env.cfg.dive_slide == false then return end
    local layer = layer0(s)
    if not layer then return end
    local id = (layer:call("get_MotionBankID") << 12) | layer:call("get_MotionID")
    local sl = prog.slide
    if id ~= SLIDE_CLIP then
        if sl and not sl.logged then sl.fr = 999 end
        if not sl or sl.logged then return end
    end
    local fr = id == SLIDE_CLIP and layer:call("get_Frame") or (sl and sl.fr or 0)
    local o = XF(s):call("get_Position")
    if not sl then
        local fx, fz = body_fwd(s)
        sl = { x0 = o.x, z0 = o.z, fx = fx, fz = fz, added = 0 }
        prog.slide = sl
    end
    sl.fr = fr
    local sc = env.cfg.scale or 1
    local sk = prog.seek and prog.seek.on and prog.seek
    if sk and id == SLIDE_CLIP then
        -- 0.12.95 dive_seek: the seeker holds him on the hunter until the landing explosion (frame SEEK_BOOM); the
        -- slide starts from there and bends toward the hunter while they're ahead of him and over 3 m away
        if fr <= SEEK_BOOM then sl.x0, sl.z0, sl.went, sl.lx, sl.lz = o.x, o.z, 0, o.x, o.z; return end
        sl.went = (sl.went or 0) + (o.x - (sl.lx or o.x)) * sl.fx + (o.z - (sl.lz or o.z)) * sl.fz
        local t = s.ms.t
        if t and t.valid and t.px and fr <= SEEK_SLIDE_STEER then
            local dx, dz = t.px - o.x, t.pz - o.z
            local d = math.sqrt(dx * dx + dz * dz)
            if d > 3.0 and (dx * sl.fx + dz * sl.fz) / d > -0.2 then
                local want = math.atan(dx, dz)
                local cur = math.atan(sl.fx, sl.fz)
                local err = (want - cur + math.pi) % (2 * math.pi) - math.pi
                local budget = math.rad(env.cfg.dive_seek_turn or 540) * (dt or 1 / 60)
                local stepy = math.max(-budget, math.min(budget, err))
                local ny = cur + stepy
                sl.fx, sl.fz = math.sin(ny), math.cos(ny)
                pcall(rotate_yaw, s, stepy)
                sk.slide_turn = (sk.slide_turn or 0) + math.abs(math.deg(stepy))
            end
        end
        if fr <= 90 then
            local short = (slide_at(fr) - slide_at(SEEK_BOOM)) * sc * (env.cfg.dive_slide_scale or 1.0) - sl.went
            if short > 0.05 then
                local step = math.min(short, 1.5)
                pcall(set_body_pos, s, o.x + sl.fx * step, o.y, o.z + sl.fz * step, s.ms.move_mode or "transform")
                sl.added, sl.went = sl.added + step, sl.went + step
                o = { x = o.x + sl.fx * step, y = o.y, z = o.z + sl.fz * step }
            end
        end
        sl.lx, sl.lz = o.x, o.z
        if fr < 90 then return end
    end
    local went = sk and (sl.went or 0) or ((o.x - sl.x0) * sl.fx + (o.z - sl.z0) * sl.fz)
    if not sk and fr <= 90 and id == SLIDE_CLIP then
        local short = slide_at(fr) * sc * (env.cfg.dive_slide_scale or 1.0) - went
        if short > 0.05 then
            local step = math.min(short, 1.5)
            pcall(set_body_pos, s, o.x + sl.fx * step, o.y, o.z + sl.fz * step, s.ms.move_mode or "transform")
            sl.added = sl.added + step
            went = went + step
        end
    end
    if (fr >= 90 or id ~= SLIDE_CLIP) and not sl.logged then
        sl.logged = true
        if slide_logs < 20 then
            slide_logs = slide_logs + 1
            local t = s.ms.t
            local d = (t and t.valid and t.px) and math.sqrt((t.px - o.x) ^ 2 + (t.pz - o.z) ^ 2) or -1
            log("moveset: dive slide in %s: %.1f m forward (clip %.1f m), script added %.1f m; hunter %.1f m away%s",
                prog.p.name, went, slide_at(90) * sc, sl.added, d,
                sk and string.format(" (seeking slide, turned %.0f deg)", sk.slide_turn or 0) or "")
        end
    end
end
-- 0.12.95 (user: make both divebombs heat-seeking, so sprinting or rolling aside doesn't avoid them; i-frames,
-- guards and counters still work as before): from the first frame of the dive 2,542 through the fall 2,543 to the
-- landing explosion (OnibiExplosionB at Spine_00, frame 3 of the landing 2,544), Spine_00 is steered onto the hunter
-- every tick (cfg.dive_seek_gain of the gap per 60 Hz tick, up to cfg.dive_seek_speed m/s) and he faces them
-- (cfg.dive_seek_turn deg/s). Rise's dive spacing window and turn window stand down meanwhile. The landing slide then
-- bends toward the hunter (slide_tick). Only when the hunter is within cfg.dive_seek_range m at the start of the dive;
-- otherwise the dive is unchanged. Covers both TurnFallAttackDblJump_*_Burst and Burst_Phase3 (same three clips).
local SEEK_FALL = (2 << 12) | 543
MS.SEEK_MOTS = { [DIVE_CLIP] = true, [SEEK_FALL] = true, [SLIDE_CLIP] = true }
local seek_logs = 0
local function spine_xz(s, o)
    local tr = XF(s)
    local ok, j = pcall(tr.call, tr, "getJointByName(System.String)", "Spine_00")
    local p = ok and j and j:call("get_Position")
    if p then return p.x, p.z end
    return o.x, o.z
end
local function seek_tick(s, prog, dt)
    if env.cfg.dive_seek == false or not prog.mot or not MS.SEEK_MOTS[prog.mot] then return end
    local layer = layer0(s)
    if not layer then return end
    local id = (layer:call("get_MotionBankID") << 12) | layer:call("get_MotionID")
    if id ~= prog.mot then return end
    local fr = layer:call("get_Frame")
    local t = s.ms.t
    local o = XF(s):call("get_Position")
    local sk = prog.seek
    if not sk then
        if id ~= DIVE_CLIP then return end            -- arms on the dive's first tick only
        local d, dy = -1, 0
        if t.valid and t.px then d, dy = math.sqrt((t.px - o.x) ^ 2 + (t.pz - o.z) ^ 2), (t.py or o.y) - o.y end
        sk = { on = d >= 0 and d <= (env.cfg.dive_seek_range or 45.0) and math.abs(dy) <= 40.0, d0 = d, moved = 0 }
        prog.seek = sk
        if seek_logs < 20 then
            seek_logs = seek_logs + 1
            log("moveset: dive seek in %s: hunter %.1f m away, %.1f m %s -> %s", prog.p.name, d, math.abs(dy),
                dy >= 0 and "above" or "below", sk.on and "seeking" or "out of range, Rise dive")
        end
    end
    if not sk.on or sk.done then return end
    if not (t.valid and t.px) then return end
    local sx, sz = spine_xz(s, o)
    if id == SLIDE_CLIP and fr > SEEK_BOOM then
        sk.done = true
        if seek_logs < 40 then
            seek_logs = seek_logs + 1
            log("moveset: dive seek in %s: landing explosion %.1f m from the hunter (script steered %.1f m, turned %.0f deg)",
                prog.p.name, math.sqrt((t.px - sx) ^ 2 + (t.pz - sz) ^ 2), sk.moved, sk.turned or 0)
        end
        return
    end
    local k = 60 * (dt or 1 / 60)
    -- face the hunter
    local fx, fz = body_fwd(s)
    local err = (math.atan(t.px - o.x, t.pz - o.z) - math.atan(fx, fz) + math.pi) % (2 * math.pi) - math.pi
    if math.sqrt((t.px - o.x) ^ 2 + (t.pz - o.z) ^ 2) > 1.5 then
        local budget = math.rad(env.cfg.dive_seek_turn or 540) / 60 * k
        local stepy = math.max(-budget, math.min(budget, err))
        if math.abs(stepy) > 1e-4 then
            rotate_yaw(s, stepy)
            s.ms.tick_turn = (s.ms.tick_turn or 0) + math.abs(math.deg(stepy))
            t.yaw_err = err - stepy
            sk.turned = (sk.turned or 0) + math.abs(math.deg(stepy))
        end
    end
    -- put the spine (where the landing explosion goes off) on the hunter
    local ex, ez = t.px - sx, t.pz - sz
    local e = math.sqrt(ex * ex + ez * ez)
    if e > 0.05 then
        local gain = 1 - (1 - (env.cfg.dive_seek_gain or 0.3)) ^ k
        local step = math.min(e * gain, (env.cfg.dive_seek_speed or 70.0) / 60 * k)
        pcall(set_body_pos, s, o.x + ex / e * step, o.y, o.z + ez / e * step, s.ms.move_mode or "transform")
        sk.moved = sk.moved + step
    end
end
MS.seek_tick = seek_tick
local function dive_windows(mot)
    local sw = env.cfg.dive_swoop or 0
    if not DIVE_PREP[mot] or sw <= 0 then return nil end
    -- {start, end, min, max, ofs_x, ofs_z, clip_dx, clip_dz}: Rise's dive spacing is 20 (2,542 ofs_z -20)
    return { { 8.0, 50.0, 0.0, sw + 3.0, 0.0, -(20.0 + sw), 0.0, 0.5 } }
end
local function homing_tick(s, prog, dt)
    if not env.cfg.lua_homing or not prog.mot then return end
    local wins = (D.homing and D.homing[prog.mot]) or dive_windows(prog.mot)
    if not wins then return end
    if prog.seek and prog.seek.on and MS.SEEK_MOTS[prog.mot] then return end     -- 0.12.95: dive_seek steers instead
    if prog.mot == DIVE_CLIP and env.cfg.dive_space and env.cfg.dive_space > 0 then
        -- 0.12.13: Rise keeps 20 m on the dive and the landing slide carries him ~15 m; here that left him short
        -- of the hunter, so the dive lands dive_space metres out and the slide runs through the hunter
        local w = wins[1]
        wins = { { w[1], w[2], w[3], math.max(w[4], 30.0), w[5], -env.cfg.dive_space, w[7], w[8] } }
    end
    if TURNFALL_MOTS[prog.mot] and (env.cfg.turnfall_reach or 7.0) > 2.0 then
        -- 0.12.37 (user: the falling tail slam missed twice): Rise lets this landing close only 2 m, but our AI starts
        -- it from 10-12 m (log), so it landed ~10 m short; it may now close up to cfg.turnfall_reach m
        local nw = {}
        for i, w in ipairs(wins) do nw[i] = { w[1], w[2], w[3], math.max(w[4], env.cfg.turnfall_reach or 7.0), w[5], w[6], w[7], w[8] } end
        wins = nw
    end
    if STAB_MOTS[prog.mot] and env.cfg.stab_space and env.cfg.stab_space > 0 then
        -- 0.12.27 (user: the dashing tail stab tracked badly): Rise has two spacings on this lunge, -11 by default and
        -- -6 under one of its motion-sequence filters; our port only had the -11, which stopped him 8.9 m short and the
        -- stab fell short. Stop cfg.stab_space metres from the hunter instead (Rise's -6 at our size by default)
        local keep = env.cfg.stab_space / ((env.cfg.scale or 1) * (env.cfg.homing_extra or 1))
        local nw = {}
        for i, w in ipairs(wins) do nw[i] = { w[1], w[2], w[3], math.max(w[4], 30.0), w[5], -keep, w[7], w[8] } end
        wins = nw
    end
    local sp = SPACED[prog.p.name]
    if sp and sp.homing and env.cfg.bite_spacing ~= false and (prog.played or 0) == 1 then
        -- 0.12.18 overshoot fix: keep cfg.bite_space (x size) instead of Rise's spacing, and allow the longer move
        local keep = (env.cfg[sp.cfg] or sp.def) / (env.cfg.homing_extra or 1)
        local nw = {}
        for i, w in ipairs(wins) do nw[i] = { w[1], w[2], w[3], math.max(w[4], 10.0), w[5], -math.max(-w[6], keep), w[7], w[8] } end
        wins = nw
    end
    local layer = layer0(s)
    if not layer then return end
    if ((layer:call("get_MotionBankID") << 12) | layer:call("get_MotionID")) ~= prog.mot then return end
    local fr = layer:call("get_Frame")
    local h = prog.hw
    if not h or h.mot ~= prog.mot then h = { mot = prog.mot, used = {}, last = fr, logged = {}, d0 = {}, p0 = {}, minf = {}, dir = {} }; prog.hw = h end
    local prev = h.last
    h.last = fr
    if fr < prev then return end
    local t = s.ms.t
    if not t.valid or not t.px then return end
    local sc = (env.cfg.scale or 1) * (env.cfg.homing_extra or 1)
    for i, w in ipairs(wins) do
        local a, b = math.max(prev, w[1]), math.min(fr, w[2])
        if b > a then
            local o = XF(s):call("get_Position")
            local dx, dz = t.px - o.x, t.pz - o.z
            local d = math.sqrt(dx * dx + dz * dz)
            if d > 0.05 then
                local fx, fz = dx / d, dz / d          -- toward the hunter
                local lx, lz = fz, -fx                  -- its left (+x in Rise's offsets)
                local gx = t.px + (lx * w[5] + fx * w[6]) * sc
                local gz = t.pz + (lz * w[5] + fz * w[6]) * sc
                if STAB_MOTS[prog.mot] and env.cfg.stab_aim_tail == true then      -- 0.12.32: off (user: overshot the other way)
                    -- 0.12.30 (user clip: the dashing tail stab passed beside the hunter, 1.2-2.3 m off in every log):
                    -- the stab is the tail tip, which this lunge carries off to one side of the body, so slide the body
                    -- sideways until the tip is on the line to the hunter, not the body's centre
                    local tr = XF(s)
                    local okj, j = pcall(tr.call, tr, "getJointByName(System.String)", "Tail_05")
                    if okj and j then
                        local tp = j:call("get_Position")
                        local lat = (tp.x - o.x) * lx + (tp.z - o.z) * lz
                        lat = math.max(-5, math.min(5, lat))
                        gx, gz = gx - lx * lat, gz - lz * lat
                        h.tail_lat = lat
                    end
                end
                -- clip travel still to come in this window (clip space +z forward, +x left), in world space
                local span = math.max(1, w[2] - w[1])
                local rest = math.max(0, (w[2] - a) / span)
                local bx, bz = body_fwd(s)
                local blx, blz = bz, -bx
                local tx = (bx * (w[8] or 0) + blx * (w[7] or 0)) * rest * (env.cfg.scale or 1)
                local tz = (bz * (w[8] or 0) + blz * (w[7] or 0)) * rest * (env.cfg.scale or 1)
                local vx, vz = gx - o.x - tx, gz - o.z - tz
                local dv = math.sqrt(vx * vx + vz * vz)
                if not h.d0[i] then
                    h.d0[i], h.p0[i] = d, { x = o.x, z = o.z }
                    -- Rise moves at least `min`; only enforce it when there is a real distance to cover
                    h.minf[i] = (dv > 0.5 and dv < w[3]) and (w[3] / dv) or 1
                    h.dir[i] = (vx * fx + vz * fz) >= 0 and "in" or "back"
                end
                local used = h.used[i] or 0
                local left = math.max(0, w[4] - used)
                local want = math.min(dv * h.minf[i], left)
                if h.dir[i] == "back" and env.cfg.homing_back == false then want = 0 end
                local step = want * (b - a) / math.max(1, w[2] - a)
                if step > 0.001 and dv > 1e-4 then
                    pcall(set_body_pos, s, o.x + vx / dv * step, o.y, o.z + vz / dv * step, s.ms.move_mode or "transform")
                    h.used[i] = used + step
                end
            end
        end
        if fr >= w[2] and not h.logged[i] and h.d0[i] then
            h.logged[i] = true
            if homing_logs < 30 then
                homing_logs = homing_logs + 1
                local q = XF(s):call("get_Position")
                local moved = math.sqrt((q.x - h.p0[i].x) ^ 2 + (q.z - h.p0[i].z) ^ 2)
                local now = math.sqrt((t.px - q.x) ^ 2 + (t.pz - q.z) ^ 2)
                log("homing: %s %s %.1f m (body moved %.1f m with the clip); hunter %.1f -> %.1f m, Rise spacing %.1f m, max %.0f m%s",
                    prog.p.name, h.dir[i] == "back" and "backed off" or "closed in", h.used[i] or 0, moved, h.d0[i], now, -w[6] * sc, w[4],
                    h.tail_lat and string.format("; tail tip %.1f m to the side, corrected", h.tail_lat) or "")
            end
        end
    end
end

-- Jump detector: any single tick in which the body moves > 1.5 m or turns > 25 deg is logged with the attack,
-- motion and frame and how much of it this script applied (homing/leap moves, turn assist). The rest came from
-- the animation's root motion or the game.
local jump_logs = 0
local function jump_check(s, prog)
    local tr = XF(s)
    local p = tr:call("get_Position")
    local fx, fz = body_fwd(s)
    local yaw = math.deg(math.atan(fx, fz))
    local last = s.ms.jlast
    s.ms.jlast = { x = p.x, y = p.y, z = p.z, yaw = yaw, tick = s.ms.tickn or 0 }
    local mv, tn = s.ms.tick_move or 0, s.ms.tick_turn or 0
    s.ms.tick_move, s.ms.tick_turn = 0, 0
    -- 0.12.80: only against the previous tick (the sample is taken in the brain's own programs only, so after a host
    -- action such as NaviDash or the mount it was seconds old: the 24 m / 52 m "jumps" in the 0.12.78 log)
    if not last or jump_logs >= 40 or (s.ms.tickn or 0) - (last.tick or -9) > 1 then return end
    local dist = math.sqrt((p.x - last.x) ^ 2 + (p.y - last.y) ^ 2 + (p.z - last.z) ^ 2)
    local dyaw = math.abs((yaw - last.yaw + 180) % 360 - 180)
    -- report what this script did not do itself (root motion, the game), or anything very large
    if dist - mv > 1.2 or dyaw - tn > 20 or dist > 4 or dyaw > 45 then
        jump_logs = jump_logs + 1
        local layer = layer0(s)
        log("jump: %s moved %.1f m / turned %.0f deg in one tick at motion %s frame %.1f (script: move %.1f m, turn %.0f deg)",
            prog and prog.p.name or tostring(s.action), dist, dyaw,
            layer and string.format("%d,%d", layer:call("get_MotionBankID"), layer:call("get_MotionID")) or "?",
            layer and layer:call("get_Frame") or -1, mv, tn)
    end
end

local function enter_state(s, prog)
    local st = prog.p.st[prog.si]
    if prog.mc then mirror_end(s, prog, prog.mc_done) end
    prog.mc_done = false
    prog.age_state, prog.looped, prog.last_frame, prog.seq, prog.replayed = 0, false, 0, 1, nil
    prog.mot, prog.ef, prog.seen_mot, prog.forced = nil, nil, false, false
    prog.bturn = nil
    if st.mv and (st.mv.init or not prog.mv) then pcall(plan_move, s, prog, st) end
    if st.p then
        local id = resolve(s, st, 1)
        if id then
            -- the first motion of an attack cross-fades from whatever was playing; Rise's later phases continue
            -- the same movement (often clips of 7-10 frames), so they get only a short blend
            local ip = st.p.ip
            if not ip and (prog.played or 0) > 0 then
                ip = math.min(env.cfg.phase_blend or 2, math.max(0, (D.end_frame[id] or 30) / 3))
            end
            if (prog.played or 0) == 0 then
                -- 0.12.80: where each attack's first motion blends from (if the idle snap persists, this says which)
                local layer = layer0(s)
                local src = layer and string.format("%d,%d", layer:call("get_MotionBankID"), layer:call("get_MotionID")) or "?"
                local since = (s.ms.tickn or 0) - (s.ms.play_tick or -999)
                local from = s.ms.idle_from or (s.ms.play_id == IDLE and string.format("idle (cross-fade started %d ticks ago)", since))
                    or string.format("%s (played %d ticks ago)", s.ms.play_id and string.format("%d,%d", s.ms.play_id >> 12, s.ms.play_id & 0xfff) or "host motion", since)
                log("blend: %s starts %d,%d over %d frames from %s; layer on %s", prog.p.name, id >> 12, id & 0xfff,
                    math.floor(ip or env.cfg.blend), from, src)
                s.ms.idle_from = nil
            end
            play(s, id, st.p.sf, ip)
            -- a jump-cancel moves only during its one clip: fit the move inside it
            if prog.mv and prog.mv.k == "dyn" and prog.mv.f == 0 then
                local len = D.mot_end[id] or D.end_frame[id]
                if len and len > 6 then prog.mv.n = math.min(prog.mv.n, len - 3) end
            end
            prog.mot, prog.ef = id, st.p.ef
            prog.played = (prog.played or 0) + 1
            mirror_begin(s, prog)
            -- Rise aims these by blending a 0-degree leaf with a turning one (90/180) by the target angle. We
            -- play the nearer leaf, so turn the rest of the way ourselves over the clip.
            prog.bturn = nil
            if s.ms.picked_blend and env.cfg.turn_assist and s.ms.t.valid then
                local resid = math.deg(s.ms.t.yaw_err) - (D.root_yaw[id] or 0)
                resid = (resid + 180) % 360 - 180
                if math.abs(resid) > 3 then
                    local frames = math.max(10, (D.end_frame[id] or 30) * 0.9)
                    prog.bturn = { left = math.rad(resid), rate = math.rad(resid) / frames }
                end
            end
        end
    end
end

local function program_end(s, why)
    local prog = s.ms.prog
    if not prog then return end
    if prog.mc then pcall(mirror_end, s, prog, prog.mc_done and why == "end") end
    s.ms.prog = nil
    if prog.frame then prog.frame.act_done = true end
    s.ms.done_count = (s.ms.done_count or 0) + 1
    local label = string.format("%s %d %s", prog.p.cat, prog.p.no, prog.p.name)
    if why == "end" then
        -- OnibiExpand / anger roar: Rise OnibiPartsStatus 1 = on, 2 = off (0.11.x had them swapped). Applied at the
        -- motion's Em089_ApplyOnibiPartsActivationTrack frame when it has one, else here.
        if prog.parts and not prog.parts_applied then prog.parts_applied = true; HF.apply_parts(s, prog.parts, prog.p.name) end
        -- 0.12.3: only the hellfire attacks spend a coat (HeatEnd*, Burst*, *Explosion, the Onibi throws); up to
        -- 0.12.2 any attack picked under a "part is clad" branch did, so coats flickered on and off every few attacks
        local nm = prog.p.name or ""
        if (nm:find("HeatEnd") or nm:find("Burst") or nm:find("Explosion") or nm:find("_Onibi")) and not nm:find("CNX") then
            for k in pairs(prog.consume or {}) do HF.consume(s, k, prog.p.name) end
        end
    end
    pcall(HF.program_ended, s, prog, why)
    table.insert(s.ms.recent, 1, label .. (why == "end" and "" or (" (" .. why .. ")")))
    if #s.ms.recent > 10 then table.remove(s.ms.recent) end
    log("moveset: %s finished: %s after %.1f s%s", label, why, now(s) - prog.t0,
        (prog.turned or 0) > 1 and string.format(" (turn assist %.0f deg)", prog.turned) or "")
    s.ms.idle_pending = true
    if why == "end" and prog.chain then
        -- a chained phase follows this tick and blends from this pose (0.12.59); idle_pending stays as a fallback
    elseif why == "end" and s.action == env.cfg.donor and env.cfg.end_lead ~= 0 then
        -- 0.12.59 (review): the early end skips the clip's last frames, and with them any sound or hellfire shell keyed
        -- there (135 sound cues sit in those frames: landing thuds, footfalls, roars' tails). Remember where the clip
        -- was cut; the sound and shell ticks keep its clock running to its end and fire what they would have.
        local layer = layer0(s)
        if layer and prog.mot then
            local okf, fr = pcall(layer.call, layer, "get_Frame")
            local endf = D.mot_end[prog.mot] or D.end_frame[prog.mot]
            if okf and type(fr) == "number" and endf and endf > fr then
                s.ms.tail = { key = prog.mot, f = fr, endf = endf, t = (env.clock and env.clock() or os.clock()) }
            end
        end
        -- crossfade into combat idle now, while the attack's last frames still play (see PCOND.ME)
        want_idle(s, math.max(10, env.cfg.end_lead or 8) + 4); s.ms.idle_pending = false
    end
end

-- Attacks whose whole point is hellfire projectiles, which are not in the game yet (no shells).
local SHELL_ONLY = { Attack = { [84] = true, [85] = true } }

local function program_start(s, cat, no, frame, parts, consume, var, fh)
    if env.cfg.skip_shells and SHELL_ONLY[cat] and SHELL_ONLY[cat][no] then
        log("moveset: skipped %s %d (hellfire projectiles not in yet)", cat, no)
        if frame then frame.act_done = true end
        return
    end
    if cat == "Normal" and no == 7 and env.cfg.combat_search_growl ~= false then
        -- 0.12.38 (user): the in-combat look-around (CombatSearch, 4,5) is swapped for the short growl (ShortThreat)
        no = 5
    end
    local idx = D.index[cat] and D.index[cat][no]
    local p = idx and D.prog[idx]
    if not p then log("moveset: no program for %s %d", cat, no); if frame then frame.act_done = true end; return end
    local host = (cat == "Move") and HOST_MOVE[no]
    local y0 = XF(s):call("get_Position").y
    s.ms.idle_from = s.ms.idle_defer and "the last attack's pose (idle skipped)" or nil
    s.ms.idle_defer = nil
    s.ms.prog = { p = p, si = p.s0, entered = false, t0 = now(s), frame = frame, host = host, age = 0, age_state = 0,
                  parts = parts, consume = consume, turned = 0, var = var, y0 = y0, fh = fh,
                  force = (cat == "Damage") }        -- the hellfire topple holds through hits
    if cat == "Damage" then
        -- a reaction starts from its first phase (the Init state's "motion ended" branch is for chained phases)
        for i, st in ipairs(p.st) do if st.n == "Phase00" then s.ms.prog.si = i end end
    end
    pcall(HF.program_started, s, cat, no)
    if env.attack_started then env.attack_started(s, p) end     -- 0.12.104: the grab warning sound
    s.ms.hub_acted = true
    s.ms.started = (s.ms.started or 0) + 1
    log("moveset: %s %d %s (dist %.1f, angle %.0f)", cat, no, p.name, s.ms.t.dist or -1, s.ms.t.angle or 0)
    if host then request(s, host) end
end

-- 0.12.102 (user clip: chasing, he ran off to the side along a wall, then curved toward the hunter and got stuck on
-- the wall; log: NaviDash started with the hunter at 89-94 deg to his side): the host's cDash follows the game's
-- navigation with a wide turning circle, so it set off the way he was facing. While the chase run plays, he is turned
-- straight at the hunter (cfg.chase_turn, 360 deg/s), so he lines up within ~0.25 s and runs in a straight line.
local function chase_steer(s, prog, dt)
    if env.cfg.chase_steer == false then return end
    local t = s.ms.t
    if not (t.valid and t.px) then return end
    local o = XF(s):call("get_Position")
    local fx, fz = body_fwd(s)
    local err = (math.atan(t.px - o.x, t.pz - o.z) - math.atan(fx, fz) + math.pi) % (2 * math.pi) - math.pi
    if math.abs(err) < math.rad(3) then return end
    local budget = math.rad(env.cfg.chase_turn or 360) * (dt or 1 / 60)
    local step = math.max(-budget, math.min(budget, err))
    rotate_yaw(s, step)
    prog.turned = (prog.turned or 0) + math.abs(math.deg(step))
    if not prog.chase_said then
        prog.chase_said = true
        log("moveset: chase run: hunter at %.0f deg, turning onto them", math.deg(err))
    end
end
-- 0.12.102: a chase run that is stuck on a wall (moved < 0.75 m in the last 0.75 s) ends, so the next move is picked
local function chase_stalled(s, prog)
    local o = XF(s):call("get_Position")
    local h = prog.chase_hist or {}
    prog.chase_hist = h
    h[#h + 1] = { prog.age, o.x, o.z }
    while #h > 2 and h[2][1] <= prog.age - 0.75 do table.remove(h, 1) end
    local a = h[1]
    if prog.age < 1.0 or prog.age - a[1] < 0.7 then return false end
    return (o.x - a[2]) ^ 2 + (o.z - a[3]) ^ 2 < 0.75 * 0.75
end

local function program_tick(s, dt)
    local prog = s.ms.prog
    prog.age = prog.age + dt
    if prog.host then
        -- host navigation (NaviDash): run until close enough, then hand back
        local cur = s.action
        if cur == prog.host then
            pcall(chase_steer, s, prog, dt)
            local ok, st = pcall(chase_stalled, s, prog)
            if ok and st then program_end(s, "stalled"); return end
        end
        if s.ms.t.valid and s.ms.t.dist < D.ranges[2] * env.cfg.range_scale then program_end(s, "end"); return end
        if prog.age > 4.0 then program_end(s, "end"); return end
        if cur ~= prog.host and prog.age > 0.5 then
            if not request(s, prog.host) then program_end(s, "host refused"); return end
        end
        return
    end
    if s.action ~= env.cfg.donor then
        prog.off_since = prog.off_since or prog.age
        if prog.age - prog.off_since > (prog.force and 2.0 or 0.75) then program_end(s, "no donor"); return end
        if (not prog.asked or prog.age - prog.asked > 0.2) and (prog.force or MS.ordinary(s, s.action)) then
            prog.asked = prog.age; request(s, env.cfg.donor)
        end
        return
    end
    prog.off_since = nil
    local steps = 0
    while steps < 12 do
        steps = steps + 1
        local st = prog.p.st[prog.si]
        if not st then program_end(s, "lost state"); return end
        if not prog.entered then prog.entered = true; enter_state(s, prog) end
        prog.age_state = prog.age_state + (steps == 1 and dt * 60 or 0)
        verify_play(s, prog)
        if steps == 1 then
            local okh, errh = pcall(homing_tick, s, prog, dt)
            if not okh and not s.ms.hom_err then s.ms.hom_err = true; log("moveset: homing failed: %s", tostring(errh)) end
            local okk, errk = pcall(seek_tick, s, prog, dt)
            if not okk and not s.ms.seek_err then s.ms.seek_err = true; log("moveset: dive seek failed: %s", tostring(errk)) end
            local okm, errm = pcall(move_tick, s, prog, dt)
            if not okm and not s.ms.move_err then s.ms.move_err = true; log("moveset: body move failed: %s", tostring(errm)) end
            turn_assist(s, prog, dt)
            local oks, errs = pcall(slide_tick, s, prog, dt)
            if not oks and not s.ms.slide_err then s.ms.slide_err = true; log("moveset: dive slide failed: %s", tostring(errs)) end
            local okb, errb = pcall(breath_space, s, prog)
            if not okb and not s.ms.breath_err then s.ms.breath_err = true; log("moveset: overshoot spacing failed: %s", tostring(errb)) end
            pcall(jump_check, s, prog)
            pcall(mirror_track, s, prog)
            if prog.mc and prog.mot and not prog.mc_done and motion_done(s, prog) then prog.mc_done = true end
        end
        if st.p and st.p.k == "seq" and prog.mot and motion_done(s, prog) and prog.seq < #st.p.v then
            prog.seq = prog.seq + 1
            local id = resolve(s, st, prog.seq)
            prog.looped, prog.last_frame, prog.seen_mot, prog.forced = false, 0, false, false
            if id then play(s, id); prog.mot = id end
            return
        end
        if st.fin then program_end(s, "end"); return end
        if not st.t then program_end(s, "end"); return end
        local moved = false
        for _, tr in ipairs(st.t) do
            local fn = PCOND[tr[2][1]] or PCOND.ME
            local dst = prog.p.st[tr[1]]
            prog.ending = dst ~= nil and (dst.fin or not dst.t) and not (dst.p and dst.p.k)
            if fn(s, prog, tr[2]) then prog.si, prog.entered, moved = tr[1], false, true; break end
        end
        if not moved then
            if prog.age_state > 60 * 12 then program_end(s, "state timeout"); end
            return
        end
    end
end

-- ------------------------------------------------------------------ donor hold
-- 0.12.90: the loop timers of the donor action are found once per action object (it walked every component and
-- named its type every tick), then stopped each tick through cached methods
local function hold_donor(s)
    local a = F.of(s, "character").call("getCurrentAction")
    if not a then return end
    local addr = a:get_address()
    local hc = s._donor_timers
    if hc and hc.addr == addr then
        for _, h in ipairs(hc.list) do
            if not pcall(h.call, "requestTimerStop") then pcall(h.call, "resetTimer") end
        end
        return
    end
    hc = { addr = addr, list = {} }
    s._donor_timers = hc
    if short_name(a) ~= env.cfg.donor then return end
    local arr = a:get_field("_ActionComponentArray")
    local list = arr and arr:get_field("_ElementList")
    if not list then return end
    local okc, n = pcall(list.call, list, "get_Count")
    if not okc then n = list:get_size() end
    for i = 0, n - 1 do
        local oke, e = pcall(list.call, list, "get_Item", i)
        if not oke then e = list:get_element(i) end
        local c = e and e:get_field("Data")
        local n = c and c:get_type_definition():get_full_name()
        if n and n:find("acLoopTime") then
            hc.list[#hc.list + 1] = F.bind(c)
            if not pcall(c.call, c, "requestTimerStop") then c:call("resetTimer") end
        end
    end
end

-- ------------------------------------------------------------------ per-actor
local function init(s)
    s.ms = { clock = 0, stack = {}, timers = {}, counters = {}, hist = {}, t = {}, recent = {},
             active = false, gap = 0, stance = 0, parts = {}, mirror = {}, combat_since = nil, out_since = nil }
end

-- An "ordinary" host action is one from the donor's category that is not a terrain move: walking, turning,
-- idling, the host's own attacks. Anything else (damage, death, traps, ...) is a reaction we must not cancel.
function MS.ordinary(s, name)
    if not name or ALLOW[name] or LET_FINISH[name] or is_reaction(name) then return false end
    local ids = action_table(s)
    local donor, hit = ids[env.cfg.donor], ids[name]
    return (donor and hit and hit[1] == donor[1]) and true or false
end

-- Out of combat, Doshaguma's walk AI steers Magnamalo's walk clips and sometimes marches him into a wall
-- (cWalk for 15+ s without getting anywhere). If he is walking but has covered < 1 m in 2 s, turn him back toward
-- the spot he spawned at (the arena middle) over about a second.
local wander_logs = 0
function wander_fix(s, dt)
    local ms = s.ms
    local p = XF(s):call("get_Position")
    ms.home = ms.home or { x = p.x, z = p.z }
    if s.action ~= "cWalk" and s.action ~= "cDash" then ms.wf = nil; return end
    local w = ms.wf
    local t = now(s)
    if not w then ms.wf = { t = t, x = p.x, z = p.z }; return end
    if w.turn then
        local step = math.max(-math.rad(4), math.min(math.rad(4), w.turn))
        rotate_yaw(s, step)
        w.turn = w.turn - step
        if math.abs(w.turn) < 1e-3 then ms.wf = { t = t, x = p.x, z = p.z } end
        return
    end
    if t - w.t < 2.0 then return end
    local moved = math.sqrt((p.x - w.x) ^ 2 + (p.z - w.z) ^ 2)
    if moved >= 1.0 then ms.wf = { t = t, x = p.x, z = p.z }; return end
    local hx, hz = ms.home.x - p.x, ms.home.z - p.z
    local fx, fz = body_fwd(s)
    local want = math.atan(hx, hz) - math.atan(fx, fz)
    want = (want + math.pi) % (2 * math.pi) - math.pi
    if math.abs(want) < math.rad(20) then want = (want >= 0 and 1 or -1) * math.rad(90) end   -- home is straight through the wall
    w.turn = want
    if wander_logs < 10 then
        wander_logs = wander_logs + 1
        log("wander: %s moved %.1f m in 2 s (stuck); turning %.0f deg toward the arena middle", s.action, moved, math.deg(want))
    end
end

-- 0.12.79 (user log: mounted, the brain went off - the game takes him out of combat while ridden - so nothing asked
-- for the ride thrashes and the host's AI ran him in a straight line in cDash): the ride hold runs before the
-- brain's on/off check, whenever a hunter rides him
local function ride_hold_tick(s, ms)
    local cur = s.action
    if ms.prog then program_end(s, "mounted"); brain_reset(s, "mounted") end
    -- 0.12.76: once a second, how far the hunter is from the two seat joints (does the rider move with him?)
    if now(s) - (ms.ride_dbg or -9) >= 1.0 and ms.t.valid then
        ms.ride_dbg = now(s)
        local tr = XF(s)
        local function d(jn)
            local ok, j = pcall(tr.call, tr, "getJointByName(System.String)", jn)
            if not ok or not j then return "?" end
            local p = j:call("get_Position")
            return string.format("%.2f m (dy %+.2f)", math.sqrt((p.x - ms.t.px) ^ 2 + (p.y - ms.t.py) ^ 2 + (p.z - ms.t.pz) ^ 2), ms.t.py - p.y)
        end
        log("mount: rider %s from Head_00, %s from Spine_01 (%s, motion %s,%s)", d("Head_00"), d("Spine_01"),
            tostring(cur), tostring(s.bank), tostring(s.mid))
    end
    ms.interrupt, ms.queue, ms.want, ms.stack = nil, nil, nil, {}
    local rd = ms.ride_st
    if not rd then
        rd = { seat = nil, seat_t = now(s), cur = nil, cur_t = now(s), rammed = false, seat_chk = -9 }
        ms.ride_st = rd
    end
    if cur ~= rd.cur then rd.cur, rd.cur_t, rd.flinch_done = cur, now(s), false end
    local in_cur = now(s) - rd.cur_t
    -- which seat the rider is on: nearer the head joint or the back (Spine_01) joint, checked 4 times a second
    if now(s) - rd.seat_chk >= 0.25 and ms.t.valid then
        rd.seat_chk = now(s)
        local tr = XF(s)
        local function dist(jn)
            local ok, j = pcall(tr.call, tr, "getJointByName(System.String)", jn)
            if not ok or not j then return 99 end
            local p = j:call("get_Position")
            return math.sqrt((p.x - ms.t.px) ^ 2 + (p.y - ms.t.py) ^ 2 + (p.z - ms.t.pz) ^ 2)
        end
        local seat = dist("Head_00") < dist("Spine_01") and "head" or "back"
        if seat ~= rd.seat then
            if rd.seat then log("mount: rider moved to his %s (%.1f s on the %s)", seat, now(s) - rd.seat_t, rd.seat) end
            rd.seat, rd.seat_t, rd.rammed = seat, now(s), false
        end
    end
    local thrash = (rd.seat == "back") and "cRideRampageHip" or "cRideRampageHead"
    local function ask(name, why)
        if now(s) - (ms.ride_req or -9) < 0.3 then return end
        ms.ride_req = now(s)
        local okr = request(s, name)
        ms.ride_ask_logs = (ms.ride_ask_logs or 0) + 1
        if ms.ride_ask_logs <= 60 then log("mount: %s -> asking for %s -> %s", why, name, tostring(okr)) end
        return okr
    end
    -- a flinch while ridden: the Marionette flinch (small for cDamageMin and the light hits, medium for cDamageMax)
    if cur == "cDamageMin" or cur == "cDamageMax" or (cur and (cur:find("^cDamageCriticalHit") or cur:find("PrePointHit"))) then
        if not rd.flinch_done then
            rd.flinch_done = true
            local id = (cur == "cDamageMax") and RIDE_FLINCH_M or RIDE_FLINCH_S
            play(s, id, 0, 6)
            log("mount: %s while ridden -> Marionette flinch %d,%d", cur, id >> 12, id & 0xfff)
        end
        return
    end
    if cur and is_reaction(cur) and not cur:find("^cRide") then return end      -- other reactions (ride start, finish, traps) play
    -- the host's run toward a wall (its bump routine): if it hasn't reached one in ride_dash_max seconds, thrash
    if (cur == "cDash" or cur == "cToDashStop") and in_cur > (env.cfg.ride_dash_max or 2.0) then
        ask(thrash, string.format("%s ran %.1f s without reaching a wall", cur, in_cur))
        return
    end
    -- the rider has stayed on his head: ram it into something (the host's wall bump)
    if rd.seat == "head" and not rd.rammed and cur ~= "cRideBumpHead" and now(s) - rd.seat_t >= (env.cfg.ride_ram_after or 6.0)
        and (cur == env.cfg.donor or cur == "cRideRampageHead" or cur == "cRideRampageHip") and in_cur > 0.5 then
        rd.rammed = true
        ask("cRideBumpHead", string.format("rider on his head for %.1f s", now(s) - rd.seat_t))
        return
    end
    if cur == "cRideBumpHead" then rd.rammed = true end
    -- the host idling (nothing picked): the thrash for the rider's seat
    if cur == env.cfg.donor and in_cur > 0.5 then
        ask(thrash, string.format("idle %.1f s with the rider on his %s", in_cur, rd.seat or "?"))
    elseif not is_ride_action(cur) and not ride_host_ok(cur) and in_cur > 0.3 then
        ask(thrash, tostring(cur) .. " isn't a ride action")
    end
end

function MS.tick(s)
    if not s.ms then init(s) end
    local ms = s.ms
    local dt = 1 / 60
    local CH = F.of(s, "character")
    local ok, d = pcall(CH.call, "get_DeltaTime")
    if ok and type(d) == "number" then dt = math.max(0, math.min(6, d)) / 60 end
    s.last_dt = (ok and type(d) == "number") and d or nil     -- 0.12.77: the runtime's game clock (pause detection)
    ms.clock = ms.clock + dt
    ms.tickn = (ms.tickn or 0) + 1
    pcall(idle_defer_tick, s)
    s.em = s.em or s.character:get_field("_Context"):call("get_Em")
    -- his spawn point (the leash centre, and where the wall-stuck fix steers): where he stands until the first fight
    if not ms.home or not ms.fought then
        local okp, p = pcall(function() return F.xf(s).call("get_Position") end)
        if okp and p then ms.home = { x = p.x, z = p.z } end
    end
    pcall(area_fix, s)
    if ms.locale and ms.t and ms.t.valid and ms.t.px then pcall(hunter_area_check, s) end
    -- 0.12.90: the context holder and AI state manager are his own for the whole hunt: kept, cached methods
    s._ctxh = s._ctxh or CH.call("get_GameContextHolder")
    local H = F.of(s, "_ctxh")
    local master = H and H.call("get_IsMaster")
    local dead = H and H.call("get_IsHealthZero")
    s._aism = s._aism or s.em:get_field("AIStateManager")
    local combat = F.of(s, "_aism").call("get_IsCombatPl")
    local oks, err = pcall(sense, s)
    if not oks then ms.t.valid = false; if not ms.sense_warned then ms.sense_warned = true; log("moveset: target sensing failed: %s", tostring(err)) end end
    local want = env.cfg.moveset and master and not dead and combat and ms.t.valid
    -- 0.12.85 (user: after carting, on the way back he tracked the hunter from outside area 16 and leapt off the
    -- cliff; log: the brain stayed on with the hunter 60-85 m away - the 0.12.82 leash only stopped the NaviDash
    -- chase, his far-range attacks still walked and leapt toward them): in a locale quest, a hunter who is more than
    -- locale_leash (50 m) from his spawn point has left his area. He drops the fight as if out of combat - the brain
    -- turns off, and the out-of-combat hold keeps him idling and looking around where he is - until the hunter is
    -- back within the leash minus 8 m.
    -- 0.12.101 (user clip, Wounded Hollow: after a cart he ran in circles; log: NaviDash at 128-149 m five times): the
    -- arena gets the same rule. Its camp is off the arena's navigation, so he could never reach the hunter; now he
    -- drops the fight and searches, like in a locale quest. Distance-only fallback there: arena_leash_far (100 m).
    if ms.leashed and not (master and not dead and ms.t.valid) then ms.leashed = false end
    if want then
        local loc = in_locale(s)
        pcall(hunter_area_check, s)
        local leash = loc and (env.cfg.locale_leash or 50) or (env.cfg.arena_leash or 70)
        local hd = ms.t.dist or 0
        local other = hunter_other_area(s)
        local far = loc and (env.cfg.locale_leash_far or 80) or (env.cfg.arena_leash_far or 100)
        local gone = (other == true and hd > leash) or (other == nil and hd > far)
        local back = other == false or hd < leash - 8
        if not ms.leashed and gone then
            ms.leashed = true
            log("moveset: hunter %.0f m from him, in area %s (his %s): left his area; he drops the fight", hd,
                tostring(ms.area_theirs), tostring(ms.area_mine))
        elseif ms.leashed and back then
            ms.leashed = false
            log("moveset: hunter back (%.0f m from him, area %s, his %s)", hd, tostring(ms.area_theirs), tostring(ms.area_mine))
        end
        if ms.leashed then want = false end
    end
    if want ~= ms.active then
        ms.active = want
        log("moveset: brain %s", want and "on (combat)" or "off")
        if want then
            -- a fresh fight (or one picked up again after 20 s out of combat) opens with Rise's discovery roar
            -- (unless the host is already doing its own discovery roar)
            if (not ms.out_since or now(s) - ms.out_since > 20) and s.action ~= "cRoarDiscover" then
                ms.queue = { cat = "Normal", no = 16, why = "discovery roar" }
            end
            ms.was_angry = feel(s) == 1
        else
            ms.out_since = now(s)
            -- 0.12.45 (user: un-enraging in the pink stage blinked every coat off for the anger-end animation): the
            -- brain drops out of combat for a moment during the host's own anger-end / flinch actions, so the coats
            -- are only taken down after 3 s out of combat (at once when dead)
            if dead then pcall(HF.stop, s) else ms.hf_stop_at = now(s) + 3.0 end
            if ms.prog then program_end(s, "brain off") end
            brain_reset(s)
        end
    end
    if want then ms.fought = true; ms.hf_stop_at = nil
    elseif ms.hf_stop_at and (dead or now(s) >= ms.hf_stop_at) then ms.hf_stop_at = nil; pcall(HF.stop, s) end
    if master and not dead and env.cfg.moveset and riding_now(s, ms) then
        if ms.prog then program_end(s, "mounted"); brain_reset(s, "mounted") end
        pcall(ride_tick, s, ms)
        local okhf, errhf = pcall(HF.tick, s, dt)
        if not okhf then env.warn("hellfire state", tostring(errhf)) end
        ride_hold_tick(s, ms)
        return
    end
    ms.ride_st = nil
    if master and not dead then
        local okc, errc = pcall(capture_tick, s, ms)
        if not okc and not ms.cap_err then ms.cap_err = true; log("capture: watch failed: %s", tostring(errc)) end
    end
    if not ms.active then
        if ms.calm_want and (not ms.fought or env.cfg.freeze or in_locale(s)) and master and now(s) - (ms.calm_t or -9) > 1.0 then
            ms.calm_want, ms.calm_t = false, now(s)
            ms.calm_i = (ms.calm_i or 0) % #CALM_LOOK + 1
            local name = CALM_LOOK[ms.calm_i]
            if request(s, name) and (ms.calm_logs or 0) < 4 then
                ms.calm_logs = (ms.calm_logs or 0) + 1
                log("moveset: calm start: walk held, looking around (%s) instead", name)
            end
        end
        pcall(wander_fix, s, dt)
        return
    end
    pcall(anger_tick, s, ms)
    do local ok, err = pcall(ride_tick, s, ms); if not ok and not ms.ride_err then ms.ride_err = true; log("mount: watch failed: %s", tostring(err)) end end
    local angry = F.of(s, "em").call("get_IsAngry")
    if angry and not ms.was_angry then
        -- Rise's anger-start routine (em089_act_103): the clad roar, or the Fury expand once in Fury
        if env.cfg.hf_state ~= false and D.think["em089_act_103"] then ms.interrupt = ms.interrupt or "em089_act_103"
        else ms.queue = ms.queue or { cat = "Normal", no = 10, why = "enraged" } end
    end
    ms.was_angry = angry
    local okhf, errhf = pcall(HF.tick, s, dt)
    if not okhf then env.warn("hellfire state", tostring(errhf)) end
    -- the hellfire topple (gas break) cuts into any attack or flinch. 0.12.81 (user: a shock trap was left lying
    -- there, dead, after he "escaped" it; log: the gas break pulled him out of cDamageTrapParalyse after 195 frames,
    -- so the trap never got its normal end; the same happened to a paralysis after 47 frames): it waits for a trap,
    -- paralysis, sleep, stun, knockdown, capture or the mount to finish, then topples him
    local topple_wait = ms.topple and s.action and is_reaction(s.action) and not light_reaction(s.action)
    if topple_wait then
        if ms.topple_waiting ~= s.action then
            ms.topple_waiting = s.action
            log("hellfire: gas break topple waits for %s to finish", s.action)
        end
    elseif ms.topple then
        if ms.topple_waiting then log("hellfire: %s over; gas break topple now", ms.topple_waiting) end
        ms.topple_waiting = nil
        ms.topple = nil; ms.interrupt = nil
        if ms.prog then program_end(s, "gas break") end
        brain_reset(s, "gas break")
        program_start(s, "Damage", 5, nil)
        if s.action ~= env.cfg.donor then request(s, env.cfg.donor) end
        return
    end

    -- an action we did not ask for (flinch, trap, knockdown, ...) interrupts everything
    local cur = s.action
    -- 0.12.74: a hunter on his back: no attacks, no Lua moves; the host's ride thrashes until the mount ends
    if riding_now(s, ms) then ride_hold_tick(s, ms); return end
    local heavy = is_reaction(cur) and not light_reaction(cur)          -- trap, paralysis, mount, death: these win
    if ms.prog and ms.prog.force and cur ~= env.cfg.donor and ms.seen_donor and not dead and not heavy then
        -- the topple holds: back to the donor and replay the current phase
        if not ms.prog.reasked or ms.prog.age - ms.prog.reasked > 0.2 then
            ms.prog.reasked = ms.prog.age; request(s, env.cfg.donor); ms.prog.entered = false
        end
    elseif ms.prog and not ms.prog.host and cur ~= env.cfg.donor and ms.seen_donor then
        program_end(s, "interrupted by " .. tostring(cur)); brain_reset(s, "interrupted")
    end
    if ms.prog and ms.prog.host and cur ~= ms.prog.host and cur ~= ms.requested and ms.prog.age > 0.5 and not ALLOW[cur] then
        program_end(s, "interrupted by " .. tostring(cur)); brain_reset(s, "interrupted")
    end
    ms.seen_donor = (cur == env.cfg.donor) and ms.prog ~= nil
    if ALLOW[cur] and cur ~= "cSysIdle" then return end      -- terrain moves run natively

    if cur == env.cfg.donor then
        local okh, err = pcall(hold_donor, s)
        if not okh and not ms.hold_warned then ms.hold_warned = true; log("moveset: could not pause the donor's loop timer: %s", tostring(err)) end
    end
    if ms.prog then program_tick(s, dt); return end
    if ms.debug_think then
        local name = ms.debug_think; ms.debug_think = nil
        brain_reset(s, "panel think " .. name)
        push(s, name)
        ms.panel_think = true
        return
    end
    if ms.panel_think and #ms.stack == 0 then ms.panel_think = nil end
    if ms.debug_play then
        local d2 = ms.debug_play; ms.debug_play = nil
        brain_reset(s, "panel play")
        program_start(s, d2.cat, d2.no, nil)
        return
    end
    -- 0.12.24: a panel-started chain (the MR double thrust button) runs through freeze; before, freeze stopped it at
    -- its first step, so the button did nothing while the user had Magnamalo frozen
    if env.cfg.freeze and not ms.panel_think then
        -- 0.12.14 test mode: no attacks of his own (no enrage roar, no chase); he stands in combat idle and only
        -- plays what the panel asks for. Reactions (flinches, traps, topples) still play.
        ms.interrupt, ms.queue, ms.want = nil, nil, nil
        if cur ~= env.cfg.donor and MS.ordinary(s, cur) then
            if now(s) - (ms.freeze_req or -9) > 0.5 then ms.freeze_req = now(s); request(s, env.cfg.donor) end
            ms.idle_pending = true
        elseif ms.idle_pending and cur == env.cfg.donor then
            want_idle(s, 12); ms.idle_pending = false
        end
        return
    end
    if ms.gap > 0 then
        ms.gap = ms.gap - dt
        if ms.idle_pending and cur == env.cfg.donor then want_idle(s, 12); ms.idle_pending = false end
        return
    end
    if cur ~= env.cfg.donor and not MS.ordinary(s, cur) then              -- let a reaction finish first
        if cur ~= ms.wait_on then ms.wait_on, ms.wait_t = cur, now(s) end
        -- safety net: the discovery roar (left to finish) has had its time; take over
        if LET_FINISH[cur] and now(s) - ms.wait_t > 8 then
            log("moveset: %s still running after 8 s; taking over", cur)
            ms.wait_t = now(s); request(s, env.cfg.donor)
        end
        return
    end
    ms.wait_on = nil
    if ms.interrupt then
        local name = ms.interrupt; ms.interrupt = nil
        brain_reset(s, "interrupt " .. name)
        push(s, name)
        brain_tick(s)
        if ms.want then
            local w = ms.want; ms.want = nil
            program_start(s, w.cat, w.no, w.frame, w.parts, w.consume, w.var, w.fh)
        end
        return
    end
    if ms.queue then
        local q = ms.queue; ms.queue = nil
        brain_reset(s); log("moveset: %s", q.why)
        program_start(s, q.cat, q.no, nil)
        return
    end
    -- between attack rounds, chase a target that is past Rise's farthest range band
    if #ms.stack == 0 and ms.t.dist > D.ranges[4] * env.cfg.range_scale * env.cfg.chase_factor then
        -- 0.12.82: in a locale quest he doesn't chase a hunter out of his area (0.12.97: by the game's areas, not
        -- distance from his spawn point; unknown areas: past locale_leash_far of him)
        -- 0.12.101: the arena too (its camp is off the arena's navigation): past arena_leash_far there
        local loc = in_locale(s)
        local other = hunter_other_area(s)
        local far = loc and (env.cfg.locale_leash_far or 80) or (env.cfg.arena_leash_far or 100)
        if other == true or (other == nil and ms.t.dist > far) then
            if not ms.leash_on then
                ms.leash_on = true
                log("moveset: hunter in area %s, his %s (%.0f m away): no chase", tostring(ms.area_theirs),
                    tostring(ms.area_mine), ms.t.dist)
            end
        else
            if ms.leash_on then ms.leash_on = false; log("moveset: hunter back inside the leash") end
            program_start(s, "Move", 11, nil)
            return
        end
    end
    brain_tick(s)
    if ms.want then
        local w = ms.want; ms.want = nil
        program_start(s, w.cat, w.no, w.frame, w.parts, w.consume, w.var, w.fh)
    elseif cur ~= env.cfg.donor and MS.ordinary(s, cur) then
        request(s, env.cfg.donor)          -- waiting on a condition: stand in combat idle
        ms.idle_pending = true
    elseif ms.idle_pending and cur == env.cfg.donor then
        want_idle(s, 12); ms.idle_pending = false
    end
end

-- 0.12.60: end a host reaction now (the short wound flinch, runtime wound_flinch_tick)
function MS.end_reaction(s, why)
    if not s.ms then return end
    log("moveset: ending %s early (%s)", tostring(s.action), why or "")
    request(s, env.cfg.donor)
end

function MS.force_anger(s)
    if not s.ms then init(s) end
    return force_anger(s, "panel")
end

function MS.anger_line(s)
    local a, active, ready, rate = anger_info(s)
    if not a then return "anger: n/a" end
    return string.format("anger gauge %.0f%%  ready %s  active %s", rate * 100, tostring(ready), tostring(active))
end

function MS.play_now(s, cat, no)
    if not s.ms then init(s) end
    if s.ms.prog then program_end(s, "panel") end
    s.ms.debug_play = { cat = cat, no = no }
end

-- panel: the MR double hellfire tail thrust as Rise chains it (em089_act_108 from its left/right pick, skipping the
-- range, timer and Fury checks)
function MS.play_mr_thrust(s)
    if not s.ms then init(s) end
    if not D.think.panel_mr_thrust and D.think.em089_act_108 then
        local t = {}
        for k, v in pairs(D.think.em089_act_108) do t[k] = v end
        t[0] = { t = { { to = 14, c = { "T" } } } }
        D.think.panel_mr_thrust = t
    end
    if s.ms.prog then program_end(s, "panel") end
    s.ms.debug_think = "panel_mr_thrust"
end

-- 0.12.62 panel: run a whole Rise think tree from a state of our choosing (skipping its entry checks), e.g. the
-- Fury ultimate em089_act_023 from state 5: counter reset, back jump (or turn first), Burst_Phase1-3, roar
function MS.play_think(s, name, from)
    if not s.ms then init(s) end
    local src = D.think[name]
    if not src then log("moveset: no think tree %s", tostring(name)); return false end
    local key = "panel_" .. name .. "_" .. tostring(from)
    if not D.think[key] then
        local t = {}
        for k, v in pairs(src) do t[k] = v end
        t[0] = { t = { { to = from, c = { "T" } } } }
        D.think[key] = t
    end
    if s.ms.prog then program_end(s, "panel") end
    s.ms.debug_think = key
    return true
end

function MS.status(s)
    local ms = s.ms
    if not ms then return "not started" end
    local path = {}
    for _, f in ipairs(ms.stack) do path[#path + 1] = f.name:gsub("^em089_", "") .. ":" .. f.sid end
    local prog = ms.prog
    local clad = {}
    for k, t in pairs(ms.parts or {}) do if now(s) < t then clad[#clad + 1] = string.format("%s %.0fs", k, t - now(s)) end end
    local mc = ms.mirror or {}
    ms.mirror_line = string.format("mirror check: plain %d ok / %d opposite, mirrored %d ok / %d opposite",
        mc.plain_ok or 0, mc.plain_bad or 0, mc.mirrored_ok or 0, mc.mirrored_bad or 0)
    return string.format("brain %s | hellfire: %s | %s | %s", ms.active and "on" or "off",
        #clad > 0 and table.concat(clad, ", ") or "none",
        prog and string.format("%s %d %s [%s]", prog.p.cat, prog.p.no, prog.p.name, prog.p.st[prog.si] and prog.p.st[prog.si].n or "?") or "idle",
        table.concat(path, " > ")), ms.recent, ms.t
end

MS.programs = {}
for _, p in ipairs(D.prog) do
    if p.cat ~= "Move" or not HOST_MOVE[p.no] then MS.programs[#MS.programs + 1] = p end
end
table.sort(MS.programs, function(a, b) return a.cat < b.cat or (a.cat == b.cat and a.no < b.no) end)
MS.program_labels = {}
for i, p in ipairs(MS.programs) do MS.program_labels[i] = string.format("%s %d  %s", p.cat, p.no, p.name) end

-- ------------------------------------------------------------------ hooks
-- 0.12.79 (user: after the mount topple he didn't play his get-up): the extra down time (ride_topple_extra) is held
-- when the get-up starts, but the host's cDamageRideFinishScar has a fixed length and ended ~1.8 s into the hold, so
-- the get-up never played. When that happens the brain plays the get-up itself first, as a one-motion Damage
-- program (Damage programs hold through hits): 90 = 3,19 (ride-finish get-up), 91 = 3,16 (topple get-up)
local GETUP_PROGS = { [(3 << 12) | 19] = 90, [(3 << 12) | 16] = 91 }
local function add_getup_programs()
    D.index.Damage = D.index.Damage or {}
    for mot, no in pairs(GETUP_PROGS) do
        if not D.index.Damage[no] then
            D.prog[#D.prog + 1] = { name = string.format("GetUp_%d_%d", mot >> 12, mot & 0xfff), cat = "Damage", no = no, s0 = 2,
                st = { { fin = true, n = "End" }, { n = "Phase00", p = { k = "d", m = mot }, t = { { 1, { "ME" } } } } } }
            D.index.Damage[no] = #D.prog
        end
    end
end

function MS.play_getup(s, mot, why)
    local ms = s.ms
    local no = GETUP_PROGS[mot or ((3 << 12) | 19)]
    if not ms or not no then return false end
    if ms.prog then program_end(s, why or "get-up") end
    brain_reset(s, why or "get-up")
    program_start(s, "Damage", no, nil)
    if s.action ~= env.cfg.donor then request(s, env.cfg.donor) end
    return ms.prog ~= nil
end

function MS.install(e)
    env = e
    HF.install(e)
    add_getup_programs()
    -- 0) Rise's homing tracks (PosAdjustTargetDynamic) stop the body a fixed distance from the hunter
    --    (TargetOffset z, e.g. -8 m for the paw punch), tuned for a full-size Magnamalo. Scaled down, its reach is
    --    shorter, so attacks landed in front of the hunter. Scale the offset with the size slider.
    local homing_orig, homing_logs = {}, 0
    local function scale_homing(args)
        if not env.cfg.scale_homing then return end
        local ctl = sdk.to_managed_object(args[2])
        if not ctl then return end
        local ch = ctl:get_field("_Character")
        if not ch then return end
        local addr, s = ch:get_address(), nil
        for _, a in pairs(env.actors) do
            if a and a.character and a.character:get_address() == addr then s = a end
        end
        if not s then return end
        local tr = ctl:get_field("_Track")
        local adv = tr and tr:get_field("_AdvancedSettings")
        if not adv then return end
        local cur = adv:get_field("_TargetOffset")
        local sc = (env.cfg.scale or 1) * (env.cfg.homing_extra or 1)
        local k = adv:get_address()
        local rec = homing_orig[k]
        local orig
        if rec and math.abs(cur.z - rec.z * rec.sc) < 1e-3 and math.abs(cur.x - rec.x * rec.sc) < 1e-3 then
            orig = rec
        else
            orig = { x = cur.x, y = cur.y, z = cur.z }
        end
        if rec == nil or rec.sc ~= sc or orig ~= rec then
            adv:set_field("_TargetOffset", Vector3f.new(orig.x * sc, orig.y, orig.z * sc))
            homing_orig[k] = { x = orig.x, y = orig.y, z = orig.z, sc = sc }
            if homing_logs < 8 and orig ~= rec then
                homing_logs = homing_logs + 1
                local t = s.ms and s.ms.t
                log("homing: stop distance %.1f -> %.1f m%s", -orig.z, -orig.z * sc,
                    t and t.valid and string.format(" (hunter %.1f m)", t.raw_dist or t.dist) or "")
            end
        end
    end
    local homing_mine, homing_mine_t = {}, 0
    local hdef = sdk.find_type_definition("app.EmMotionTrackController.cPosAdjustTargetDynamic")
    for _, mname in ipairs({ "doRangeEnter", "doRangeUpdate" }) do
        local m = hdef and hdef:get_method(mname)
        if m then
            sdk.hook(m, PF.wrap("hook: homing tracks", function(args)
                if env.cfg.lua_homing then
                    -- 0.12.86: this runs for every monster's homing windows; the answer per track controller is
                    -- kept (cleared every 5 s, so a freed address reused by another monster isn't misjudged long)
                    local caddr = sdk.to_int64(args[2]) or 0
                    local tnow = os.clock()
                    if tnow - homing_mine_t > 5 then homing_mine, homing_mine_t = {}, tnow end
                    local mine = homing_mine[caddr]
                    if mine == nil then
                        local ok, r = pcall(function()
                            local ctl = sdk.to_managed_object(args[2])
                            local ch = ctl and ctl:get_field("_Character")
                            if not ch then return false end
                            local addr = ch:get_address()
                            for _, a in pairs(env.actors) do
                                if a and a.character and a.character:get_address() == addr then return true end
                            end
                            return false
                        end)
                        mine = ok and r or false
                        homing_mine[caddr] = mine
                    end
                    if mine then return sdk.PreHookResult.SKIP_ORIGINAL end
                    return
                end
                local ok, err = pcall(scale_homing, args)
                if not ok and homing_logs < 99 then homing_logs = 99; log("homing: scaling failed: %s", tostring(err)) end end),
                function(r) return r end)
        else
            log("homing: %s not found; homing offsets stay at Rise size", mname)
        end
    end
    -- 1) while Magnamalo's brain holds the host, block every motion change that is not ours on layer 0
    local function by_supporter(addr)
        for _, s in pairs(env.actors) do
            if s and s.supporter and s.supporter:get_address() == addr then return s end
        end
    end
    local function motion_guard(args, layer_arg)
        local s = by_supporter(sdk.to_int64(args[2]))
        if not s or not s.ms or not s.ms.active or s.ms.ours then return end
        if (sdk.to_int64(args[layer_arg]) & 0xffffffff) ~= 0 then return end
        if s.action ~= env.cfg.donor then return end          -- reactions and host moves animate normally
        -- s.action is read once per tick, so a reaction that started this frame (flinch, focus-strike wound hit,
        -- part break) still looks like the donor here. Up to 0.12.5 its motion was blocked: cDamageMax ran on our
        -- attack clip, and cDamagePrePointHit ended at once. Let it through when a reaction was just passed or the
        -- host's live action is no longer the donor.
        if s.ms.react_open and (env.clock and env.clock() or os.clock()) - s.ms.react_open < 0.5 then return end
        local okl, live = pcall(function() return short_name(s.character:call("getCurrentAction")) end)
        if okl and live and live ~= env.cfg.donor then return end
        s.ms.blocked_motions = (s.ms.blocked_motions or 0) + 1
        return sdk.PreHookResult.SKIP_ORIGINAL
    end
    for method, arg in pairs({ [SET_MOTION] = 4, [SET_MOTION_EX] = 5 }) do
        local m = SUPPORTER:get_method(method)
        if m then sdk.hook(m, PF.wrap("hook: motion requests", function(args) return motion_guard(args, arg) end), nil)
        else log("moveset: %s not found", method) end
    end
    -- 2) hold the host AI's own combat requests while the brain is active
    local function by_character(addr) local s = env.actors[addr]; return s or nil end
    local function by_controller(addr)
        for _, s in pairs(env.actors) do
            if s and s.ms and s.ms.ctrl_addr == addr then return s end
        end
    end
    local function host_name(s, raw)
        local cat = sdk.get_native_field(raw, ACTION_ID, "_Category")
        local idx = sdk.get_native_field(raw, ACTION_ID, "_Index")
        local ctrl = s.character:call("get_BaseActionController")
        local groups = ctrl and ctrl:get_field("_ActionList")
        if not groups or cat < 0 or cat >= groups:call("get_Count") then return nil end
        local list = groups:call("get_Item", cat)
        if not list or idx < 0 or idx >= list:call("get_Length") then return nil end
        return short_name(list:get_element(idx))
    end
    -- 0.12.8: before the first fight Doshaguma's ambient AI paces Magnamalo around (and the 0.12.x wall fix only
    -- turned him). Until he first sees the hunter, its walks are held and he looks around on the spot instead.
    local function calm_hold(s, raw)
        if s.ms.requesting then return false end
        local loc = in_locale(s)
        -- 0.12.85: after the hunter left his area the game still has him in combat, so the host's own AI keeps
        -- picking attacks (some leap at the target); only idling, looking around, turning, roars and reactions.
        -- 0.12.101: checked first, so it also holds in the arena after the fight has begun (the calm-start rule below
        -- stops there)
        if s.ms.leashed then
            local name = host_name(s, raw)
            if name and not LEASH_OK(name) then
                s.ms.calm_want = true
                s.ms.leash_held = (s.ms.leash_held or 0) + 1
                if s.ms.leash_held <= 5 then log("moveset: hunter out of his area; held the host's %s", name) end
                return true
            end
        end
        if not env.cfg.freeze and (env.cfg.calm_start == false or (s.ms.fought and not loc)) then return false end
        local name = host_name(s, raw)
        if name and (CALM_BLOCK[name] or (loc and LOCALE_BLOCK[name])) then
            s.ms.calm_want = true
            s.ms.calm_held = (s.ms.calm_held or 0) + 1
            return true
        end
        return false
    end
    local function decide(s, raw)
        -- 0.12.105: no capture (user): the host's capture actions never start
        if s and s.ms and env.cfg.capture_block ~= false then
            local cat = sdk.get_native_field(raw, ACTION_ID, "_Category")
            local idx = sdk.get_native_field(raw, ACTION_ID, "_Index")
            local ids = action_table(s)
            for _, nm in ipairs(CAPTURE_ACTIONS) do
                local h = ids[nm]
                if h and h[1] == cat and h[2] == idx then
                    s.ms.cap_blocked = (s.ms.cap_blocked or 0) + 1
                    if s.ms.cap_blocked <= 5 then log("capture: held back the host's %s (Magnamalo can't be captured)", nm) end
                    return true
                end
            end
        end
        -- 0.12.74: while a hunter rides him, only ride actions and reactions get through. 0.12.79: checked before the
        -- brain's on/off state (the brain is off while he's ridden, so the host's cDash used to get through)
        if s and s.ms and s.ms.riding and not s.ms.requesting then
            local nm = host_name(s, raw)
            if nm and not is_ride_action(nm) and not ride_host_ok(nm) then
                s.ms.ride_blocked = (s.ms.ride_blocked or 0) + 1
                if s.ms.ride_blocked <= 5 then log("mount: held back the host's %s during the mount", nm) end
                return true
            end
            return false
        end
        if s and s.ms and not s.ms.active then return calm_hold(s, raw) end
        if not s or not s.ms or not s.ms.active or s.ms.requesting then return false end
        -- leaving a reaction (flinch, roar, trap...) is the host's job: let its next request through, the brain
        -- takes over from whatever ordinary action that starts
        if s.action ~= env.cfg.donor and not MS.ordinary(s, s.action) then
            s.ms.passed = (s.ms.passed or 0) + 1
            return false
        end
        local cat = sdk.get_native_field(raw, ACTION_ID, "_Category")
        local idx = sdk.get_native_field(raw, ACTION_ID, "_Index")
        local ctrl = s.character:call("get_BaseActionController")
        local groups = ctrl and ctrl:get_field("_ActionList")
        if not groups or cat < 0 or cat >= groups:call("get_Count") then return false end
        local list = groups:call("get_Item", cat)
        if not list or idx < 0 or idx >= list:call("get_Length") then return false end
        local name = short_name(list:get_element(idx))
        local donor = action_table(s)[env.cfg.donor]
        if not donor or cat ~= donor[1] then return false end     -- other categories: damage, death, ... pass
        if ALLOW[name] then return false end
        if is_reaction(name) then
            -- the gas-break topple holds through ordinary hit reactions; anything heavier (trap, paralysis, death) passes
            local prog = s.ms.prog
            if prog and prog.force and light_reaction(name) then s.ms.held = (s.ms.held or 0) + 1; return true end
            s.ms.reactions = (s.ms.reactions or 0) + 1
            s.ms.react_open = (env.clock and env.clock() or os.clock())
            log("moveset: host reaction %s passes (%s)", name, s.ms.prog and s.ms.prog.p.name or "between actions")
            return false
        end
        if name == "cRoarDiscover" and not s.ms.roared then s.ms.roared = true; return false end
        s.ms.held = (s.ms.held or 0) + 1
        return true
    end
    local function guard(tname, method, flag, find)
        local td = sdk.find_type_definition(tname)
        local m = td and td:get_method(method)
        if not m then log("moveset: %s.%s not found", tname, method); return end
        sdk.hook(m, PF.wrap("hook: action requests", function(args)
            -- 0.12.86: these run for every hunter's and monster's action changes; the receiver's address is the
            -- argument itself, so no object is made to look it up
            local s = find(sdk.to_int64(args[2]) or 0)
            if not s then return end
            local ok, hold = pcall(decide, s, args[3])
            if not ok then env.warn("request guard", tostring(hold)) end
            if ok and hold then
                thread.get_hook_storage()[flag] = true
                return sdk.PreHookResult.SKIP_ORIGINAL
            end
        end), function(ret)
            local store = thread.get_hook_storage()
            if store[flag] then store[flag] = nil; return sdk.to_ptr(0) end
            return ret
        end)
    end
    guard("app.EnemyCharacter", "requestActionOnlyMaster(ace.ACTION_ID, System.Int32)", "mm_hold_master", by_character)
    guard("ace.cActionController", "changeActionRequest(ace.ACTION_ID)", "mm_hold_ctrl", by_controller)
end

function MS.bind(s)
    init(s)
    local ctrl = s.character:call("get_BaseActionController")
    s.ms.ctrl_addr = ctrl and ctrl:get_address()
    local names = {}
    local groups = ctrl and ctrl:get_field("_ActionList")
    if groups then
        for cat = 0, groups:call("get_Count") - 1 do
            local list = groups:call("get_Item", cat)
            local row = {}
            for i = 0, (list and list:call("get_Length") or 0) - 1 do row[#row + 1] = short_name(list:get_element(i)) or "?" end
            names[#names + 1] = string.format("  category %d: %s", cat, table.concat(row, " "))
        end
    end
    log("moveset: host actions\n%s", table.concat(names, "\n"))
end

return MS
