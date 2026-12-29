-- Magnamalo's bite grab (0.12.23), after Rise's "no-mediation catch".
--
-- Rise: the hellfire bites (HeatEndBite 31 -> 2,209/210, HeatEndBiteLong 62 -> 2,211/212, and the rolling bite
-- RotationHeatEndBite_Phase1 107 -> 2,598/599) carry an EnemyNoMediationCatchTrack. A hunter bitten inside that
-- window is held at the Tongue_02 joint (em089_no_mediation_catch_data.user: Tongue_02, offset 0) and thrashed
-- with the head; at the window's end the toss hit (hit data 7) throws them into the air, and in Rise a wirebug
-- recovery is the way out before the hellfire goes off.
--
-- Wilds has no wirebug, so (user): grabbed, carried in the mouth through the thrash, and at the moment Rise would
-- toss them the hellfire blast (GrappleBurstLast: Rise's grapple finisher, 50 damage, send-flying reaction) goes
-- off on them and sends them flying.
--
-- How the hunter is held: every tick, the hunter's transform is put on the mouth and its CharacterController is
-- warped there. The hit that starts the grab is the bite's own collision (seen in HitController.checkHitSuccess).
local GR = {}
local env, SH
local owner_actor_fn      -- set once owner_actor is defined (used by GR.note_mag_param)

local function clock() return env and env.clock and env.clock() or os.clock() end   -- 0.12.77: the game clock
-- 0.12.78 (review): a record whose update stopped (quest end, abandon, a cart from the finisher) mid-grab or in the
-- damage tail is kept until it's released; it must not keep teleporting the hunter or scaling their damage
local function live(s) return s and (not (env and env.frame) or env.frame() - (s.seen or -1e9) <= 2) end
local function log(fmt, ...) if env and env.log then env.log(string.format(fmt, ...)) end end
local HEAVY_SH = require("magnamalo_port.shells")    -- 0.12.88: the dive explosions' shells (heavy guard reaction)
local ROAR_SD = require("magnamalo_port.shells_data")  -- 0.12.100: roar motions (M.roar), heavy guard reaction
local heavy_logs = 0
local PF = require("magnamalo_port.prof")

-- motion key ((bank << 12) | id) -> catch window {from, to} in motion frames (Rise EnemyNoMediationCatchTrack)
local CATCH = {
    [(2 << 12) | 209] = { 1, 57 }, [(2 << 12) | 210] = { 0, 57 },        -- HeatEndBite L / R
    [(2 << 12) | 211] = { 0, 90 }, [(2 << 12) | 212] = { 0, 90 },        -- HeatEndBiteLong L / R
    [(2 << 12) | 598] = { 0, 150 }, [(2 << 12) | 599] = { 0, 150 },      -- RotationHeatEndBite_Phase1 L / R
}
GR.CATCH = CATCH
-- first frame of the bite's hit (Rise hit data 8 / 56 start), used by the reach fallback
local CATCH_FROM = { [(2 << 12) | 209] = 6, [(2 << 12) | 210] = 6, [(2 << 12) | 211] = 6, [(2 << 12) | 212] = 6,
                     [(2 << 12) | 598] = 0, [(2 << 12) | 599] = 0 }
-- HeatEndBite / HeatEndBiteLong finish with the heavier blast (user: 60 % more damage); the rolling bite keeps Rise's
-- 0.12.30 (user): the hunter stays held until Rise's toss hit starts, and the finisher goes off right then; they are
-- let go at once (holding them through the head flick looked like Magnamalo tossing them). First frame of the toss
-- hit (hitdebug: HE bite set 7 from f52, rolling bite set 57 from f146); HeatEndBiteLong unmeasured: its window end - 5
local TOSS = { [(2 << 12) | 209] = 52, [(2 << 12) | 210] = 52, [(2 << 12) | 598] = 146, [(2 << 12) | 599] = 146 }
local HEAVY = { [(2 << 12) | 209] = true, [(2 << 12) | 210] = true, [(2 << 12) | 211] = true, [(2 << 12) | 212] = true }

-- ------------------------------------------------------------------ the hunter
-- 0.12.90: the master hunter and their parts are looked up once per frame (several callers a frame in grabs and
-- clashes went through the player manager each time)
local mh_frame, mh_ch, mp_frame, mp_go, mp_tr, mp_cc = -1, nil, -1, nil, nil, nil
local function frame_now() return env and env.frame and env.frame() or nil end
local function master_hunter()
    local f = frame_now()
    if f and f == mh_frame then return mh_ch end
    mh_frame, mh_ch = f or -1, nil
    local pm = sdk.get_managed_singleton("app.PlayerManager")
    if not pm then return nil end
    local ok, info = pcall(pm.call, pm, "getMasterPlayer")
    if not ok or not info then return nil end
    local okc, ch = pcall(info.call, info, "get_Character")
    if okc and ch then mh_ch = ch; return ch end
end

local function hunter_parts(ch)
    if not ch then return nil end
    local f = frame_now()
    if f and f == mp_frame and rawequal(ch, mh_ch) and mp_go then return mp_go, mp_tr, mp_cc end
    local go = ch:call("get_GameObject")
    if not go then return nil end
    local tr = go:call("get_Transform")
    local cc = go:call("getComponent(System.Type)", sdk.typeof("via.physics.CharacterController"))
    if rawequal(ch, mh_ch) then mp_frame, mp_go, mp_tr, mp_cc = f or -1, go, tr, cc end
    return go, tr, cc
end

-- 0.12.34: the hunter's position, for the clash alignment in the runtime
function GR.hunter_pos()
    local _, tr = hunter_parts(master_hunter())
    if not tr then return nil end
    local p = tr:call("get_Position")
    return { x = p.x, y = p.y, z = p.z }
end

-- 0.12.89 (user clip: a clash against a hit guarded from the side kept the hunter side-on to his mouth): turn the
-- player hunter toward a world yaw (radians, the moveset's convention: forward = (sin, 0, cos)), easing by k (0..1).
-- Only called from Magnamalo's own clash. Returns the hunter's yaw error before the turn, in degrees.
function GR.hunter_face(yaw, k)
    local _, tr = hunter_parts(master_hunter())
    if not tr then return nil end
    local q = tr:call("get_Rotation")
    local fx, fz = 2 * (q.x * q.z + q.w * q.y), 1 - 2 * (q.x * q.x + q.y * q.y)
    local cur = math.atan(fx, fz)
    local d = (yaw - cur + math.pi) % (2 * math.pi) - math.pi
    local ny = cur + d * math.max(0, math.min(1, k or 1))
    tr:call("set_Rotation(via.Quaternion)", Quaternion.new(math.cos(ny * 0.5), 0.0, math.sin(ny * 0.5), 0.0))
    return math.deg(d)
end

local function hunter_hp()
    local ch = master_hunter()
    if not ch then return nil end
    local ok, hh = pcall(ch.call, ch, "get_HunterHealth")
    if not ok or not hh then return nil end
    local ok2, hm = pcall(hh.call, hh, "get_HealthMgr")
    if not ok2 or not hm then return nil end
    local ok3, v = pcall(hm.call, hm, "get_Health")
    return ok3 and v or nil
end

-- 0.12.77 (review): is this cHunterStockDamage / cHunterHealth / HunterCharacter the master player's? Only the
-- master player is grabbed, so a bite on an NPC support hunter must not pull the player into his mouth
local function same_obj(a, b) return a and b and a:get_address() == b:get_address() end
local function stock_is_master(me)
    if not me then return false end
    local ok, h = pcall(me.call, me, "get_Hunter")
    return ok and same_obj(h, master_hunter()) or false
end
local function master_health()
    local ch = master_hunter()
    if not ch then return nil end
    local ok, hh = pcall(ch.call, ch, "get_HunterHealth")
    return ok and hh or nil
end

local warp_logs = 0
local function place_hunter(g, pos)
    local tr, cc = g.tr, g.cc
    if not tr then return end
    local v = Vector3f.new(pos.x, pos.y, pos.z)
    local ok1 = pcall(tr.call, tr, "set_Position", v)
    local ok2 = cc and pcall(cc.call, cc, "warp") or false
    if warp_logs < 4 then
        warp_logs = warp_logs + 1
        local p = tr:call("get_Position")
        log("grab: hunter placed at (%.1f, %.1f, %.1f), now (%.1f, %.1f, %.1f) (transform %s, controller warp %s)",
            pos.x, pos.y, pos.z, p.x, p.y, p.z, tostring(ok1), tostring(ok2))
    end
end

-- ------------------------------------------------------------------ hits
local function cur_key(s) return (s.bank and s.bank >= 0) and ((s.bank << 12) | s.mid) or -1 end
local function in_window(s)
    local w = CATCH[cur_key(s)]
    return w and s.frame >= w[1] and s.frame <= w[2], w
end

-- res (0.12.27): { guard = GUARD_REACTION (0 NONE), skill = _IsSkillGuard, invalid = _IsInvalidatedDamage } from the
-- hunter's own guard check, or nil when only the old HunterCharacter hooks saw the hit
function GR.in_grab_window(s) return in_window(s) end

-- 0.12.51 (user: the slider still didn't change the fling): most of a grab's damage is not a stocked hit - the
-- explosion that flings the hunter (and any blastblight it sets off) reaches HP some other way. Every grab damage
-- goes through cHunterHealth.requestDamage, so damage is scaled there while a grab is on: from the catching bite
-- (grab window), through the hold, until cfg.grab_dmg_tail seconds after release.
-- 0.12.77 (review: any damage to any hunter was scaled during every catch window, grabbed or not): only the master
-- player's health, and only once the bite has really caught them (gr.hit, before the hold starts), during the hold,
-- and in the tail after release (the fling explosion)
local function grab_dmg_active()
    local now = clock()
    for _, s in pairs(env.actors or {}) do
        local g = live(s) and s.gr
        if g and (g.held or g.hit or (g.released_t and now - g.released_t < (env.cfg.grab_dmg_tail or 1.5))) then return true end
    end
    return false
end
local gdmg_logs, gdmg_skip = 0, 0
function GR.hook_grab_damage()
    local t = sdk.find_type_definition("app.cHunterHealth")
    -- 0.12.79 (user log: "requestDamage(System.Single) not found", the grab damage back to normal): the game's method
    -- isn't the dump's (single float) - the damage was always args[4], its second parameter. Found by name again, and
    -- the damage argument is the first System.Single in its real parameter list (so an overload change can't make
    -- us scale the wrong value); logged at install
    local m = t and t:get_method("requestDamage")
    if not m then log("grab: cHunterHealth.requestDamage not found; grab damage scaling off"); return end
    local argi
    local okp, params = pcall(m.get_param_types, m)
    local names = {}
    if okp and params then
        for i, pt in ipairs(params) do
            local n = pt and pt:get_full_name() or "?"
            names[#names + 1] = n
            if not argi and n == "System.Single" then argi = i + 2 end     -- args[1] thread, args[2] this
        end
    end
    -- args[4] (the second parameter) is the one 0.12.51-0.12.76 logs showed carrying the damage: keep it when it's a float
    if names[2] == "System.Single" then argi = 4 end
    if not argi then
        log("grab: cHunterHealth.requestDamage(%s) has no float parameter; grab damage scaling off", table.concat(names, ", "))
        return
    end
    log("grab: cHunterHealth.requestDamage(%s): damage is args[%d]", table.concat(names, ", "), argi)
    sdk.hook(m, function(args)
        local x = env.cfg.grab_damage_x or 1.65
        if x == 1.0 then return end
        local ok, err = pcall(function()
            if not grab_dmg_active() then return end
            local mh = master_health()
            if not mh or mh:get_address() ~= (sdk.to_int64(args[2]) or 0) then
                gdmg_skip = gdmg_skip + 1
                if gdmg_skip <= 4 then
                    log("grab: damage during a grab to another hunter's health (0x%x, player's 0x%x) left unscaled",
                        sdk.to_int64(args[2]) or 0, mh and mh:get_address() or 0)
                end
                return
            end
            local d = sdk.to_float(args[argi])
            if not d or d <= 0 then return end
            args[argi] = sdk.float_to_ptr(d * x)
            gdmg_logs = gdmg_logs + 1
            if gdmg_logs <= 12 then log("grab: hunter HP damage %.1f x%.2f -> %.1f", d, x, d * x) end
        end)
        if not ok and gdmg_logs < 13 then gdmg_logs = gdmg_logs + 1; log("grab: damage scale error: %s", tostring(err)) end
    end, nil)
    log("grab: hooked cHunterHealth.requestDamage (grab damage slider)")
end

-- 0.12.77: Magnamalo's attack params (cAttackParamEm, from HitInfo.get_AttackData) seen in his hits in the last
-- second, so the perfect-guard step (which gets only the param) can tell his attacks from other monsters'
local mag_params = {}
function GR.note_mag_param(hi)
    if not hi or not owner_actor_fn or not owner_actor_fn(hi) then return end
    local ok, ad = pcall(hi.call, hi, "get_AttackData")
    if ok and ad then mag_params[ad:get_address()] = clock() end
end
function GR.is_mag_param(prm)
    if not prm then return false end
    local t0 = mag_params[prm:get_address()]
    return t0 ~= nil and clock() - t0 < 1.0
end
-- 0.12.77 (review): the clash flag was only cleared by the hunter's clash exit; a clash ended any other way (cart,
-- knocked out of it, quest end) left it on, skipping the positioning step of every later clash. Now it also ends
-- after 10 s, and when another monster's clash starts.
function GR.clash_on()
    if not GR.mag_clash then return false end
    if clock() - GR.mag_clash > 10 then
        log("power clash: clash flag timed out after 10 s (the hunter's clash never reported its end)")
        GR.mag_clash, GR.skips = nil, 0
        return false
    end
    return true
end

function GR.on_hit(s, victim_go, res)
    GR.hits_seen = (GR.hits_seen or 0) + 1
    if env.cfg.grab == false or (s.gr and s.gr.held) then return end
    local inside = in_window(s)
    if not inside then return end
    if victim_go then
        local ch = master_hunter()
        local go = ch and ch:call("get_GameObject")
        if not go or go:get_address() ~= victim_go:get_address() then return end
    end
    s.gr = s.gr or {}
    if res and (res.skill or res.invalid) then
        -- (user) only the Guard Up skill (the damage info's _IsSkillGuard) or a hit that did nothing stops the grab.
        -- 0.12.31: 0.12.27-0.12.30 also let any guard reaction stop it, and a perfect guard (TECHNICAL, 4) without
        -- Guard Up did (user log, HeatEndBite)
        if s.gr.guard_key ~= cur_key(s) then
            s.gr.guard_key = cur_key(s)
            log("grab: the bite was guarded (reaction %s%s%s), no grab", tostring(res.guard), res.skill and ", Guard Up" or "",
                res.invalid and ", damage invalidated" or "")
        end
        return
    end
    if res and (res.guard or 0) ~= 0 then
        log("grab: the bite met a guard (reaction %s) without Guard Up, grabbing anyway", tostring(res.guard))
    end
    s.gr.hit = true
    if not GR.logged_hit then GR.logged_hit = true; log("grab: the bite's hit on the hunter was seen (hit hook works)") end
end

-- ------------------------------------------------------------------ per tick
local function start_hold(s, why)
    local ch = master_hunter()
    local go, tr, cc = hunter_parts(ch)
    if not tr then log("grab: %s, but the hunter was not found", why); return end
    local w = CATCH[cur_key(s)]
    s.gr.held = { ch = ch, go = go, tr = tr, cc = cc, key = cur_key(s), till = w[2], t0 = clock() }
    s.gr.hit = nil
    log("grab: %s at motion %d,%d frame %.0f; holding until frame %d", why, s.bank, s.mid, s.frame, w[2])
end

-- 0.12.29 (user: slipped out of the grab and was blasted on the ground): the blast now goes off while the hunter is
-- still held, grab_fire_early frames before Rise's toss frame (the toss hit, HE bite set 7, starts ~4 frames before it
-- and threw them out of the mouth), at the spot we hold them; they stay held grab_hold_after s more so the blast
-- shell is out before they are let go.
local function fire_finisher(s, why)
    local h = s.gr.held
    if not h or h.fired then return end
    local m = SH.joint_world(s, "Tongue_02")
    local pos
    if m then
        local fx, fz = SH.facing(s)
        local fwd = env.cfg.grab_fwd or 0.0
        pos = { x = m.x + fx * fwd, y = m.y - (env.cfg.grab_drop or 1.0), z = m.z + fz * fwd }
    else
        local p = h.tr:call("get_Position")
        pos = { x = p.x, y = p.y, z = p.z }
    end
    local p = h.tr:call("get_Position")
    local off = math.sqrt((p.x - pos.x) ^ 2 + (p.y - pos.y) ^ 2 + (p.z - pos.z) ^ 2)
    h.blast_pos = pos
    local bp = { x = pos.x, y = pos.y + (env.cfg.grab_blast_up or 1.0), z = pos.z }
    local ok
    if HEAVY[h.key] and SH.blast_uid then
        ok = SH.blast_uid(s, "heavy", bp, "grab finisher (HeatEndBite)", "mine")
    else
        ok = SH.blast_at(s, "GrappleBurstLast", bp, "grab finisher", "mine")
    end
    h.fired = clock()
    log("grab: finisher %s (%s) at frame %.0f, %.1f s into the hold; hunter %.2f m from the hold point",
        ok and "fired" or "FAILED (no shell)", why, s.frame or -1, clock() - h.t0, off)
end

local function release(s, why)
    local h = s.gr.held
    if not h.fired then fire_finisher(s, why) end
    s.gr.held = nil
    s.gr.released_t = clock()
    log("grab: released (%s) after %.1f s", why, clock() - h.t0)
end

function GR.tick(s)
    s.gr = s.gr or {}
    local g = s.gr
    if env.cfg.grab == false then g.held, g.hit = nil, nil; return end
    local inside = in_window(s)
    if not g.held then
        -- 0.12.27 (user): grabbed if and only if the bite really hit: not with i-frames (no hit at all) and not when
        -- Guard Up guarded it (GR.on_hit drops those). The hit comes from the hunter's guard check
        -- (cHunterStockDamage.checkGuard, GR.install). Only if that hook never reported anything does it fall back to
        -- reach, and then only when the hunter also lost at least grab_min_drop HP in the window (so dodges and guards
        -- don't count). The test checkbox still catches on reach alone.
        if inside and not g.win_key then g.win_key, g.hp0 = cur_key(s), hunter_hp() end
        if inside and g.hit then
            start_hold(s, "bite caught the hunter")
        elseif inside and not g.tested_key and s.frame >= (CATCH_FROM[cur_key(s)] or 0)
            and (env.cfg.grab_test or not GR.guard_hook_seen) then
            local m = SH.joint_world(s, "Tongue_02")
            local ch = master_hunter()
            local _, tr = hunter_parts(ch)
            local p = tr and tr:call("get_Position")
            local hp = hunter_hp()
            local drop = (g.hp0 and hp) and (g.hp0 - hp) or 0
            if m and p then
                local d = math.sqrt((m.x - p.x) ^ 2 + (m.z - p.z) ^ 2)
                local reach = env.cfg.grab_test and 5.0 or (env.cfg.grab_reach or 3.0)
                local hurt = env.cfg.grab_test or drop >= (env.cfg.grab_min_drop or 5)
                if d <= reach and math.abs(m.y - p.y) < 4.0 and hurt then
                    g.tested_key = cur_key(s)
                    start_hold(s, string.format("%s catch (%.1f m from the mouth, hunter lost %.0f HP)",
                        env.cfg.grab_test and "TEST MODE" or "reach", d, drop))
                end
            end
        end
        if not inside then g.hit, g.tested_key, g.win_key, g.hp0, g.guard_key = nil, nil, nil, nil, nil end
        return
    end
    local h = g.held
    if cur_key(s) ~= h.key then release(s, "motion changed"); return end
    if clock() - h.t0 > 8 then release(s, "safety timeout"); return end
    local toss = (TOSS[h.key] or (h.till - 5)) - (env.cfg.grab_fire_early or 0)
    if not h.fired and s.frame >= toss then fire_finisher(s, "Rise's toss hit") end
    -- 0.12.38 (user: the finisher landed after the fling): after the finisher is fired the hunter stays held until
    -- its hit actually reaches them (stockDamageDetail, GR.finisher_hit), so the blast and the fling are one moment;
    -- 0.4 s at most if the hit never comes
    if h.fired and (h.fin_hit or clock() - h.fired >= (env.cfg.grab_hold_max_after or 0.4)) then
        release(s, h.fin_hit and "finisher hit" or "finisher out (no hit seen)"); return
    end
    if s.frame >= h.till + 10 then release(s, "past Rise's toss frame"); return end
    local m = SH.joint_world(s, "Tongue_02")
    if not m then return end
    -- did the last placement stick? (the game may move the hunter back between our ticks)
    if h.last and (h.drift_logs or 0) < 12 then
        local p = h.tr:call("get_Position")
        local d = math.sqrt((p.x - h.last.x) ^ 2 + (p.y - h.last.y) ^ 2 + (p.z - h.last.z) ^ 2)
        if d > 0.3 then
            h.drift_logs = (h.drift_logs or 0) + 1
            log("grab: hunter moved %.2f m away from where we put them since the last tick (frame %.0f, %.2f m up)", d,
                s.frame or -1, p.y - h.last.y)
        end
    end
    local fx, fz = SH.facing(s)
    local fwd = env.cfg.grab_fwd or 0.0
    h.last = { x = m.x + fx * fwd, y = m.y - (env.cfg.grab_drop or 1.0), z = m.z + fz * fwd }
    place_hunter(h, h.last)
end

-- the hunter's own late update can move them after us; put them back on the mouth there too
local function hunter_late()
    for _, s in pairs(env.actors or {}) do
        if live(s) and s.gr and s.gr.held then
            local m = SH.joint_world(s, "Tongue_02")
            if m then
                local fx, fz = SH.facing(s)
                local fwd = env.cfg.grab_fwd or 0.0
                place_hunter(s.gr.held, { x = m.x + fx * fwd, y = m.y - (env.cfg.grab_drop or 1.0), z = m.z + fz * fwd })
            end
        end
    end
end

-- the hunter's own hit handlers: any app.HunterCharacter method taking an app.HitInfo. When Magnamalo is the
-- attack owner, tell on_hit.
local function hook_hunter_hits()
    local t = sdk.find_type_definition("app.HunterCharacter")
    if not t then return end
    local hit_t = sdk.find_type_definition("app.HitInfo")
    local hooked = {}
    for _, m in ipairs(t:get_methods()) do
        local okp, params = pcall(m.get_param_types, m)
        if okp and params then
            for i, pt in ipairs(params) do
                if pt == hit_t or (pt.get_full_name and pt:get_full_name() == "app.HitInfo") then
                    local argi = i + 2          -- args[1] thread, args[2] this, then the parameters
                    sdk.hook(m, function(args)
                        local hi = sdk.to_managed_object(args[argi])
                        if not hi then return end
                        local ok, ao = pcall(hi.get_field, hi, "<AttackOwner>k__BackingField")
                        if not ok or not ao then return end
                        local me = sdk.to_managed_object(args[2])
                        for _, s in pairs(env.actors or {}) do
                            if s and s.go and ao:get_address() == s.go:get_address() then
                                GR.hit_hook = true
                                local okg, go = pcall(me.call, me, "get_GameObject")
                                if okg and go then pcall(GR.on_hit, s, go) end
                            end
                        end
                    end, nil)
                    hooked[#hooked + 1] = m:get_name()
                    break
                end
            end
        end
    end
    log("grab: hooked %d hunter hit handler(s): %s", #hooked, table.concat(hooked, ", "))
end

-- 0.12.27: the hunter's guard check, app.cHunterStockDamage.checkGuard(HitInfo, cHunterDamageInfo). After it the damage
-- info says whether the hit was guarded (_GuardReaction, 0 = NONE), by a skill guard (_IsSkillGuard: Guard Up) or
-- invalidated. A hunter with i-frames is never hit, so this never runs for them. Also logs the power-clash check
-- (checkGuardReactionBlock) for Magnamalo's attacks.
local function owner_actor(hi)
    if not hi then return nil end
    local gos = {}
    for _, m in ipairs({ "getActualAttackOwner", "get_AttackOwner" }) do
        local ok, go = pcall(hi.call, hi, m)
        if ok and go then gos[#gos + 1] = go end
    end
    for _, s in pairs(env.actors or {}) do
        if s and s.go then
            local a = s.go:get_address()
            for _, go in ipairs(gos) do
                if go:get_address() == a then return s end
            end
        end
    end
    return nil, gos[1]
end
owner_actor_fn = owner_actor
local hit_logs = 0
local function prog_name(s) return s and s.ms and s.ms.prog and s.ms.prog.p and s.ms.prog.p.name or nil end
local function hook_guard_check()
    local t = sdk.find_type_definition("app.cHunterStockDamage")
    if not t then log("grab: app.cHunterStockDamage not found"); return end
    local m = t:get_method("checkGuard")
    if m then
        sdk.hook(m, function(args)
            local st = thread.get_hook_storage()
            st.hi = sdk.to_managed_object(args[3])
            st.di = sdk.to_managed_object(args[4])
            st.me = sdk.to_managed_object(args[2])
            GR.note_mag_param(st.hi)
        end, function(rv)
            local st = thread.get_hook_storage()
            local s, other = owner_actor(st.hi)
            local di = st.di
            if not di then return rv end
            local function f(n) local ok, v = pcall(di.get_field, di, n); return ok and v or nil end
            local res = { guard = f("_GuardReaction") or 0, skill = f("_IsSkillGuard"), invalid = f("_IsInvalidatedDamage") }
            if hit_logs < 12 then
                hit_logs = hit_logs + 1
                local name = "?"
                if s then name = "Magnamalo" elseif other then pcall(function() name = other:call("get_Name") end) end
                log("hunter hit: by %s, guard reaction %s%s%s, damage %.1f", name, tostring(res.guard),
                    res.skill and " (skill guard)" or "", res.invalid and " (invalidated)" or "", tonumber(f("_TotalDamage")) or -1)
            end
            if s then
                GR.guard_hook_seen = true
                if stock_is_master(st.me) then pcall(GR.on_hit, s, nil, res) end
                if res.guard == 6 then log("power clash: the hunter's guard turned into a clash (BLOCK)") end
            end
            return rv
        end)
        log("grab: hooked cHunterStockDamage.checkGuard")
    end
    -- 0.12.29: checkGuard never ran for the hunter's hits in the 0.12.28 log (no "hunter hit" lines at all), so the
    -- damage stock itself is hooked too: stockDamageDetail(HitInfo) for every hit taken, then the applied damage info
    local md = t:get_method("stockDamageDetail")
    if md then
        sdk.hook(md, function(args)
            local st = thread.get_hook_storage()
            st.shi = sdk.to_managed_object(args[3])
            st.sme = sdk.to_managed_object(args[2])
            st.skipped = nil
            st.master = stock_is_master(st.sme)
            GR.note_mag_param(st.shi)
            -- 0.12.38 (user: the rolling bite dropped them early): while a hunter is held, Magnamalo's other hits
            -- (the rolling bite's own repeating bite hit, HeatEndBite's mines) are dropped so only the finisher
            -- reaches them; the bite's second hit at f75 knocked the hunter out of the mouth in the log
            local s = owner_actor(st.shi)
            local h = s and st.master and s.gr and s.gr.held
            if h and env.cfg.grab_shield ~= false then
                if h.fired then
                    h.fin_hit = true
                else
                    h.shielded = (h.shielded or 0) + 1
                    if h.shielded <= 3 then log("grab: blocked another Magnamalo hit on the held hunter") end
                    st.skipped = true
                    return sdk.PreHookResult.SKIP_ORIGINAL
                end
            end
        end, function(rv)
            if thread.get_hook_storage().skipped then return rv end
            local st = thread.get_hook_storage()
            local s, other = owner_actor(st.shi)
            local me = st.sme
            local di
            if me then
                local ok, v = pcall(me.call, me, "get_ApplyDamageInfo")
                if ok then di = v end
            end
            local function f(n) if not di then return nil end local ok, v = pcall(di.get_field, di, n); return ok and v or nil end
            local res = { guard = f("_GuardReaction") or 0, skill = f("_IsSkillGuard"), invalid = f("_IsInvalidatedDamage") }
            -- 0.12.68: the attack's own data (attack value, guard break) and the hunter's weapon
            local ad
            if st.shi then local ok, v = pcall(st.shi.call, st.shi, "get_AttackData"); if ok then ad = v end end
            local function af(n) if not ad then return nil end local ok, v = pcall(ad.get_field, ad, n); return ok and v or nil end
            local tgb = af("_IsTechGuardBreak") == true
            local wt
            if me then pcall(function() wt = me:call("get_Hunter"):call("get_WeaponType") end) end
            -- 0.12.67 only logged the first 12 hits of the hunt; Magnamalo's hits are logged up to 80
            if hit_logs < 12 or (s and hit_logs < 80) then
                hit_logs = hit_logs + 1
                local name = "?"
                if s then name = "Magnamalo" elseif other then pcall(function() name = other:call("get_Name") end) end
                log("hunter hit (stock): by %s%s, guard reaction %s%s%s, damage %.1f%s; attack %s%s, blast %s, weapon %s", name,
                    s and (" in " .. tostring(prog_name(s) or s.action)) or "",
                    tostring(res.guard), res.skill and " (skill guard)" or "", res.invalid and " (invalidated)" or "",
                    tonumber(f("_TotalDamage")) or -1, di and "" or ", no damage info",
                    tostring(af("_Attack")), tgb and " (breaks counters)" or "", tostring(f("_BlastDamage")), tostring(wt))
            end
            -- 0.12.69 (user: BackBiteExplosion's hit was replaced by the blastblight flinch; a guarded dive's knockback
            -- too, a moment later): the blight's own flinch overrides the hit's reaction. BackBiteExplosion's hits now
            -- carry no blast build-up (cfg bite_no_blast).
            if s and di and env.cfg.bite_no_blast ~= false and prog_name(s) == "BackBiteExplosion" then
                local b0 = tonumber(f("_BlastDamage")) or 0
                if b0 > 0 then
                    pcall(di.set_field, di, "_BlastDamage", 0.0)
                    log("hunter hit: BackBiteExplosion's blast build-up %.1f removed", b0)
                end
            end
            if s then
                GR.guard_hook_seen = true
                -- 0.12.37 (user: a HeatEndBite grab dropped them again): the bite met a guard/counter without Guard
                -- Up (reaction 4), so the hunter kept their guard or counter move and slid 1-2 m a tick out of the
                -- mouth. During a grab bite, such a hit is turned into a plain hit (reaction NONE), so they take the
                -- bite's reaction and can be held like any other grabbed hunter.
                if di and st.master and res.guard ~= 0 and not res.skill and not res.invalid and GR.in_grab_window
                    and GR.in_grab_window(s) and env.cfg.grab_unguard ~= false then
                    pcall(di.set_field, di, "_GuardReaction", 0)
                    log("grab: bite met a guard (reaction %s) without Guard Up -> counted as a clean hit", tostring(res.guard))
                    res.guard = 0
                end
                if st.master then pcall(GR.on_hit, s, nil, di and res or nil) end
                -- 0.12.78 (review): the dive-hit ember goes off at the player, so only for hits on the player
                if GR.on_any_hit and st.master then pcall(GR.on_any_hit, s, res) end
            end
            return rv
        end)
        log("grab: hooked cHunterStockDamage.stockDamageDetail")
    end
    -- 0.12.31 (user: no Guard Up, yet a perfect guard stopped the HeatEndBite): the bites are SKILL_GUARD (3) in the
    -- rcol, but the game reported a TECHNICAL (4) guard. The perfect-guard step, calcGuardReactionTech(param, reaction),
    -- may turn "not guarded" into a technical guard without checking the guard type. For a SKILL_GUARD attack it may
    -- now only keep or refine a guard the normal check already allowed (which Guard Up would): NONE stays NONE.
    -- calcGuardReaction is logged for those attacks so the next log shows which step lets the guard through.
    local function guard_type(prm)
        if not prm then return nil end
        local ok, v = pcall(prm.get_field, prm, "_GuardType")
        return ok and v or nil
    end
    local gt_logs = 0
    local match_logged = false
    local mt = t:get_method("calcGuardReactionTech")
    if mt then
        sdk.hook(mt, function(args)
            local st = thread.get_hook_storage()
            st.tprm = sdk.to_managed_object(args[3])
            st.tin = sdk.to_int64(args[4]) & 0xffffffff
        end, function(rv)
            local st = thread.get_hook_storage()
            local gt = guard_type(st.tprm)
            -- 0.12.77 (review: this ran for every monster, so vanilla Guard Up-only attacks lost their perfect guard):
            -- only for an attack param seen in one of Magnamalo's hits a moment ago
            if (gt == 3 or gt == 4) and not GR.is_mag_param(st.tprm) then gt = nil end
            if gt and not match_logged then match_logged = true; log("guard check: perfect-guard step matched to Magnamalo's attack") end
            if gt == 3 or gt == 4 then
                local out = sdk.to_int64(rv) & 0xffffffff
                if gt_logs < 12 then
                    gt_logs = gt_logs + 1
                    log("guard check (perfect guard step): skill-guard-only attack, reaction in %d -> out %d%s", st.tin or -1, out,
                        (st.tin == 0 and out ~= 0 and env.cfg.skill_guard_fix ~= false) and " -> forced back to 0 (no Guard Up)" or "")
                end
                if st.tin == 0 and out ~= 0 and env.cfg.skill_guard_fix ~= false then return sdk.to_ptr(0) end
            end
            return rv
        end)
        log("grab: hooked cHunterStockDamage.calcGuardReactionTech (Guard Up-only attacks)")
    end
    -- 0.12.100 (user): guarding one of his roars (the motions in shells_data M.roar: DetectionThreat, Angry_Normal and
    -- the Fury roar, both sides) is a heavy guard reaction too. Same mapping as the dive explosions; the roar's guard
    -- type, Guard Up rules and guard break are untouched.
    local function roar_key(s)
        local key = s and s.bank and s.bank >= 0 and ((s.bank << 12) | s.mid) or nil
        return key and ROAR_SD.roar and ROAR_SD.roar[key] and key or nil
    end
    local function anyone_roaring()
        if env.cfg.roar_heavy == false then return false end
        for _, s in pairs(env.actors or {}) do if roar_key(s) then return true end end
        return false
    end
    local mg = t:get_method("calcGuardReaction")
    if mg then
        sdk.hook(mg, function(args)
            local st = thread.get_hook_storage()
            st.gprm = sdk.to_managed_object(args[4])
            st.ghi = nil
            if next(HEAVY_SH.heavy_go) or anyone_roaring() then st.ghi = sdk.to_managed_object(args[3]) end
        end, function(rv)
            local st = thread.get_hook_storage()
            -- 0.12.88 (user): a guard against one of the hellfire dive's explosions is a heavy guard reaction, like the
            -- dive itself: S/M -> L (and the guard-point / power-guard S/M -> their L); technical guards, the clash and
            -- NONE are left alone
            if st.ghi then
                local hi = st.ghi
                st.ghi = nil
                local heavy = false
                if next(HEAVY_SH.heavy_go) then
                    for _, mname in ipairs({ "get_AttackOwner", "getActualAttackOwner" }) do
                        local ok, go = pcall(hi.call, hi, mname)
                        if ok and go and HEAVY_SH.is_heavy_go(go:get_address()) then heavy = "dive explosion"; break end
                    end
                end
                if not heavy and env.cfg.roar_heavy ~= false then
                    local s = owner_actor(hi)
                    local key = roar_key(s)
                    if key then heavy = string.format("roar (%d,%d)", key >> 12, key & 0xfff) end
                end
                if heavy then
                    local r = sdk.to_int64(rv) & 0xffffffff
                    local up = ({ [1] = 3, [2] = 3, [8] = 10, [9] = 10, [11] = 13, [12] = 13 })[r]
                    heavy_logs = heavy_logs + 1
                    if heavy_logs <= 12 then log("guard check: %s guarded, reaction %d -> %s", heavy, r, up and tostring(up) or "kept") end
                    if up then return sdk.to_ptr(up) end
                end
            end
            local gt = guard_type(st.gprm)
            if (gt == 3 or gt == 4) and gt_logs < 12 and GR.is_mag_param(st.gprm) then
                gt_logs = gt_logs + 1
                log("guard check (normal step): skill-guard-only attack -> reaction %d", sdk.to_int64(rv) & 0xffffffff)
            end
            return rv
        end)
    end
    local mb = t:get_method("checkGuardReactionBlock")
    if mb then
        sdk.hook(mb, function(args)
            local st = thread.get_hook_storage()
            st.bhi = sdk.to_managed_object(args[3])
            st.bre = sdk.to_int64(args[5]) & 0xff
        end, function(rv)
            local st = thread.get_hook_storage()
            local s = owner_actor(st.bhi)
            if not s and GR.mag_clash and (sdk.to_int64(rv) & 1) == 1 then
                -- 0.12.77 (review): a clash with another monster starts; it must get its positioning step
                log("power clash: another monster's clash started; Magnamalo's clash flag cleared")
                GR.mag_clash, GR.skips = nil, 0
            end
            if s then
                local ok = (sdk.to_int64(rv) & 1) == 1
                GR.clash_checks = (GR.clash_checks or 0) + 1
                if ok and env.cfg.power_clash == false then
                    -- 0.12.28: the panel toggle really turns the clash off now (the rcol flag alone can't be switched)
                    log("power clash: turned off in the panel, the guard stays a normal guard")
                    return sdk.to_ptr(0)
                end
                -- 0.12.39: the quick bites can clash now, and the clash pose itself is a bite; no second clash while
                -- one is running or for 1.5 s after it (the outcome flinch / growl)
                if ok and (s.clash or (s.clash_end and clock() - s.clash_end < 1.5)) then
                    log("power clash: already clashing, this hit is a normal guard")
                    return sdk.to_ptr(0)
                end
                if ok then
                    GR.mag_clash = clock()
                    GR.hunter_phase, GR.hunter_phase_name, GR.hunter_phase_t, GR.hunter_phase_changes = nil, nil, nil, 0
                end
                if GR.clash_checks <= 20 or ok then
                    log("power clash check: guard reaction %d, motion %d,%d -> %s", st.bre or -1, s.bank or -1, s.mid or -1,
                        ok and "CLASH" or "no clash")
                end
                if ok and env.flush then env.flush() end
            end
            return rv
        end)
        log("grab: hooked cHunterStockDamage.checkGuardReactionBlock (power clash diagnostics)")
    end
    -- 0.12.28 crash fix: the game crashed (access violation) in the hunter's side of the clash,
    -- acGuardBlock.adjustExpectPosition, called from cGuardReaction_Block.updateBlock, the first time a clash with
    -- Magnamalo really started. That step predicts where the monster's clash point will be from the monster's own
    -- clash data (EmParamCommon.cBlock._BlockPositionFixFrame), which Magnamalo does not have: Doshaguma's clash motions
    -- are not on its skeleton. So during a clash with Magnamalo the step is skipped and reports "done"; the hunter
    -- keeps the position the rest of the clash code (adjustConstPosition, on the Block point at Head_00) gives them.
    local ta = sdk.find_type_definition("app.PlayerCommonActionComponent.acGuardBlock")
    local ma = ta and ta:get_method("adjustExpectPosition")
    if ma then
        sdk.hook(ma, function(args)
            if GR.clash_on() then
                local st = thread.get_hook_storage(); st.skipped = true
                GR.skips = (GR.skips or 0) + 1
                if GR.skips == 1 then log("power clash: skipped the hunter's expected-position step (crash guard)"); if env.flush then env.flush() end end
                return sdk.PreHookResult.SKIP_ORIGINAL
            end
        end, function(rv)
            local st = thread.get_hook_storage()
            if st.skipped then st.skipped = nil; return sdk.to_ptr(1) end
            return rv
        end)
        log("grab: hooked acGuardBlock.adjustExpectPosition (clash crash guard)")
    end
    local tb = sdk.find_type_definition("app.WpCommonActions.cGuardReaction_Block")
    -- 0.12.56 (user clip: Magnamalo's bite reached its clash pose ~0.2 s before the hunter's struggle began, then the
    -- hunter snapped into the mouth): watch the hunter's clash action's own PHASE field (found by type at run time,
    -- with the enum's names) so the monster's bite can run until the hunter's struggle really starts.
    -- GR.hunter_phase / GR.hunter_phase_t (os.clock of the last change) / GR.hunter_phase_name.
    local phase_field, phase_names = {}, nil
    local function find_phase_field(td)
        local key = td:get_full_name()
        if phase_field[key] ~= nil then return phase_field[key] end
        local found = false
        local t2 = td
        while t2 and not found do
            for _, f in ipairs(t2:get_fields() or {}) do
                local ft = f:get_type()
                local fn = ft and ft:get_full_name() or ""
                if not f:is_static() and fn:find("cGuardReaction_Block.PHASE", 1, true) then
                    found = f
                    if not phase_names then
                        phase_names = {}
                        for _, ef in ipairs(ft:get_fields() or {}) do
                            if ef:is_static() then
                                local okv, v = pcall(ef.get_data, ef, nil)
                                if okv and type(v) == "number" then phase_names[v] = ef:get_name() end
                            end
                        end
                    end
                    log("power clash: hunter clash phase field %s.%s", t2:get_full_name(), f:get_name())
                    break
                end
            end
            t2 = t2:get_parent_type()
        end
        phase_field[key] = found
        if not found then log("power clash: no PHASE field on %s (bite timing falls back to the clock)", key) end
        return found
    end
    local function watch_phase(args)
        if not GR.clash_on() then return end
        local ok, err = pcall(function()
            local obj = sdk.to_managed_object(args[2])
            if not obj then return end
            local f = find_phase_field(obj:get_type_definition())
            if not f then return end
            local v = f:get_data(obj)
            if type(v) ~= "number" then return end
            if v ~= GR.hunter_phase then
                local name = phase_names and phase_names[v] or tostring(v)
                log("power clash: hunter phase %s -> %s at %.2f s", tostring(GR.hunter_phase_name or GR.hunter_phase or "start"),
                    name, clock() - GR.mag_clash)
                GR.hunter_phase, GR.hunter_phase_name, GR.hunter_phase_t = v, name, clock()
                GR.hunter_phase_changes = (GR.hunter_phase_changes or 0) + 1
            end
        end)
        if not ok and not GR.phase_err then GR.phase_err = true; log("power clash: phase watch failed: %s", tostring(err)) end
    end
    local watched = 0
    for _, nm in ipairs({ "updateBlock", "doUpdate" }) do
        local mu = tb and tb:get_method(nm)
        if mu then
            local okh = pcall(sdk.hook, mu, PF.wrap("hook: hunter guard updates", watch_phase), nil)
            if okh then watched = watched + 1; log("grab: hooked cGuardReaction_Block.%s (clash phase watch)", nm) end
        end
    end
    if watched == 0 then log("grab: no cGuardReaction_Block update method to watch") end
    local mx = tb and tb:get_method("doExit")
    if mx then
        sdk.hook(mx, nil, function(rv)
            if GR.mag_clash then
                log("power clash: the hunter's clash ended after %.1f s", clock() - GR.mag_clash)
                GR.mag_clash, GR.skips = nil, 0
                if env.flush then env.flush() end
            end
            return rv
        end)
    end
end

function GR.install(e, sh)
    env, SH = e, sh
    local okg, errg = pcall(hook_guard_check)
    if not okg then log("grab: guard check hook failed: %s", tostring(errg)) end
    local okd, errd = pcall(GR.hook_grab_damage)
    if not okd then log("grab: damage hook failed: %s", tostring(errd)) end
    -- 0.12.28: the 13 HunterCharacter hit-handler hooks (0.12.24) are no longer installed: the guard check above sees
    -- the same hits with the guard result, and the old hooks could start a grab on a hit Guard Up had guarded
    if env.cfg.grab_old_hooks then
        local okh, err = pcall(hook_hunter_hits)
        if not okh then log("grab: hunter hit hooks failed: %s", tostring(err)) end
    end
    local t = sdk.find_type_definition("app.HunterCharacter")
    local m = t and (t:get_method("doLateUpdateEnd()") or t:get_method("doLateUpdateEnd"))
    if m then
        sdk.hook(m, nil, PF.wrap("hook: hunter updates", function(rv) pcall(hunter_late); return rv end))
        log("grab: hooked HunterCharacter.doLateUpdateEnd")
    else
        log("grab: HunterCharacter.doLateUpdateEnd not found; holding from Magnamalo's update only")
    end
end

return GR
