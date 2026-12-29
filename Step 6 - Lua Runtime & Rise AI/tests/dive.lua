-- 0.12.95 dive_seek: runs moveset.lua's real body_fwd .. seek_tick block (slide_tick included) on a mocked dive.
-- He starts 15 m up, facing +z; clips run at 30 fps on 60 Hz ticks: dive 2,542 (21 frames), fall 2,543 (12 ticks),
-- landing 2,544 (90 frames, no root motion in the mock, so the script's slide is all of it). Spine_00 sits 1.5 m
-- ahead of the root. The landing explosion goes off at the spine on landing frame 3.
local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_port/moveset.lua"):read("a")
local i = assert(src:find("local function body_fwd(s)", 1, true))
local j = assert(src:find("local function dive_windows(mot)", i, true))
local block = src:sub(i, j - 1)

local function run(name, hunter_at, hunter_move, cfgx)
    local P = { x = 0, y = 15, z = 0 }
    local YAW = 0                                   -- facing +z
    local MOT, FR = (2 << 12) | 542, 0
    local function quat() return { w = math.cos(YAW / 2), x = 0, y = math.sin(YAW / 2), z = 0 } end
    local XFm = { call = function(_, m, a)
        if m == "get_Position" then return { x = P.x, y = P.y, z = P.z } end
        if m == "get_Rotation" then return quat() end
        if m:find("^getJointByName") then
            return { call = function() return { x = P.x + math.sin(YAW) * 1.5, y = P.y, z = P.z + math.cos(YAW) * 1.5 } end }
        end
    end }
    local layer = { call = function(_, m)
        if m == "get_MotionBankID" then return MOT >> 12 end
        if m == "get_MotionID" then return MOT & 0xFFF end
        if m == "get_Frame" then return FR end
    end }
    local logs = {}
    local cfg = { scale = 0.85, dive_slide_scale = 1.0, dive_seek = true, dive_seek_range = 45.0, dive_seek_gain = 0.3,
                  dive_seek_speed = 70.0, dive_seek_turn = 540 }
    for k, v in pairs(cfgx or {}) do cfg[k] = v end
    local env = { cfg = cfg }
    local MS = {}
    local pre = [[local env, MS, XF, layer0, set_body_pos, rotate_yaw, log = ...
]]
    local post = "\nreturn seek_tick, slide_tick"
    local chunk = assert(load(pre .. block .. post, "dive", "t", setmetatable({}, { __index = _G })))
    local seek_tick, slide_tick = chunk(env, MS, function() return XFm end, function() return layer end,
        function(_, x, y, z) P.x, P.y, P.z = x, y, z end,
        function(_, d) YAW = YAW + d end,
        function(fmt, ...) logs[#logs + 1] = string.format(fmt, ...) end)
    local H = { x = hunter_at.x, z = hunter_at.z }
    local s = { ms = { t = { valid = true }, clock = 0 } }
    local prog = { mot = MOT, p = { name = name } }
    local dt = 1 / 60
    local tick, boom = 0, nil
    local function step()
        tick = tick + 1
        hunter_move(H, tick, dt)
        s.ms.t.px, s.ms.t.py, s.ms.t.pz = H.x, 0, H.z
        local dx, dz = H.x - P.x, H.z - P.z
        s.ms.t.yaw_err = (math.atan(dx, dz) - YAW + math.pi) % (2 * math.pi) - math.pi
        prog.mot = MOT
        seek_tick(s, prog, dt)
        slide_tick(s, prog, dt)
        if MOT == (2 << 12) | 544 and FR >= 3 and not boom then
            local sx, sz = P.x + math.sin(YAW) * 1.5, P.z + math.cos(YAW) * 1.5
            boom = math.sqrt((H.x - sx) ^ 2 + (H.z - sz) ^ 2)
        end
    end
    -- dive: 21 frames, falling 15 m
    while FR < 21 do step(); FR = FR + 0.5; P.y = math.max(1, P.y - 0.33) end
    MOT, FR = (2 << 12) | 543, 0
    for _ = 1, 12 do step(); FR = FR + 0.5; P.y = math.max(0, P.y - 0.4) end
    MOT, FR = (2 << 12) | 544, 0
    local land = { x = P.x, z = P.z }
    local closest = 1e9
    while FR <= 92 do
        step(); FR = FR + 0.5
        closest = math.min(closest, math.sqrt((H.x - P.x) ^ 2 + (H.z - P.z) ^ 2))
    end
    MOT, FR = 4096 | 1, 0
    step()
    print(string.format("%-34s explosion %5.2f m from hunter | slide %.1f m, body passed within %.1f m",
        name, boom or -1, math.sqrt((P.x - land.x) ^ 2 + (P.z - land.z) ^ 2), closest))
    for _, l in ipairs(logs) do print("    " .. l) end
end

local still = function() end
local function sprint(vx, from) return function(H, t, dt) if t >= (from or 1) then H.x = H.x + vx * dt end end end
-- a dodge roll ~0.5 s before the explosion: 3.5 m sideways in 0.4 s, then standing
local function roll(at) return function(H, t, dt) if t >= at and t < at + 24 then H.x = H.x + 3.5 / 24 end end end

run("standing, 28 m ahead", { x = 0, z = 28 }, still)
run("sprinting sideways 6.5 m/s", { x = 0, z = 28 }, sprint(6.5))
run("sprinting toward him 6.5 m/s", { x = 0, z = 28 }, function(H, t, dt) H.z = H.z - 6.5 * dt end)
run("sprinting away 6.5 m/s", { x = 0, z = 28 }, function(H, t, dt) H.z = H.z + 6.5 * dt end)
run("roll aside 0.5 s before impact", { x = 0, z = 28 }, roll(30))
run("roll aside at impact (frame 0)", { x = 0, z = 28 }, roll(54))
run("behind him (180 deg), 20 m", { x = 0, z = -20 }, still)
run("out of range, 60 m", { x = 0, z = 60 }, still)
run("seek off (cfg)", { x = 0, z = 28 }, sprint(6.5), { dive_seek = false })
