-- Magnamalo port: the hellfire state (0.12.0), rebuilt from Rise's em089 unique data.
--
-- Rise (snow.enemy.em089.Em089GasBuildingUpController, em089_unique_data / em089_00_datatune):
--   * Clad parts (鬼火まとい): OnibiExpand / the anger roar coat the face, arms or tail in hellfire. A clad part
--     uses its hellfire hitzone (the Rise bonus shape; here the part's Custom1 meat), glows, and is used up by the
--     attack it steered. Enough damage to a clad part cancels it ("onibi cancel": a burst at the part, +30 gas).
--     Rise thresholds (MultiPartsDamage001-003): arms 200/200/400/600, face 200/200/400/500, tail 150/150/250/350.
--   * Fury: below 65 % HP (Master Rank) the back spines open for good; the anger-start routine then plays the
--     Fury expand roar (every part clad) and the gas starts building (it starts at 30 %).
--   * Gas: +0.5/s (+1.0/s angry), +30 per onibi cancel, max 100. Full gas -> unique interrupt LargeBreath, whose
--     Em089_RaiseGasBuildingLevelTrack (frame 180) switches to the Critical ("pink") stage for 50 s.
--   * Pink stage: every hellfire part glows pink and counts damage (MultiPartsDamage000: 180/400/600/800 over the
--     whole body, escalating per topple). Reaching it -> GasBreakDown (Damage 5, motion 03_076): the gas detonates
--     at frame 30 (Em089_DetonateGasTrack) and Magnamalo is toppled. Time out instead -> unique interrupt GasBurst
--     (the leaping burst), whose Em089_BurstEndProcessTrack ends the stage.
-- Rise vitals are converted to Wilds damage as a share of Rise's base HP (4500) times this monster's max HP, times
-- the panel's hellfire toughness (default 0.5: Master Rank multiplies HP about twice as much as part vitals).

local D = require("magnamalo_port.moveset_data")
local SH = require("magnamalo_port.shells")
local HF = {}
local env
local function log(fmt, ...) env.log(string.format(fmt, ...)) end

local U = {
    fury_hp = 65.0, gas_max = 100.0, gas_start = 30.0, auto_normal = 0.5, auto_anger = 1.0, cancel_gain = 30.0,
    crit_time = 50.0, rise_hp = 4500.0, self_dmg = 1.75, self_dmg_crit = 3.0,
    topple = { 180, 400, 600, 800 },
    cancel = { arm = { 200, 200, 400, 600 }, face = { 200, 200, 400, 500 }, tail = { 150, 150, 250, 350 } },
}
HF.U = U
-- Wilds part index (Em1089_00_Param_Parts) -> hellfire key; and the joints Rise puts the onibi VFX on
local PART_KEY = { [0] = "face", [2] = "arm", [3] = "arm", [4] = "back", [5] = "tail" }
local KEY_PARTS = { face = { 0 }, arm = { 2, 3 }, tail = { 5 }, back = { 4 } }
local AURAS = {
    face = { { "face", "Chin_00" } },
    -- 0.12.13: on the forearm blades (Rise's arm hellfire coats the blades). L/R_Arm_03_S is a helper joint at the
    -- paw: the soulfire orb read fine there, but the Nu Udra flames burned on the ground beside the hands (user shot).
    -- 0.12.13: the paw joints (L/R_Arm_03, up to 0.12.12) sit at ground level, so the arm flames burned on the
    -- ground beside the paws (user screenshot); they now sit on the forearm, between elbow and wrist, a little up
    arm = { { "armL", "L_Arm_02>L_Arm_03", 0, 0.3, 0 }, { "armR", "R_Arm_02>R_Arm_03", 0, 0.3, 0 } },
    tail = { { "tail", "Tail_04" } },
    back = { { "back", "Spine_01", 0, 1.2, 0 } },
}
local MEAT_NORMAL, MEAT_CUSTOM1 = 0, 2
local IDS = { "face", "arm", "tail", "back" }

local function now(s) return s.ms.clock end
local F = require("magnamalo_port.fast")
-- 0.12.90: his health manager is kept (shared with the moveset's) and read through cached methods
local function health(s)
    s._hpm = s._hpm or s.character:call("get_HealthMgr")
    local h = F.of(s, "_hpm")
    if not h then return nil end
    return h.obj, h.call("get_Health"), h.call("get_MaxHealth")
end
local function to_hp(s, rise_vital)
    local _, _, mx = health(s)
    return rise_vital / U.rise_hp * (mx or 30000) * (env.cfg.hf_scale or 0.5)
end

local function state(s)
    if not s.hf then
        s.hf = { fury = false, level = 0, gas = 0, crit_left = 0, crit_dmg = 0, topples = 0, cancels = {},
                 pdmg = {}, meat = {}, saved_meat = {}, logs = 0 }
    end
    return s.hf
end
HF.state = state

-- ------------------------------------------------------------------ clad parts
-- Rise OnibiPartsStatus: 0 keep, 1 on, 2 off.
function HF.apply_parts(s, parts, why)
    if not parts then return end
    local hf = state(s)
    local list = {}
    for k, v in pairs(parts) do
        if v == 1 then
            s.ms.parts[k] = now(s) + env.cfg.hellfire_time; hf.pdmg[k] = 0; list[#list + 1] = k .. " on"
        elseif v == 2 then
            s.ms.parts[k] = nil; list[#list + 1] = k .. " off"
        end
    end
    if #list > 0 then log("hellfire: clad parts (%s): %s", why or "?", table.concat(list, ", ")) end
end
-- 0.12.53 (user clip: a grab blinked every coat off): Rise's heat-end attacks spend the coats they use, and the
-- grabs (HeatEndBite*, RotationHeatEndBite) are heat-end attacks. The grabs now keep them (cfg.grab_keep_coats), and
-- nothing spends a coat during the pink stage.
local GRAB_PROGS = { HeatEndBite = true, HeatEndBiteLong = true, RotationHeatEndBite_Phase1 = true }
function HF.consume(s, k, why)
    if env.cfg.grab_keep_coats ~= false and why and (GRAB_PROGS[why] or why:match("^HeatEndBite")) then return end
    if (state(s).level or 0) >= 2 then return end
    if s.ms.parts[k] then
        s.ms.parts[k] = nil
        log("hellfire: %s coat spent by %s", k, why or "a hellfire attack")
    end
end
local function clad(s, k)
    local t = s.ms.parts[k]
    return t ~= nil and now(s) < t
end

-- ------------------------------------------------------------------ hitzones
local function dmg_parts(s)
    local ctx = s.em
    local parts = ctx and ctx:get_field("Parts")
    return parts and parts:get_field("_DmgParts")
end
local function set_meat(s, idx, custom)
    local hf = state(s)
    local arr = dmg_parts(s)
    local p = arr and arr:get_element(idx)
    if not p then return end
    local cur = p:call("get_MeatSlot")
    if custom then
        if cur ~= MEAT_CUSTOM1 then
            hf.saved_meat[idx] = cur
            p:call("changeMeat(app.user_data.EmParamParts.MEAT_SLOT)", MEAT_CUSTOM1)
        end
    elseif cur == MEAT_CUSTOM1 then
        p:call("changeMeat(app.user_data.EmParamParts.MEAT_SLOT)", hf.saved_meat[idx] or MEAT_NORMAL)
    end
end

-- ------------------------------------------------------------------ body glow (pink stage)
local GLOW_MATS = { body_00 = true, eye_00 = true }
local function glow_bind(s)
    local hf = state(s)
    if hf.glow ~= nil then return hf.glow end
    hf.glow = false
    local mesh = s.mesh or s.go:call("getComponent(System.Type)", sdk.typeof("via.render.Mesh"))
    if not mesh then return false end
    local g = { mesh = mesh, mats = {} }
    for m = 0, mesh:call("get_MaterialNum") - 1 do
        local name = mesh:call("getMaterialName(System.UInt32)", m)
        if name and GLOW_MATS[tostring(name)] then
            local vars = {}
            for v = 0, mesh:call("getMaterialVariableNum(System.UInt32)", m) - 1 do
                local vn = tostring(mesh:call("getMaterialVariableName(System.UInt32, System.UInt32)", m, v))
                if vn == "Emissive_Color" or vn == "Emissive_Intensity" or vn == "Emissive_Power" then vars[vn] = v end
            end
            if vars.Emissive_Color and vars.Emissive_Intensity then g.mats[#g.mats + 1] = { m = m, v = vars, name = tostring(name) } end
        end
    end
    if #g.mats == 0 then log("hellfire: no emissive material parameters found; the pink glow is off"); return false end
    local names = {}
    for _, x in ipairs(g.mats) do names[#names + 1] = x.name end
    log("hellfire: glow on materials %s", table.concat(names, ", "))
    hf.glow = g
    return g
end
local F4 = "setMaterialFloat(System.UInt32, System.UInt32, via.Float4)"
local F1 = "setMaterialFloat(System.UInt32, System.UInt32, System.Single)"
local function glow_set(s, r, g_, b, intensity, power)
    local g = glow_bind(s)
    if not g then return end
    -- 0.12.90: through cached methods (6 material writes every other frame while he glows)
    if not g.mh or not rawequal(g.mh.obj, g.mesh) then g.mh = F.bind(g.mesh) end
    local call = g.mh.call
    local col = Vector4f.new(r, g_, b, 1.0)
    for _, x in ipairs(g.mats) do
        call(F4, x.m, x.v.Emissive_Color, col)
        call(F1, x.m, x.v.Emissive_Intensity, intensity)
        if x.v.Emissive_Power then call(F1, x.m, x.v.Emissive_Power, power) end
    end
end
local function glow_tick(s)
    local hf = state(s)
    local want
    if env.cfg.hf_glow ~= false then
        if hf.level == 2 then
            local pulse = 0.5 + 0.5 * math.sin(now(s) * 5.0)
            want = { 1.0, 0.3, 0.75, 1.0 + pulse * 1.5, env.cfg.hf_glow_power or 3.0 }
        else
            -- 0.12.1: a clad part also lights the body (the orb stand-ins barely show; see NOTES), and the gas
            -- build-up brightens it further
            local k = hf.level == 1 and math.min(1, hf.gas / U.gas_max) or 0
            local c = 0
            if env.cfg.hf_clad_glow ~= false then
                for _, key in ipairs({ "face", "arm", "tail" }) do if clad(s, key) then c = c + 1 end end
            end
            local lit = math.max(k, c > 0 and (0.45 + 0.1 * c) or 0)
            if lit > 0 then
                local pulse = 0.5 + 0.5 * math.sin(now(s) * (1.5 + 3 * lit))
                want = { 0.65, 0.35, 1.0, 1.0 + lit * (0.5 + pulse * 0.6), (env.cfg.hf_glow_power or 3.0) * lit }
            end
        end
    end
    if want then
        -- 0.12.86: written every other frame (the pulse is slow enough that 30 updates a second look the same)
        hf.glow_n = (hf.glow_n or 0) + 1
        if not hf.glowing or hf.glow_n % 2 == 0 then glow_set(s, want[1], want[2], want[3], want[4], want[5]) end
        hf.glowing = true
    elseif hf.glowing then
        glow_set(s, 1.0, 1.0, 1.0, 1.0, 0.0); hf.glowing = false      -- the mdf2's own values
    end
end

-- ------------------------------------------------------------------ the state machine
local function cancel_threshold(s, k)
    local hf = state(s)
    local t = U.cancel[k]
    if not t then return math.huge end
    return to_hp(s, t[math.min((hf.cancels[k] or 0) + 1, #t)])
end
local function topple_threshold(s)
    local hf = state(s)
    -- 0.12.14: a share of max HP (user: 10 %; Rise's 180-800 vitals came to ~2.6 % here, far too easy), plus an
    -- optional step per earlier topple (Rise escalates); panel "Pink-stage topple: % of max HP"
    local _, _, mx = health(s)
    local pct = (env.cfg.hf_topple_pct or 10) + (env.cfg.hf_topple_step or 0) * hf.topples
    return (mx or 30000) * pct / 100
end

local function add_gas(s, v, why)
    local hf = state(s)
    if hf.level ~= 1 then return end
    local before = hf.gas
    hf.gas = math.min(U.gas_max, hf.gas + v)
    if why then log("hellfire: gas %.0f -> %.0f (%s)", before, hf.gas, why) end
end

local function start_fury(s, why)
    local hf = state(s)
    if hf.fury then return end
    hf.fury = true
    hf.level, hf.gas = 1, U.gas_start
    log("hellfire: FURY (%s): back spines open, gas building from %.0f", why, hf.gas)
    -- Rise checks Fury in the anger-start routine (em089_act_103): Fury expand roar, every part clad
    s.ms.interrupt = "em089_act_103"
end

local function start_critical(s, why)
    local hf = state(s)
    -- 0.12.66 (user): damage dealt in a pink stage that timed out (Gas Burst) carries over to the next one, until
    -- a topple lands (then it starts from 0 again); cfg.hf_topple_carry
    local carry = (env.cfg.hf_topple_carry ~= false) and (hf.carry or 0) or 0
    hf.level, hf.crit_left, hf.crit_dmg, hf.breathing = 2, U.crit_time, carry, false
    hf.gas = U.gas_max
    log("hellfire: PINK STAGE (%s) for %.0f s; topple after %.0f damage%s", why, U.crit_time, topple_threshold(s),
        carry > 0 and string.format(" (%.0f carried over, %.0f to go)", carry, math.max(0, topple_threshold(s) - carry)) or "")
end

local function end_critical(s, why)
    local hf = state(s)
    if hf.level ~= 2 and not hf.bursting then return end
    if why ~= "detonated" and (hf.crit_dmg or 0) > (hf.carry or 0) then
        hf.carry = hf.crit_dmg
        log("hellfire: %.0f topple damage kept for the next pink stage", hf.carry)
    end
    hf.level, hf.gas, hf.crit_left, hf.bursting, hf.crit_dmg = (hf.fury and 1 or 0), 0, 0, false, 0
    log("hellfire: pink stage over (%s); gas 0", why)
end

local function detonate(s, why)
    local hf = state(s)
    hf.topples = hf.topples + 1
    hf.toppling = true
    hf.carry = 0
    log("hellfire: GAS BREAK (%s): topple #%d", why, hf.topples)
    end_critical(s, "detonated")
    -- the detonation spends every coat: all parts go back to their normal hitzones and lose their auras/glow
    -- (the gas reservoir on the back stays a Fury part, but starts again from empty)
    local gone = {}
    for _, k in ipairs(IDS) do
        if k ~= "back" and s.ms.parts[k] then gone[#gone + 1] = k end
        if k ~= "back" then s.ms.parts[k] = nil end
        hf.pdmg[k] = 0
    end
    hf.meat_t = 0
    if #gone > 0 then log("hellfire: coats cleared by the gas break (%s)", table.concat(gone, ", ")) end
    s.ms.topple = true                       -- moveset: drop everything, play Damage 5 (GasBreakDown)
end

-- Rise track frames on whatever motion the body plays now
local function tracks_tick(s)
    local hf = state(s)
    if not s.bank or s.bank < 0 or not s.frame then return end
    local key = (s.bank << 12) | s.mid
    local frame = s.frame
    local prev = (hf.tkey == key) and hf.tprev or -1
    if frame + 0.5 < prev then prev = -1 end
    hf.tkey, hf.tprev = key, frame
    local function crossed(tbl) local f = tbl and tbl[key]; return f and f > prev and f <= frame end
    local H = D.hellfire or {}
    local prog = s.ms.prog
    if crossed(H.apply) and prog and prog.parts and not prog.parts_applied then
        prog.parts_applied = true
        HF.apply_parts(s, prog.parts, prog.p.name)
    end
    if crossed(H.raise) and hf.breathing then start_critical(s, "Large Breath") end
    if crossed(H.detonate) and hf.toppling then
        local h, hp, mx = health(s)
        local rate = (hf.det_crit ~= false) and U.self_dmg_crit or U.self_dmg
        local dmg = (mx or 0) * rate / 100 * (env.cfg.hf_self_damage or 1.0)
        if h and hp and dmg > 0 and hp - dmg > 1 then pcall(h.call, h, "addHealth(System.Single)", -dmg) end
        pcall(SH.burst_at, s, "Spine_01", "original2tailstapexplosion", "gas detonation")
        for _, j in ipairs({ "Chin_00", "L_Arm_03_S", "R_Arm_03_S", "Tail_04" }) do
            pcall(SH.burst_at, s, j, "original2tailstapexplosion", "gas detonation")
        end
        log("hellfire: detonation hits Magnamalo for %.0f (%.2f %% of max HP)", dmg, rate * (env.cfg.hf_self_damage or 1.0))
    end
    if crossed(H.burst_end) and hf.bursting then end_critical(s, "Gas Burst") end
end

-- called by the moveset when a program ends
function HF.program_ended(s, prog, why)
    local hf = state(s)
    if prog.p.cat == "Attack" and (prog.p.no == 41 or prog.p.no == 114) and hf.breathing then
        hf.breathing = false
        if hf.level == 1 then log("hellfire: Large Breath ended before the gas rose (%s); will try again", why) end
    end
    if prog.p.cat == "Attack" and prog.p.no == 66 and hf.bursting then end_critical(s, "Gas Burst " .. why) end
    if prog.p.cat == "Damage" and prog.p.no == 5 then hf.toppling = false end
end
function HF.program_started(s, cat, no)
    local hf = state(s)
    if cat == "Attack" and (no == 41 or no == 114) and hf.level == 1 and hf.gas >= U.gas_max then hf.breathing = true end
end

function HF.tick(s, dt)
    if env.cfg.hf_state == false then return end
    local hf = state(s)
    local t = now(s)
    local ms = s.ms
    local h, hp, mx = health(s)
    -- damage this tick (all parts): the pink stage's detonation counter
    if hp then
        local drop = hf.last_hp and (hf.last_hp - hp) or 0
        hf.last_hp = hp
        if drop > 0 and hf.level == 2 and not hf.toppling then
            hf.crit_dmg = hf.crit_dmg + drop
            if hf.crit_dmg >= topple_threshold(s) then detonate(s, string.format("%.0f damage in the pink stage", hf.crit_dmg)) end
        end
        if not hf.fury and mx and mx > 0 and hp / mx * 100 <= (env.cfg.hf_fury_hp or U.fury_hp) then
            start_fury(s, string.format("HP %.0f %%", hp / mx * 100))
        end
    end
    -- gas
    if hf.level == 1 and not hf.breathing then
        local rate = s.em:call("get_IsAngry") and U.auto_anger or U.auto_normal
        hf.gas = math.min(U.gas_max, hf.gas + rate * dt * (env.cfg.hf_gas_rate or 1.0))
        if hf.gas >= U.gas_max and not ms.interrupt and not ms.topple and not hf.toppling then
            hf.breathing = true                       -- unique interrupt LargeBreath
            ms.interrupt = "em089_act_209"
            log("hellfire: gas full: Large Breath")
        end
    elseif hf.level == 2 and not hf.bursting and not hf.toppling then
        hf.crit_left = hf.crit_left - dt
        if hf.crit_left <= 0 and not ms.interrupt then
            hf.bursting = true                        -- unique interrupt GasBurst
            ms.interrupt = "em089_act_023"
            log("hellfire: pink stage timed out: Gas Burst")
        end
    end
    -- the back holds gas (ガス溜まり（背中）) while it builds
    if hf.level >= 1 then ms.parts.back = t + 3600 else ms.parts.back = nil end
    pcall(tracks_tick, s)
    -- hitzones and auras follow the clad set (every part in the pink stage)
    for _, k in ipairs(IDS) do
        local on = clad(s, k) or hf.level == 2
        if hf.meat[k] ~= on or (on and (t - (hf.meat_t or 0)) > 1.0) then
            if hf.meat[k] ~= on and (hf.meat[k] ~= nil or on) then
                local left = s.ms.parts[k] and (s.ms.parts[k] - t) or nil
                log("hellfire: %s coat %s%s", k, on and "on" or "off",
                    on and (left and left < 1e8 and string.format(" (%.0f s left)", left) or (hf.level == 2 and " (pink stage)" or ""))
                       or (s.ms.parts[k] and " (timed out)" or ""))
            end
            hf.meat[k] = on
            for _, idx in ipairs(KEY_PARTS[k]) do
                local ok, err = pcall(set_meat, s, idx, on and env.cfg.hf_meat ~= false)
                if not ok and hf.logs < 5 then hf.logs = hf.logs + 1; log("hellfire: hitzone switch failed: %s", tostring(err)) end
            end
        end
        local aura = on and (k ~= "back" or hf.level == 2)
        -- Rise: purple coats; in Fury (and the pink stage) the coats burn pink
        -- 0.12.9: coat look 2 = Nu Udra's enraged flame (efx 955/956), 1 = Mizutsune soulfire (953/954)
        local hot = hf.fury or hf.level == 2
        local kind
        if true then          -- 0.12.15: the Mizutsune soulfire coat option was removed (user); Nu Udra flames only
            -- 0.12.10: panel toggle for Nu Udra's point light (efx 957/958 keep it; 955/956 do not)
            -- 0.12.86 (user, testing): coat lights on all coats (1), on the face coat only (2) or off (3)
            local mode = env.cfg.coat_lights or (env.cfg.hf_coat_light == false and 3 or 1)
            local lit = mode == 1 or (mode == 2 and k == "face")
            kind = (lit and "flame_lit" or "flame") .. (hot and "_pink" or "")
        else kind = hot and "aura_pink" or "aura" end
        for _, a in ipairs(AURAS[k]) do pcall(SH.aura, s, a[1], a[2], aura, a[3], a[4], a[5], kind) end
        if not on then hf.pdmg[k] = 0 end
    end
    if (t - (hf.meat_t or 0)) > 1.0 then hf.meat_t = t end
    pcall(glow_tick, s)
end

-- Wilds part damage -> onibi cancel on a clad part
local function on_part_damage(s, idx, dmg)
    local hf = state(s)
    local k = PART_KEY[idx]
    if hf.part_logs == nil then hf.part_logs = 0 end
    if hf.part_logs < 6 then hf.part_logs = hf.part_logs + 1; log("hellfire: part %d (%s) took %.1f", idx, tostring(k), dmg) end
    if not k or k == "back" or hf.level == 2 or not clad(s, k) then return end
    hf.pdmg[k] = (hf.pdmg[k] or 0) + dmg
    local need = cancel_threshold(s, k)
    if hf.pdmg[k] >= need then
        hf.cancels[k] = (hf.cancels[k] or 0) + 1
        s.ms.parts[k] = nil
        hf.pdmg[k] = 0
        log("hellfire: ONIBI CANCEL %s (%.0f damage, #%d)", k, need, hf.cancels[k])
        for _, a in ipairs(AURAS[k]) do pcall(SH.burst_at, s, a[2], "original2tailstapexplosion", "onibi cancel " .. k) end
        add_gas(s, U.cancel_gain, "onibi cancel " .. k)
    end
end

-- out of combat / dead: no auras, no glow (the state itself is kept for when the fight resumes)
function HF.stop(s)
    if not s.hf then return end
    for _, list in pairs(AURAS) do for _, a in ipairs(list) do pcall(SH.aura, s, a[1], a[2], false) end end
    if s.hf.glowing then pcall(glow_set, s, 1.0, 1.0, 1.0, 1.0, 0.0); s.hf.glowing = false end
end

function HF.status(s)
    local hf = s.hf
    if not hf then return "hellfire state: not started" end
    local parts = {}
    for _, k in ipairs({ "face", "arm", "tail" }) do
        if clad(s, k) then parts[#parts + 1] = string.format("%s %.0f/%.0f", k, hf.pdmg[k] or 0, cancel_threshold(s, k)) end
    end
    local lv = ({ [0] = "calm", [1] = "building", [2] = "PINK" })[hf.level] or "?"
    local line = string.format("hellfire state: fury %s, gas %.0f, %s", hf.fury and "on" or "off", hf.gas, lv)
    if hf.level == 2 then line = line .. string.format(" (%.0f s left, %.0f/%.0f to topple)", hf.crit_left, hf.crit_dmg, topple_threshold(s)) end
    if hf.level ~= 2 and (hf.carry or 0) > 0 then line = line .. string.format(" (%.0f topple damage kept)", hf.carry) end
    if hf.breathing then line = line .. ", Large Breath" end
    if hf.bursting then line = line .. ", Gas Burst" end
    if hf.toppling then line = line .. ", toppled" end
    return line .. "\nclad: " .. (#parts > 0 and table.concat(parts, ", ") or "none")
        .. string.format("   topples %d", hf.topples)
end

-- panel tests
function HF.test_fury(s) state(s); start_fury(s, "panel") end
function HF.test_fill(s)
    local hf = state(s)
    if not hf.fury then start_fury(s, "panel") end
    hf.level = 1; hf.gas = U.gas_max - 0.01
end
function HF.test_pink(s) local hf = state(s); if not hf.fury then hf.fury = true end; start_critical(s, "panel") end
function HF.test_topple(s) detonate(s, "panel") end
function HF.test_clad(s) HF.apply_parts(s, { face = 1, arm = 1, tail = 1 }, "panel") end

function HF.install(e)
    env = e
    local td = sdk.find_type_definition("app.EnemyCharacter")
    local m = td and td:get_method("evDamage_Parts(System.Int32, System.Single)")
    if not m then log("hellfire: evDamage_Parts not found; clad parts cannot be cancelled"); return end
    sdk.hook(m, function(args)
        local ok, err = pcall(function()
            local ch = sdk.to_managed_object(args[2])
            local s = ch and env.actors[ch:get_address()]
            if not s or not s.ms or env.cfg.hf_state == false then return end
            local idx = sdk.to_int64(args[3]) & 0xffffffff
            if idx >= 0x80000000 then idx = idx - 0x100000000 end
            local dmg = sdk.to_float(args[4])
            on_part_damage(s, idx, dmg)
        end)
        if not ok then env.warn("hellfire part damage", tostring(err)) end
    end, nil)
end

return HF
