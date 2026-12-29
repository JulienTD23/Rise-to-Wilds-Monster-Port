-- 0.12.103 capture watch/assist: runs moveset.lua's real capture block on a mocked Dying module and tranq gauge.
local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_port/moveset.lua"):read("a")
local i = assert((src:find("local CAPTURE_INDEX = 17", 1, true)))
local j = assert((src:find("\nend\n", (src:find("local function capture_tick(s, ms)", i, true)), true)))
local block = src:sub(i, j + 4)

local function run(label, o)
    local logs, asked = {}, {}
    local T = 0
    local dy = { IsDying = o.dying, IsEnableCapture = o.enable, CaptureVitalRate = 2.0, DyingVitalRate = 15.0 }
    local gauge = { Value = 0, LimitValue = 100, IsReadyActivate = false, IsActive = false }
    local function obj(t, name) return {
        call = function(_, m, v)
            local setter = m:match("^set_(%w+)")
            if setter then t[setter] = v; return end
            return t[(m:gsub("^get_", ""))] end,
        get_field = function(_, f) if f == "_PresetParam" then return {} end end,
        get_type_definition = function() return { get_full_name = function() return name end } end,
        get_address = function() return 1 end } end
    local DY, CG = obj(dy, "app.cEmModuleDying"), obj(gauge, "app.cEnemyBadConditionCapture")
    local arr = { get_element = function(_, k) if k == 17 then return CG end end }
    local em = { get_field = function(_, f)
        if f == "Dying" then return DY end
        if f == "Conditions" then return { get_field = function() return arr end } end end }
    local env = { cfg = { capture_watch = true, capture_block = o.block ~= false }, actors = {} }
    local sdk = { find_type_definition = function() return nil end }
    local chunk = assert(load("local env, sdk, now, log, request, hp_percent = ...\n" .. block .. "\nreturn capture_tick",
        "cap", "t", setmetatable({}, { __index = _G })))
    local s = { em = em, action = "cWait" }
    local tick = chunk(env, sdk, function() return T end, function(f, ...) logs[#logs + 1] = string.format(f, ...) end,
        function(_, name) asked[#asked + 1] = string.format("%.2f %s", T, name); return true end,
        function() return o.hp end)
    s.ms = {}
    for k = 1, 600 do
        T = k / 60
        if k == 60 then s.action = o.trap or "cDamageTrapParalyse" end
        if k == 120 then gauge.Value = 60 end                          -- first tranq
        if k == 150 then gauge.Value = 100; gauge.IsActive = o.fires ~= false end  -- second tranq
        if k % 30 == 0 and o.game_reenables then dy.IsEnableCapture = true end
        if k == 420 and s.action:find("^cDamageTrap") then s.action = "cToDamageTrapParalyseEnd" end
        tick(s, s.ms)
    end
    print(string.format("== %s: asked %s; capture allowed at the end: %s", label, #asked > 0 and table.concat(asked, ", ") or "nothing", tostring(dy.IsEnableCapture)))
    for _, l in ipairs(logs) do print("    " .. l) end
end
run("weak, tranquilised in a shock trap", { hp = 12, dying = true, enable = true })
run("game keeps re-enabling capture", { hp = 12, dying = true, enable = true, game_reenables = true })
run("pitfall trap", { hp = 10, dying = true, enable = true, trap = "cDamageTrapFall" })
run("block off (capture allowed)", { hp = 12, dying = true, enable = true, block = false })
