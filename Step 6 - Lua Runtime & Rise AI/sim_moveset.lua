-- Offline simulation of magnamalo_port/moveset.lua with a mocked Doshaguma host.
-- Run through lupa (Lua 5.4): python3 scripts/sim_moveset.py [ticks] [seed]
local TICKS, SEED, TDIST, MODE = ...
TICKS = tonumber(TICKS) or 3600
math.randomseed(tonumber(SEED) or 1)
package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path

local function obj(fields)
    fields = fields or {}
    local o = { f = fields.f or {}, m = fields.m or {}, tname = fields.tname or "x.Obj" }
    function o:get_field(k) return self.f[k] end
    function o:call(name, ...)
        local fn = self.m[name]
        if not fn and name:match("^set") then return nil end
        if not fn then error("mock: no method " .. name .. " on " .. self.tname) end
        return fn(self, ...)
    end
    function o:get_type_definition()
        local t = self.tname
        -- method / field definitions that forward to the by-name call (exercises fast.lua's cached path)
        return { get_full_name = function() return t end,
                 get_method = function(_, m) return { call = function(_, obj, ...) return obj:call(m, ...) end } end,
                 get_field = function(_, k) return { get_data = function(_, obj) return obj:get_field(k) end,
                                                     set_data = function(_, obj, v) return obj:set_field(k, v) end } end }
    end
    function o:get_address() return fields.addr or 1 end
    return setmetatable(o, { __index = function(t, k)
        if type(k) == "string" and (k:match("^get_") or k:match("^set_")) then
            return function(self, ...) return self:call(k, ...) end
        end
    end })
end

-- REFramework stubs
sdk = { PreHookResult = { SKIP_ORIGINAL = 1 } }
sdk.get_managed_singleton = function(n)
    if n == "app.EnemyManager" then
        return { call = function(_, m, v)
            if m:find("^getAreaNoNearPoint") then      -- 0.12.97: hunter's area by distance from him (sim)
                if SIM_NOAREA then return nil end
                if (MODE or ""):find("^ruins") then                    -- ruins: area 15 around its move point
                    return (math.sqrt((v.x - 120) ^ 2 + (v.z + 60) ^ 2) < 40) and 15 or 6
                end
                return (math.sqrt(v.x * v.x + v.z * v.z) > 60) and 14 or 15
            end
            return { call = function(_, m2, a, b)
            -- 0.12.99: like the game, move points are keyed (field << 8) | area; RUINS_MP picks which call works
            if m2 == "getAreaMovePos(System.Int32, System.Int32)" then
                SIM_AREA_ASKS = (SIM_AREA_ASKS or "") .. string.format("(%d,%d) ", a, b)
                if RUINS_MP == "pair" and a == 4 and b == 15 then return { x = 120, y = 4, z = -60 } end
                return { x = -1, y = -1, z = -1 }
            end
            if m2 == "getAreaMovePos(System.Int32)" then
                SIM_AREA_ASKS = (SIM_AREA_ASKS or "") .. tostring(a) .. " "
                if RUINS_MP == "packed" and a == 1039 then return { x = 120, y = 4, z = -60 } end
                return { x = -1, y = -1, z = -1 }
            end
            if m2 == "getAreaID(System.Int32, System.Int32)" then return a * 256 + b end
            end, get_field = function(_, f)
                if f == "_AreaMovePointDict" then
                    local keys, i = { 1025, 1026, 1030, 769, 770 }, 0
                    return { call = function(_, m3)
                        if m3 == "get_Count" then return #keys end
                        if m3 == "GetEnumerator" then return { call = function(_, m4)
                            if m4 == "MoveNext" then i = i + 1; return i <= #keys end
                            if m4 == "get_Current" then return { get_field = function() return keys[i] end } end
                        end } end
                    end }
                end
            end } end }
    end
end
local hooks = {}
function sdk.find_type_definition(n)
    return { get_method = function(_, m) return { name = n .. "." .. m } end, get_field = function(_, f)
        if n == "app.FieldDef.AREA_ID" then                     -- the real enum: st105_15 = 95, st103_15 = 54
            local ids = { st105_15 = 95, st103_15 = 54, st104_16 = 75 }
            if ids[f] then return { get_data = function() return ids[f] end } end
        end
        return nil end }
end
function sdk.hook(m, pre, post) hooks[#hooks + 1] = { m = m.name, pre = pre, post = post } end
function sdk.to_int64(x) return x end
function sdk.to_ptr(x) return x end
function sdk.to_managed_object(x) return x end
function sdk.get_native_field(raw, t, k) return raw[k] end
ValueType = { new = function()
    local v = { f = {} }
    function v:set_field(k, x) self.f[k] = x end
    function v:write_byte() end
    function v:write_dword() end
    function v:write_float() end
    return v
end }
thread = { get_hook_storage = function() return {} end }
local function vec(x, y, z) return setmetatable({ x = x or 0, y = y or 0, z = z or 0 }, { __index = function(t, k)
    if k == "length" then return function(v) return math.sqrt(v.x ^ 2 + v.y ^ 2 + v.z ^ 2) end end end }) end
Vector3f = { new = vec }
Quaternion = { new = function(x, y, z, w) return { x = x or 0, y = y or 0, z = z or 0, w = w or 1 } end,
               identity = function() return { x = 0, y = 0, z = 0, w = 1 } end }


local D = require("magnamalo_port.moveset_data")
local MS = require("magnamalo_port.moveset")

-- host action list (category 0 = ordinary, 1 = damage)
local cat0 = { "cSysIdle", "cWait", "cWalk", "cDash", "cTurn", "cBite", "cClimbWall" }
local cat1 = { "cDamageFlinch" }
local groups_list = { cat0, cat1 }
local actions = {}
for c, l in ipairs(groups_list) do
    for i, n in ipairs(l) do
        local timer = obj({ tname = "app.EmCommonActionComponent.acLoopTime", m = {
            requestTimerStop = function() end, resetTimer = function() end } })
        local elist = { timer and obj({ f = { Data = timer } }) }
        local arr = obj({ f = { _ElementList = obj({ m = { get_Count = function() return #elist end,
            get_Item = function(_, k) return elist[k + 1] end } }) } })
        actions[n] = obj({ tname = "app.Em0152_00Action." .. n, f = { _ActionComponentArray = arr } })
        actions[n].cat, actions[n].idx = c - 1, i - 1
    end
end
local groups = obj({ m = {
    get_Count = function() return #groups_list end,
    get_Item = function(_, c)
        local l = groups_list[c + 1]
        local o = obj({ m = { get_Length = function() return #l end } })
        function o:get_element(i) return actions[l[i + 1]] end
        return o
    end } })
local current = actions.cWait
local ctrl = obj({ f = { _ActionList = groups }, addr = 77 })

-- motion layer
local layer = { bank = 0, mid = 3, frame = 0, loops = 0 }
local plays = {}
local function set_motion(id)
    layer.bank, layer.mid, layer.frame = id >> 12, id & 0xfff, 0
    plays[#plays + 1] = id
end
local layer_o = obj({ m = {
    get_MotionBankID = function() return layer.bank end,
    get_MotionID = function() return layer.mid end,
    get_Frame = function() return layer.frame end,
    get_EndFrame = function() return D.end_frame[(layer.bank << 12) | layer.mid] or 60 end,
    [ "changeMotion(System.UInt32, System.UInt32, System.Single, System.Single, via.motion.InterpolationMode, via.motion.InterpolationCurve)" ] =
        function(_, b, m) set_motion((b << 12) | m) end } })
local mcomp = obj({ m = { getLayer = function() return layer_o end } })
local supporter = obj({ addr = 55, m = {
    get_MotionComponent = function() return mcomp end,
    ["setMotionEx(System.UInt32, ace.MOTION_SET_DETAIL, System.Int32)"] = function(_, id) set_motion(id) end,
    ["setMotion(System.UInt32, System.Int32)"] = function(_, id) set_motion(id) end } })

-- target
local tpos = { x = 0, y = 0, z = tonumber(TDIST) or 10 }
local angry = false
local target = obj({ m = {
    get_IsCharacterTarget = function() return true end,
    ["getTarget(System.Boolean, app.cEmModuleTarget.TARGET_ORDER)"] = function() return nil end,
    get_TargetPosition = function() return tpos end } })
-- MODE "ruins": the Ruins quest (stage 4) spawn check. He starts in area 6, the hunter 80 m off and not fighting
-- until tick 900; a warp puts him in area 15.
SIM_AREA, SIM_COMBAT, SIM_WARPS = 6, not (MODE or ""):find("^ruins"), {}
local em = obj({ f = { Target = target, AIStateManager = obj({ m = { get_IsCombatPl = function() return SIM_COMBAT end } }),
        Area = obj({ m = { get_CurrentAreaNo = function() return SIM_AREA end } }) },
    m = { get_IsAngry = function() return angry end, get_IsTired = function() return false end } })
local transform = obj({ m = { get_Position = function() return { x = 0, y = 0, z = 0 } end,
    get_Rotation = function() return { x = 0, y = 0, z = 0, w = 1 } end } })
local go = obj({ m = { get_Transform = function() return transform end } })
local requests = {}
local character = obj({ addr = 99, f = { _Context = obj({ m = { get_Em = function() return em end } }) }, m = {
    ["warp(via.vec3, System.Nullable`1<via.Quaternion>, System.Boolean)"] = function(_, v)
        SIM_WARPS[#SIM_WARPS + 1] = v
        if v.x == 120 then SIM_AREA_AT = SIM_T + 60 end end,          -- 0.12.98: the area updates 1 s later
    get_BaseActionController = function() return ctrl end,
    getCurrentAction = function() return current end,
    get_GameContextHolder = function() return obj({ m = { get_IsMaster = function() return true end,
        get_IsHealthZero = function() return false end } }) end,
    get_DeltaTime = function() return 1.0 end,
    get_HealthMgr = function() return obj({ m = { get_HealthNormalized = function() return 0.9 end } }) end,
    ["requestActionOnlyMaster(ace.ACTION_ID, System.Int32)"] = function(_, id)
        local l = groups_list[id.f._Category + 1]
        local n = l[id.f._Index + 1]
        requests[#requests + 1] = n
        current = actions[n]
        return true
    end } })

local logs = {}
-- the runtime's own defaults (lines "local cfg = {" .. "}" of magnamalo_runtime.lua), so new keys never go missing
local cfg do
    local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_runtime.lua"):read("a")
    local body = src:match("\nlocal cfg = (%b{})")
    cfg = assert(load("return " .. body))()
    cfg.moveset = true
end
local s = { character = character, go = go, supporter = supporter }
local actors = { [99] = s }
MS.install({ cfg = cfg, actors = actors, log = function(l) logs[#logs + 1] = l end,
             warn = function(k, m) logs[#logs + 1] = "WARN " .. k .. " " .. m end })
MS.bind(s)
-- MODE "locale": a locale quest. Hunter 10 m away, then 80 m from his spawn point (carted / ran off) from tick
-- 1200 to 2400, then back at 12 m. Every 30 ticks the host asks for cBite and cWalk; counts how many are held.
-- 0.12.97: then "drift" from tick 3000: his spawn point 70 m off (a long fight across a big area), hunter 10 m from
-- him in his area - must not be held. MODE "locale_noarea": areas unreadable, distance from him decides (80 m).
-- 0.12.101: MODE "arena_cart": the arena (stage 9, areas unreadable), same phases with the hunter 140 m off at camp
local LOC = MODE == "locale" or MODE == "locale_noarea" or MODE == "arena_cart"
local ARENA_CART = MODE == "arena_cart"
SIM_NOAREA = MODE == "locale_noarea" or ARENA_CART
if LOC then SIM_AREA = 15 end
local held = { near = { 0, 0 }, far = { 0, 0 }, back = { 0, 0 }, drift = { 0, 0 } }
local leashed = { near = 0, far = 0, back = 0, drift = 0 }
local guard_pre
for _, h in ipairs(hooks) do if h.m:find("requestActionOnlyMaster") then guard_pre = h.pre end end
if LOC then s.ms.locale = not ARENA_CART; s.ms.stage = ARENA_CART and 9 or s.ms.stage end
local RUINS = MODE == "ruins" or MODE == "ruins_packed" or MODE == "ruins_none"
RUINS_MP = MODE == "ruins" and "pair" or MODE == "ruins_packed" and "packed" or "none"
if RUINS then s.ms.locale, s.ms.stage = true, 4; tpos = { x = 0, y = 0, z = 80 }; SIM_AREA = 255 end

local counts, started = {}, 0
for t = 1, TICKS do
    SIM_T = t
    if SIM_AREA_AT and t >= SIM_AREA_AT then SIM_AREA, SIM_AREA_AT = 15, nil end
    -- move the target around now and then; enrage after 60 s
    if RUINS then
        if t == 200 then tpos = { x = 0, y = 0, z = 20 } end      -- (the hunter is far from the start)
        if t == 900 then SIM_COMBAT = true end
    end
    if LOC then
        tpos = t < 1200 and { x = 0, y = 0, z = 10 } or t < 2400 and { x = 0, y = 0, z = ARENA_CART and 140 or 85 } or { x = 3, y = 0, z = 12 }
        if t >= 3000 then s.ms.home = { x = 0, z = -70 }; s.ms.fought = true; tpos = { x = 2, y = 0, z = 10 } end
        if t % 30 == 0 and guard_pre then
            local ph = t < 1200 and "near" or t < 2400 and "far" or t < 3000 and "back" or "drift"
            if s.ms.leashed then leashed[ph] = leashed[ph] + 1 end
            for i, idx in ipairs({ 5, 2 }) do
                local r = guard_pre({ nil, 99, { _Category = 0, _Index = idx } })
                if r == sdk.PreHookResult.SKIP_ORIGINAL then held[ph][i] = held[ph][i] + 1 end
            end
        end
    elseif t % 900 == 0 then
        local r = 3 + math.random() * 22
        local a = math.random() * 2 * math.pi
        tpos = { x = math.sin(a) * r, y = 0, z = math.cos(a) * r }
    end
    if t == 3600 then angry = true end
    if t == 1500 then current = actions.cDamageFlinch end      -- a flinch interrupts
    if t == 1560 and current == actions.cDamageFlinch then current = actions.cWalk end
    s.action = current:get_type_definition():get_full_name():match("([^%.]+)$")
    MS.tick(s)
    layer.frame = layer.frame + 1
end

if RUINS then
    local area_warps = 0
    for _, w in ipairs(SIM_WARPS) do if w.x == 120 then area_warps = area_warps + 1 end end
    print(string.format("ruins: move points asked for IDs [%s], %d warp(s) to the area-15 point, area now %d",
        SIM_AREA_ASKS or "", area_warps, SIM_AREA))
    print(string.format("ruins: %d warp(s)%s, area now %d", #SIM_WARPS,
        SIM_WARPS[1] and string.format(" to (%.0f, %.0f, %.0f)", SIM_WARPS[1].x, SIM_WARPS[1].y, SIM_WARPS[1].z) or "", SIM_AREA))
    for _, l in ipairs(logs) do if l:find("area") then print("  log: " .. l) end end
end
if LOC then
    for _, ph in ipairs({ "near", "far", "back", "drift" }) do
        print(string.format("locale %-5s: leash on %d/%d samples; host cBite held %d, cWalk held %d", ph, leashed[ph],
            ph == "back" and 20 or 40, held[ph][1], held[ph][2]))
    end
    for _, l in ipairs(logs) do
        if (l:find("brain") or l:find("area") or l:find("leash") or l:find("drops") or l:find("hunter back"))
            and not l:find("held the host") then print("  log: " .. l) end
    end
end
local ends = {}
for _, l in ipairs(logs) do
    local what = l:match("^moveset: (%a+ %d+ [%w_]+) %(dist")
    if what then counts[what] = (counts[what] or 0) + 1; started = started + 1 end
    local why = l:match("finished: (.-) after")
    if why then ends[why] = (ends[why] or 0) + 1 end
end
print(string.format("ticks %d: %d actions started, %d motions played, %d host requests", TICKS, started, #plays, #requests))
local ks = {}
for k, v in pairs(counts) do ks[#ks + 1] = k end
table.sort(ks, function(a, b) return counts[a] > counts[b] end)
for i = 1, math.min(#ks, 40) do print(string.format("  %3d  %s", counts[ks[i]], ks[i])) end
print("end reasons:")
for k, v in pairs(ends) do print("  ", v, k) end
local errs = 0
for _, l in ipairs(logs) do if l:find("WARN") or l:find("missing") or l:find("no program") or l:find("overflow") or l:find("no action chosen") then errs = errs + 1; if errs < 15 then print("!!", l) end end end
print("problem lines:", errs)
local out = io.open("/tmp/sim_log.txt", "w"); out:write(table.concat(logs, "\n")); out:close()
