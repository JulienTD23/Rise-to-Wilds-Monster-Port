-- 0.12.102 chase_steer / chase_stalled: runs moveset.lua's real chase block on a mocked host cDash.
-- The mock cDash runs 14 m/s along his facing and turns toward the hunter at the host's own 60 deg/s (wide circle).
-- A wall at x = 6 stops him (clamped), as in the user's clip.
local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_port/moveset.lua"):read("a")
local i = assert(src:find("local function chase_steer(s, prog, dt)", 1, true))
local j = assert(src:find("local function program_tick(s, dt)", i, true))
local block = src:sub(i, j - 1)
local bf = src:sub((assert(src:find("local function body_fwd(s)", 1, true))))
bf = bf:sub(1, (assert(bf:find("\nend\n", 1, true))) + 4)

local function run(label, hx, hz, wall, cfgx)
    local P, YAW = { x = 0, z = 0 }, 0
    local XFm = { call = function(_, m)
        if m == "get_Position" then return { x = P.x, y = 0, z = P.z } end
        if m == "get_Rotation" then return { w = math.cos(YAW / 2), x = 0, y = math.sin(YAW / 2), z = 0 } end
    end }
    local logs = {}
    local env = { cfg = { chase_steer = true, chase_turn = 360 } }
    for k, v in pairs(cfgx or {}) do env.cfg[k] = v end
    local chunk = assert(load("local env, XF, rotate_yaw, log = ...\n" .. bf .. block .. "\nreturn chase_steer, chase_stalled",
        "chase", "t", setmetatable({}, { __index = _G })))
    local steer, stalled = chunk(env, function() return XFm end, function(_, d) YAW = YAW + d end,
        function(f, ...) logs[#logs + 1] = string.format(f, ...) end)
    local s = { ms = { t = { valid = true, px = hx, pz = hz } } }
    local prog = { age = 0 }
    local dt, maxoff, why = 1 / 60, 0, "4 s"
    local d0 = math.sqrt(hx * hx + hz * hz)
    for _ = 1, 240 do
        prog.age = prog.age + dt
        -- host: wide turn toward the hunter, then run along facing
        local herr = (math.atan(hx - P.x, hz - P.z) - YAW + math.pi) % (2 * math.pi) - math.pi
        YAW = YAW + math.max(-math.rad(60) * dt, math.min(math.rad(60) * dt, herr))
        steer(s, prog, dt)
        P.x, P.z = P.x + math.sin(YAW) * 14 * dt, P.z + math.cos(YAW) * 14 * dt
        if wall then P.z = math.min(P.z, wall) end
        -- off the straight line from start to hunter
        local off = math.abs(P.x * hz - P.z * hx) / d0
        maxoff = math.max(maxoff, off)
        if stalled(s, prog) then why = "stalled"; break end
        if math.sqrt((hx - P.x) ^ 2 + (hz - P.z) ^ 2) < 8 then why = "reached"; break end
    end
    print(string.format("%-40s %-8s at %.2f s, max %.1f m off the straight line, turned %.0f deg", label, why, prog.age,
        maxoff, prog.turned or 0))
    for _, l in ipairs(logs) do print("    " .. l) end
end
-- he faces +z; hunter 90 deg to his side, 30 m away
run("hunter 90 deg right, 30 m", 30, 0)
run("hunter 90 deg right, 30 m, steer off", 30, 0, nil, { chase_steer = false })
run("hunter 135 deg, 45 m", 32, -32)
run("hunter straight ahead, 30 m", 0, 30)
run("wall ahead at z=2, hunter ahead 30 m", 0, 30, 2)
